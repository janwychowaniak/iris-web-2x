#!/usr/bin/env python3
"""The scale test of the Overview paged by the server (README, "The Overview paged by the server").

    check-scale.py <image> --control <image>
    check-scale.py <image>
    check-scale.py --control <image>

It builds two databases from nothing, once per run, and runs each image given on both: one of
100,000 cases and the reference database of 1,000,000 cases, by the rules of DATA below. Each is the
stock 2.4.29 database in a container with 1 GiB of memory and no swap, which the reference database
outgrows; its schema comes from the post-init of the first image given, its six users are IRIS's
administrator and five service accounts added through IRIS's API, and its rows are written by SQL,
then ANALYZE and no VACUUM. The containers share a network of their own, with no way out.

A client container on that network calls the app's port directly with each user's API key and times
each request from its sending to the last byte of its answer: three discarded runs, then the median
of 20. For a page of the Overview that carries its counts, a run's page time is the client's time
less the counts' time the answer's Server-Timing header gives (count;dur), and the counts' time is
that header's alone. Each request goes as the page sends it: with the counts for a first draw and
after a change of the switch, the search or a filter, with counts=false for a change of the page or
the order. Each answer of R1 must carry a full page and the count DATA gives. The checks are
numbered as the requirements of the README's scale test:

  R1  These do not depend on the number of cases, with the switch off and on: the default view and
      pages 2 to 4 in the default order; the first page sorted by case number, and by open date, in
      either direction; the first page filtered by the tag "tenth", and by "hundredth"; the default
      view of user 6; and a request within a case, GET /case/summary/fetch, by user 1 and by user 6
      for the highest-numbered case each may see. On the reference database each takes at most 1.2
      times its time on 100,000 cases, or 30 ms more, whichever allows more; for a page, without
      its counts.
  R2  The last page in the default order: at most 1 s on the reference database, 10 s switched on.
  R3  The counts without a search and without a filter other than Tags: at most 1 s on the
      reference database, 10 s switched on.
  R4  Switched off, the first page with its counts at most 2 s on the reference database: each other
      sort in either direction; the search for "word-77"; each filter field with a text no case
      matches; the tag "all"; user 6 filtering by "tenth", and searching for "word-77".
  R5  R4 switched on: at most 10 s.
  R6  No query of the Overview carries a list of case ids longer than a page, or returns more rows
      than a page with its tags, its tasks and its counts; and the app's memory, while the requests
      of R1 run, rises over its level at its first answer by at most 1.2 times its rise on 100,000
      cases, or 30 MB more. The rise is the app container's memory.peak after the requests less
      memory.current at its first answer, when that peak is higher than the one read just before
      the requests; otherwise the start or its upkeep set the peak, and the rise is the highest
      memory.current sampled every 100 ms while they run, less that level.
  R7  No query of the Overview runs longer than 30 seconds (check-app.py's A10).

Asserted on <image>, from the ready line of its start on each database: R1 and R6, R6's queries in
an untimed pass with auto_explain, which fails unless it read at least one plan that reads cases for
each request it sent, and says how many. Recorded on the reference database: the times of R2 to
R5, the indexes' build and the tables' vacuum at the first start, how long a cheap request of
another user waits during the slowest request of R2 to R5, the state just under the image's mark,
a start after an interrupted build, and, after a tenth more cases, when the image's next vacuum
came and how long it took. The state just under the mark is 999 rows changed in each of the four
tables (in cases, closed cases on pages that hold an open one), then a checkpoint, beside the
vacuumed state in the same run: in each, R2 and R3 by the method, then three cold samples of three
draws, each after the database has read every case's attributes, then the access rows; then one
row more in each table, and the run it brings.

Shown on --control, whose one request GET /overview/filter stands for every page: R1 and R6 fail,
R1 by time alone. Its requests run in the order of R1's list; a request longer than 30 seconds on
100,000 cases is cut there and not run on the reference database, where each run is cut at 30
seconds too, or at R1's allowance when that is longer, and a request that ends within them shows
its median against the allowance; the app restarts after a cut. Its memory is the rise within 120
seconds of GET /overview/filter by user 1, under a memory limit of 2 GiB, and its queries are read
until the first that R6 forbids.

On either image an answer other than 200, or a connection lost otherwise than by the cut, stops the
run as broken. The run passes when R1 and R6 hold on <image> and fail on --control. Every secret is
generated here, kept in a file only this run reads, masked in the GitHub Actions log, and never
printed. Containers and the network are named iw2x-scale-<pid>-* and removed on exit, with their
volumes. Only the standard library is needed; the client runs in the stock base image the Dockerfile
names.

DATA, by these rules (q(n, d, m) = floor(n / d) mod m, a value cycling over a list by
q(n, d, .) being the list's entry q(n, d, k), counting from 0, of k entries, each list by ascending
id): cases n = 1 to N of one customer; case n is open when n mod 10 = 0, closed otherwise on the day
it opened, ⌊(N - n) · 730 / N⌋ + 1 days before the build; an open case's state cycles over the
states but Closed by q(n, 10, .), a closed case's is Closed; severity, classification and outcome
cycle by q(n, 100, .), q(n, 1000, .) and q(n, 10000, .); no review; its owner, who opened it, is
user q(n, 10, 5) + 1; one access row per user and case, written in the order of n: users 1 to 5
full access, user 6 read-only where q(n, 10, 100) = 1 and deny_all elsewhere; the tag "all" on
every case, "tenth" where q(n, 10, 10) = 3, "hundredth" where q(n, 100, 100) = 7; three tasks
where q(n, 10, 10) = 5, q(n, 1000, 4) of them done and the rest to do; the title
"case <n> word-<q(n, 100, 100)>"; a description of 1 KB and custom attributes of 4 KB, random and
so stored at that size; one note directory.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
DB_IMAGE = ("ghcr.io/dfir-iris/iriswebapp_db"
            "@sha256:081ad194332887ca584a9240e8e9dea94129a235e8b38ff42c1938358be432f5")
SIZES = (100000, 1000000)
LENGTH = 25
RUNS, DISCARD = 20, 3
CUT = 30
CONTROL_MEMORY = 2 * 1024 ** 3
MEMORY_WINDOW = 120
MB = 1024 ** 2
TABLES = ["cases", "user_case_effective_access", "case_tags", "case_tasks"]
EXPLAIN = [("session_preload_libraries", "'auto_explain'"), ("auto_explain.log_min_duration", "0"),
           ("auto_explain.log_analyze", "on"), ("auto_explain.log_timing", "off"),
           ("auto_explain.log_format", "'json'")]
MARK = re.compile(r" :: (INFO|WARNING|ERROR) :: [^:]* :: [^:]* :: iris-web-2x: (.*)$")
SORTS = ["outcome", "severity", "title", "customer", "classification", "state", "open_since", "tasks", "owner"]
NO_MATCH = {"outcome": "zzzz", "case_id": "0000000", "severity": "zzzz", "title": "zzzz", "customer": "zzzz",
            "classification": "zzzz", "state": "zzzz", "tags": "zzzz", "open_since": "99999",
            "open_date": "1999-", "owner": "zzzz"}

START = r"""
SET session_replication_role = replica;
SET synchronous_commit = off;
TRUNCATE cases, tags RESTART IDENTITY CASCADE;
INSERT INTO tags (tag_title, tag_creation_date) VALUES ('all', now()), ('tenth', now()), ('hundredth', now());
"""

ROWS = r"""
WITH st AS (SELECT array_agg(state_id ORDER BY state_id) FILTER (WHERE state_name <> 'Closed') AS open,
                   min(state_id) FILTER (WHERE state_name = 'Closed') AS closed FROM case_state),
     sv AS (SELECT array_agg(severity_id ORDER BY severity_id) AS ids FROM severities),
     cl AS (SELECT array_agg(id ORDER BY id) AS ids FROM case_classification),
     cu AS (SELECT min(client_id) AS id FROM client)
INSERT INTO cases (case_id, soc_id, client_id, name, description, open_date, close_date, initial_date, user_id,
                   owner_id, status_id, state_id, custom_attributes, classification_id, severity_id)
SELECT g, '', cu.id, 'case ' || g || ' word-' || (g / 100) % 100,
       translate(encode(gen_random_bytes(768), 'base64'), E'\n', ''),
       d, CASE WHEN g % 10 = 0 THEN NULL ELSE d END, d, u[(g / 10) % 5 + 1], u[(g / 10) % 5 + 1],
       (g / 10000) % 6, CASE WHEN g % 10 = 0 THEN st.open[(g / 10) % cardinality(st.open) + 1] ELSE st.closed END,
       json_build_object('Scale', json_build_object('Filler', json_build_object('type', 'input_textfield',
           'mandatory', false, 'value', translate(encode(gen_random_bytes(1012) || gen_random_bytes(1012)
           || gen_random_bytes(1012), 'base64'), E'\n', '')))),
       cl.ids[(g / 1000) % cardinality(cl.ids) + 1], sv.ids[(g / 100) % cardinality(sv.ids) + 1]
FROM (SELECT g, {opened} AS d, {users}::bigint[] AS u FROM generate_series({first}, {last}) g) s, st, sv, cl, cu;
INSERT INTO user_case_effective_access (user_id, case_id, access_level)
SELECT u[k], g, CASE WHEN k < 6 THEN 4 WHEN (g / 10) % 100 = 1 THEN 2 ELSE 1 END
FROM (SELECT {users}::bigint[] AS u) x, generate_series({first}, {last}) g, generate_series(1, 6) k ORDER BY g, k;
INSERT INTO case_tags (case_id, tag_id)
SELECT case_id, tag_id FROM (
    SELECT g AS case_id, t.id AS tag_id FROM generate_series({first}, {last}) g JOIN tags t ON t.tag_title = 'all'
    UNION ALL SELECT g, t.id FROM generate_series({first}, {last}) g JOIN tags t ON t.tag_title = 'tenth'
        WHERE (g / 10) % 10 = 3
    UNION ALL SELECT g, t.id FROM generate_series({first}, {last}) g JOIN tags t ON t.tag_title = 'hundredth'
        WHERE (g / 100) % 100 = 7) x ORDER BY case_id, tag_id;
INSERT INTO case_tasks (task_title, task_case_id, task_status_id, task_open_date, task_last_update,
                        task_userid_open, task_description, task_tags)
SELECT 'task ' || k, g, CASE WHEN k <= (g / 1000) % 4 THEN done.id ELSE todo.id END, now(), now(),
       u[(g / 10) % 5 + 1], '', ''
FROM (SELECT {users}::bigint[] AS u) x, generate_series({first}, {last}) g, generate_series(1, 3) k,
     (SELECT id FROM task_status WHERE status_name = 'Done') done,
     (SELECT id FROM task_status WHERE status_name = 'To do') todo
WHERE (g / 10) % 10 = 5 ORDER BY g, k;
INSERT INTO note_directory (name, case_id) SELECT 'Notes', g FROM generate_series({first}, {last}) g;
SELECT setval('cases_case_id_seq', {last});
"""

# Z22: one live row on each of k pages spread evenly over a table, set to its own value; the count.
SPREAD = r"""
WITH cand AS (SELECT ctid AS t FROM {table} WHERE ctid = ANY (ARRAY(
         SELECT format('(%s,%s)', (g::bigint * (pg_relation_size('{table}') / 8192) / {k}), s)::tid
         FROM generate_series(0, {k} - 1) g, generate_series(1, 50) s))),
     pick AS (SELECT DISTINCT ON ((t::text::point)[0]) t FROM cand ORDER BY (t::text::point)[0], t),
     u AS (UPDATE {table} SET {set} WHERE ctid = ANY (ARRAY(SELECT t FROM pick)) RETURNING 1)
SELECT '{table}', count(*) FROM u;
"""
# In cases, a closed case on the page of an open one, for open cases spread evenly over the numbers.
CASES_UNDER = r"""
WITH pick AS (
    SELECT CASE WHEN (SELECT (ctid::text::point)[0] FROM cases WHERE case_id = g * {step} - 1)
                   = (SELECT (ctid::text::point)[0] FROM cases WHERE case_id = g * {step})
                THEN g * {step} - 1 ELSE g * {step} + 1 END AS case_id
    FROM generate_series(1, {k}) g),
     u AS (UPDATE cases SET closing_note = 'iw2x-scale' WHERE case_id IN (SELECT case_id FROM pick) RETURNING 1)
SELECT 'cases', count(*) FROM u;
"""
ONE_MORE = r"""
WITH u AS (UPDATE cases SET closing_note = 'iw2x-scale' WHERE case_id = {n} - 1 RETURNING 1)
SELECT 'cases', count(*) FROM u;
WITH u AS (UPDATE user_case_effective_access SET access_level = access_level
           WHERE id = (SELECT max(id) FROM user_case_effective_access) RETURNING 1)
SELECT 'user_case_effective_access', count(*) FROM u;
WITH u AS (UPDATE case_tags SET tag_id = tag_id WHERE case_id = {n} - 1
           AND tag_id = (SELECT id FROM tags WHERE tag_title = 'all') RETURNING 1) SELECT 'case_tags', count(*) FROM u;
WITH u AS (UPDATE case_tasks SET task_last_update = task_last_update WHERE id = (SELECT max(id) FROM case_tasks)
           RETURNING 1) SELECT 'case_tasks', count(*) FROM u;
"""
# What the database reads before a cold run: more than its memory holds.
FLUSH = "SELECT sum(length(custom_attributes::text)) FROM cases;\nSELECT count(*) FROM user_case_effective_access;\n"

# The client, run in a container on the run's network; PLAN is set before it.
CLIENT = r'''
import http.client, json, socket, statistics, sys, threading, time

def call(req, timeout):
    c = http.client.HTTPConnection(PLAN["host"], 8000, timeout=timeout)
    headers, body = {}, None
    if req.get("user"):
        headers["Authorization"] = "Bearer " + PLAN["keys"][str(req["user"])]
    if req.get("body") is not None:
        body = json.dumps(req["body"])
        headers["Content-Type"] = "application/json"
    t = time.perf_counter()
    try:
        c.request(req.get("method", "GET"), req["path"], body=body, headers=headers)
        r = c.getresponse()
        data = r.read()
        return {"ms": (time.perf_counter() - t) * 1000, "status": r.status,
                "timing": r.getheader("Server-Timing") or "", "data": data}
    except socket.timeout:
        return {"ms": (time.perf_counter() - t) * 1000, "cut": True}
    except (OSError, http.client.HTTPException) as e:
        return {"ms": (time.perf_counter() - t) * 1000, "error": "%s: %s" % (type(e).__name__, e)}
    finally:
        c.close()

def timing(header):
    out = {}
    for part in header.split(","):
        name, _, rest = part.strip().partition(";")
        if rest.startswith("dur="):
            try:
                out[name] = float(rest[4:])
            except ValueError:
                pass
    return out

def info(data):
    try:
        d = json.loads(data)["data"]
        return {"filtered": d.get("recordsFiltered"), "total": d.get("recordsTotal"), "rows": len(d.get("data") or [])}
    except Exception:
        return {"bytes": len(data)}

def measure(req):
    out = {"id": req["id"], "ms": [], "count": [], "status": [], "cut": False}
    cut = req.get("cut") or PLAN["timeout"]
    for i in range(PLAN["discard"] + PLAN["runs"]):
        r = call(req, cut)
        if r.get("error"):
            out["error"] = r["error"]
            break
        if r.get("cut") or r["ms"] > cut * 1000:
            out["cut"] = True
            out["cut_after"] = round(r["ms"] / 1000, 1)
            break
        if r["status"] != 200:
            out["error"] = "answered %d" % r["status"]
            break
        if i == 0:
            out["info"] = info(r["data"])
        if i < PLAN["discard"]:
            continue
        t = timing(r["timing"])
        out["ms"].append(r["ms"])
        out["status"].append(r["status"])
        if "count" in t:
            out["count"].append(t["count"])
    return out

if PLAN["mode"] == "wait":
    deadline = time.time() + PLAN["timeout"]
    while time.time() < deadline:
        r = call({"path": "/login"}, 10)
        if r.get("status") == 200:
            print(json.dumps({"answered": True}))
            break
        time.sleep(1)
    else:
        print(json.dumps({"answered": False}))
elif PLAN["mode"] == "users":
    users = []
    for i in range(2, 7):
        r = call({"user": 1, "method": "POST", "path": "/manage/users/add", "body": {
            "user_name": "scale user %d" % i, "user_login": "scale%d" % i, "user_email": "scale%d@example.net" % i,
            "user_is_service_account": True, "user_password": ""}}, 120)
        if r.get("status") != 200:
            print(json.dumps({"error": "adding user %d answered %s" % (i, r.get("status") or r.get("error"))}))
            sys.exit(1)
        d = json.loads(r["data"])["data"]
        users.append([d["id"], d["user_api_key"]])
    print(json.dumps({"users": users}))
elif PLAN["mode"] == "measure":
    for req in PLAN["requests"]:
        print(json.dumps(measure(req)), flush=True)
elif PLAN["mode"] == "once":
    for req in PLAN["requests"]:
        r = call(req, req.get("cut") or PLAN["timeout"])
        print(json.dumps({"id": req["id"], "ms": r["ms"], "status": r.get("status"), "cut": bool(r.get("cut")),
                          "error": r.get("error")}), flush=True)
elif PLAN["mode"] == "concurrent":
    slow, cheap = PLAN["requests"]
    got = {}
    th = threading.Thread(target=lambda: got.update(slow=call(slow, PLAN["timeout"])))
    th.start()
    time.sleep(PLAN["delay"])
    got["cheap"] = call(cheap, PLAN["timeout"])
    th.join()
    print(json.dumps({k: {"ms": v["ms"], "status": v.get("status")} for k, v in got.items()}))
'''


class Failed(Exception):
    pass


def median(values):
    return statistics.median(values) if values else None


def allowed(small, ms_extra):
    """What R1 and R6 allow on the reference database for a value on 100,000 cases."""
    return max(1.2 * small, small + ms_extra)


def first_line(e):
    text = str(e).strip().splitlines()
    return text[0] if text else type(e).__name__


class Database:
    def __init__(self, run, n):
        self.run, self.n = run, n
        self.name = "%s-db%dk" % (run.prefix, n // 1000)
        self.keys = {}

    def create(self):
        st = self.run
        st.docker("run", "-d", "--name", self.name, "--network", st.net, "--memory", "1g", "--memory-swap", "1g",
                  "--env-file", str(st.env), DB_IMAGE)
        self.wait()

    def wait(self):
        for _ in range(120):
            if not subprocess.run(["docker", "exec", self.name, "pg_isready", "-q", "-h", "127.0.0.1",
                                   "-U", "postgres"], capture_output=True).returncode:
                # pg_isready answers during the image's own first start, which restarts the server.
                time.sleep(3)
                if not subprocess.run(["docker", "exec", self.name, "pg_isready", "-q", "-h", "127.0.0.1",
                                       "-U", "postgres"], capture_output=True).returncode:
                    return
            time.sleep(2)
        raise RuntimeError("the database %s did not start" % self.name)

    def start(self):
        self.run.docker("start", self.name)
        self.wait()

    def stop(self):
        self.run.docker("stop", self.name)

    def sql(self, query, stdin=None):
        args = ["docker", "exec", "-i", self.name, "psql", "-X", "-q", "-U", "postgres", "-d", "iris_db",
                "-At", "-F", "\t", "-v", "ON_ERROR_STOP=1"]
        r = subprocess.run(args + ([] if stdin else ["-c", query]), input=stdin, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("psql: %s" % r.stderr.strip()[-300:])
        return [line.split("\t") for line in r.stdout.splitlines()]

    def build(self, image):
        """The schema by the post-init of image, the users through its API, the rows by SQL."""
        st = self.run
        t0 = time.time()
        self.create()
        st.start_app(image, self)
        st.wait_answer(timeout=600)
        admin = int(self.sql('SELECT min(id) FROM "user"')[0][0])
        out = st.client({"mode": "users", "keys": {"1": st.admin_key}})
        users = [admin] + [u for u, _ in out[0]["users"]]
        self.keys = {"1": st.admin_key}
        self.keys.update({str(i + 2): key for i, (_, key) in enumerate(out[0]["users"])})
        st.secrets.extend(key for _, key in out[0]["users"])
        st.mask(key for _, key in out[0]["users"])
        st.stop_app()
        # An image with the change built its indexes on the empty tables: the rows go in without them.
        for (name,) in self.sql("SELECT relname FROM pg_class WHERE relname LIKE 'iw2x\\_%' AND relkind = 'i'"):
            self.sql("DROP INDEX %s" % name)
        self.users = users
        array = "ARRAY[%s]" % ",".join(str(u) for u in users)
        self.sql(None, stdin=START + ROWS.format(first=1, last=self.n, users=array,
                                                 opened="current_date - (((%d - g) * 730) / %d + 1)::int"
                                                 % (self.n, self.n)) + "ANALYZE;\n")
        self.size = int(self.sql("SELECT pg_database_size('iris_db')")[0][0])
        # The highest-numbered case each of users 1 and 6 may see, for R1's request within a case.
        self.last = {u: int(self.sql("SELECT max(case_id) FROM user_case_effective_access"
                                     " WHERE user_id = %d AND access_level <> 1" % users[u - 1])[0][0])
                     for u in (1, 6)}
        self.open = int(self.sql("SELECT count(*) FROM cases WHERE close_date IS NULL")[0][0])
        st.note("%s: %d cases built in %.0f s, %.2f GB" % (self.name, self.n, time.time() - t0, self.size / 1e9))

    def add_tenth(self):
        """A tenth more cases by the same rules, opened today."""
        array = "ARRAY[%s]" % ",".join(str(u) for u in self.users)
        self.sql(None, stdin="SET synchronous_commit = off;\n" + ROWS.format(
            first=self.n + 1, last=self.n + self.n // 10, users=array, opened="current_date"))


class Run:
    def __init__(self, args, work):
        self.args = args
        self.image, self.control = args.image, args.control
        self.prefix = "iw2x-scale-%d" % os.getpid()
        self.net, self.app = self.prefix + "-net", self.prefix + "-app"
        dockerfile = (ROOT / "Dockerfile").read_text()
        self.client_image = re.search(r"^FROM (\S+)$", dockerfile, re.M).group(1)
        self.secrets = [secrets.token_hex(24) for _ in range(6)]
        self.mask(self.secrets)
        (pg, pga, key, salt, password, self.admin_key) = self.secrets
        self.env = work / "iris.env"
        old = os.umask(0o077)
        try:
            self.env.write_text("\n".join([
                "POSTGRES_USER=postgres", "POSTGRES_PASSWORD=" + pg,
                "POSTGRES_ADMIN_USER=raptor", "POSTGRES_ADMIN_PASSWORD=" + pga,
                "POSTGRES_DB=iris_db", "POSTGRES_PORT=5432",
                "DB_RETRY_COUNT=60", "DB_RETRY_DELAY=2", "DOCKERIZED=1",
                "IRIS_SECRET_KEY=" + key, "IRIS_SECURITY_PASSWORD_SALT=" + salt,
                "IRIS_ADM_PASSWORD=" + password, "IRIS_ADM_API_KEY=" + self.admin_key,
                "IRIS_AUTHENTICATION_TYPE=local", "PYTHONDONTWRITEBYTECODE=1", ""]))
        finally:
            os.umask(old)
        self.dbs = [Database(self, n) for n in SIZES]
        self.results = []
        self.summary = []
        self.clients = 0

    # Plumbing

    @staticmethod
    def mask(values):
        if os.environ.get("GITHUB_ACTIONS"):
            for v in values:
                print("::add-mask::" + v, flush=True)

    def redact(self, text):
        for s in self.secrets:
            text = text.replace(s, "***")
        return text

    @staticmethod
    def docker(*args, check=True):
        r = subprocess.run(["docker", *args], capture_output=True, text=True)
        if check and r.returncode:
            raise RuntimeError("docker %s: %s" % (args[0], r.stderr.strip()[-300:]))
        return r.stdout + r.stderr

    def note(self, text):
        print("   " + text, flush=True)
        self.summary.append(text)

    def client(self, plan, db=None, timeout=None):
        """The client's JSON lines for a plan."""
        plan = dict({"host": self.app, "runs": RUNS, "discard": DISCARD, "timeout": 600,
                     "keys": db.keys if db else {}}, **plan)
        code = "import json\nPLAN = json.loads(%r)\n" % json.dumps(plan) + CLIENT
        self.clients += 1
        r = subprocess.run(["docker", "run", "--rm", "-i", "--name", "%s-client-%d" % (self.prefix, self.clients),
                            "--network", self.net,
                            "--entrypoint", "/opt/venv/bin/python", self.client_image, "-"],
                           input=code, capture_output=True, text=True, timeout=timeout)
        if r.returncode:
            raise RuntimeError("the client: %s" % self.redact((r.stdout + r.stderr).strip()[-300:]))
        return [json.loads(line) for line in r.stdout.splitlines() if line.startswith("{")]

    def start_app(self, image, db, memory=None):
        self.stop_app()
        args = ["run", "-d", "--name", self.app, "--network", self.net, "--env-file", str(self.env),
                "-e", "POSTGRES_SERVER=" + db.name]
        if memory:
            args += ["--memory", str(memory), "--memory-swap", str(memory)]
        self.docker(*args, image, "./iris-entrypoint.sh", "iriswebapp")
        self.app_id = self.docker("inspect", "-f", "{{.Id}}", self.app).strip()
        self.app_started = time.time()

    def stop_app(self):
        self.docker("rm", "-f", "-v", self.app, check=False)

    def app_running(self):
        return self.docker("inspect", "-f", "{{.State.Running}}", self.app, check=False).strip() == "true"

    def app_log(self):
        return self.docker("logs", self.app, check=False)

    def wait_answer(self, timeout=300):
        out = self.client({"mode": "wait", "timeout": timeout})
        if not out or not out[0].get("answered"):
            raise RuntimeError("the app did not answer; the end of its log:\n" + "\n".join(
                self.redact(self.app_log()).splitlines()[-20:]))
        self.answered = time.time()

    def marks(self):
        out = []
        for line in self.app_log().splitlines():
            m = MARK.search(line)
            if m:
                out.append((m.group(1), m.group(2)))
        return out

    def wait_ready(self, since=0, timeout=7200):
        """The image's ready line among its upkeep lines from index since; the lines up to it."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            marks = self.marks()[since:]
            for level, text in marks:
                if text.startswith("ready: "):
                    return marks
                if text.startswith("not ready: "):
                    raise Failed("the start logged %r" % text)
            if not self.app_running():
                raise Failed("the app stopped before its ready line")
            if not self.marks() and time.time() > self.answered + 120:
                raise Failed("the app logged nothing of its indexes or vacuum")
            time.sleep(2)
        raise Failed("no ready line within %d seconds" % timeout)

    def memory(self, name):
        """The app container's cgroup v2 memory file, or None once the container is gone."""
        for path in ("/sys/fs/cgroup/system.slice/docker-%s.scope" % self.app_id,
                     "/sys/fs/cgroup/docker/" + self.app_id):
            try:
                return int(Path(path, name).read_text())
            except (OSError, ValueError):
                continue
        return None

    def level(self):
        """memory.current and memory.peak of the app container that has just answered."""
        level, peak = self.memory("memory.current"), self.memory("memory.peak")
        if level is None or peak is None:
            raise RuntimeError("the app container's cgroup v2 memory.current and memory.peak are not found")
        return level, peak

    # Measurements

    def measure(self, db, requests, sample=False):
        """Each request timed by the method, and the app's memory over them when sample is set."""
        samples, stop = [], threading.Event()
        if sample:
            def sampler():
                while not stop.is_set():
                    value = self.memory("memory.current")
                    if value is not None:
                        samples.append(value)
                    time.sleep(0.1)
            th = threading.Thread(target=sampler, daemon=True)
            th.start()
        try:
            out = self.client({"mode": "measure", "requests": requests}, db)
        finally:
            stop.set()
        return out, samples

    def broken(self, out):
        """An answer other than 200, or a connection lost otherwise than by the cut, stops the run (C13)."""
        for r in out:
            status = r.get("status")
            if r.get("error") or (isinstance(status, int) and status != 200):
                raise RuntimeError("the run is broken: %s: %s" % (r["id"], r.get("error") or r.get("status")))

    def memory_rise(self, level, peak0, samples):
        peak1 = self.memory("memory.peak")
        if peak1 is not None and peak0 is not None and peak1 > peak0:
            return peak1 - level, False
        return (max(samples) - level if samples else 0), True

    def times(self, result):
        """(page, counts) medians: the page without its counts, the counts alone."""
        ms, counts = result["ms"], result["count"]
        if counts and len(counts) == len(ms):
            return median([m - c for m, c in zip(ms, counts)]), median(counts)
        return median(ms), None

    def record(self, rid, kind, ok, detail):
        self.results.append((rid, kind, ok))
        print("%s %s %s%s" % ("ok  " if ok else "FAIL", rid, kind, ": " + detail if detail else ""), flush=True)

    # The requests

    @staticmethod
    def overview(rid, user, closed, **kw):
        q = {"show_closed": "true" if closed else "false", "start": kw.get("start", 0), "length": LENGTH,
             "order": kw.get("order", "title"), "dir": kw.get("dir", "desc"), "draw": 1}
        if kw.get("search"):
            q["search"] = kw["search"]
        for col, text in sorted(kw.get("filters", {}).items()):
            q["filter_" + col] = text
        if not kw.get("counts"):
            q["counts"] = "false"
        return {"id": rid, "user": user, "path": "/overview/cases?" + urlencode(q)}

    def r1_requests(self, db):
        """R1's requests; an Overview's with the rows and the count its answer must carry, by DATA."""
        n = db.n
        reqs = [{"id": "summary, user 1", "user": 1, "path": "/case/summary/fetch?cid=%d" % db.last[1]},
                {"id": "summary, user 6", "user": 6, "path": "/case/summary/fetch?cid=%d" % db.last[6]}]
        for closed in (False, True):
            sw = "on" if closed else "off"

            def ov(rid, filtered=None, **kw):
                req = self.overview("%s, %s" % (rid, sw), kw.pop("user", 1), closed, **kw)
                req["expect"] = {"rows": LENGTH, "filtered": filtered}
                return req
            reqs.append(ov("default view", n if closed else db.open, counts=True))
            for p in (2, 3, 4):
                reqs.append(ov("page %d" % p, start=LENGTH * (p - 1)))
            for order in ("case_id", "open_date"):
                for d in ("asc", "desc"):
                    reqs.append(ov("sorted by %s %s" % (order, d), order=order, dir=d))
            reqs.append(ov("tag tenth", n // 10 if closed else n // 100, counts=True, filters={"tags": "tenth"}))
            reqs.append(ov("tag hundredth", n // 100 if closed else n // 1000, counts=True,
                           filters={"tags": "hundredth"}))
            reqs.append(ov("user 6's default view", n // 100 if closed else n // 1000, user=6, counts=True))
        return reqs

    @staticmethod
    def wrong_answers(reqs, out, n):
        """R1's answers that are not the page and the count they must be."""
        expect = {q["id"]: q.get("expect") for q in reqs}
        bad = []
        for r in out:
            e, got = expect.get(r["id"]), r.get("info") or {}
            if not e or r["cut"]:
                continue
            if got.get("rows") != e["rows"] or (e["filtered"] is not None and got.get("filtered") != e["filtered"]):
                bad.append("%s answered %s rows of %s on %d cases, not %d of %s" % (
                    r["id"], got.get("rows"), got.get("filtered"), n, e["rows"], e["filtered"]))
        return bad

    def r2_r5_requests(self, db):
        reqs = []
        for closed in (False, True):
            sw = "on" if closed else "off"
            ov = lambda rid, **kw: self.overview("%s, %s" % (rid, sw), kw.pop("user", 1), closed, **kw)
            total = db.n if closed else db.open
            reqs.append(ov("R2 last page", start=(total - 1) // LENGTH * LENGTH))
            r = "R5" if closed else "R4"
            for order in SORTS:
                for d in ("asc", "desc"):
                    if order != "title" or d == "asc":
                        reqs.append(ov("%s sorted by %s %s" % (r, order, d), order=order, dir=d))
            reqs.append(ov("%s search word-77" % r, counts=True, search="word-77"))
            for col, text in NO_MATCH.items():
                reqs.append(ov("%s filter %s, no case" % (r, col), counts=True, filters={col: text}))
            reqs.append(ov("%s tag all" % r, counts=True, filters={"tags": "all"}))
            reqs.append(ov("%s user 6 tag tenth" % r, user=6, counts=True, filters={"tags": "tenth"}))
            reqs.append(ov("%s user 6 search word-77" % r, user=6, counts=True, search="word-77"))
        return reqs

    # R6's queries

    def explain_on(self, db):
        """auto_explain in every new session, each statement's plan with its rows. ALTER SYSTEM runs
        outside a transaction, so the statements go one by one."""
        db.sql(None, stdin="LOAD 'auto_explain';\n" + "".join(
            "ALTER SYSTEM SET %s = %s;\n" % kv for kv in EXPLAIN) + "SELECT pg_reload_conf();\n")

    def explain_off(self, db):
        db.sql(None, stdin="".join("ALTER SYSTEM RESET %s;\n" % k for k, _ in EXPLAIN) + "SELECT pg_reload_conf();\n")

    def plans(self, db, since):
        """Each plan auto_explain logged after offset since: (query text, its text, the rows it returned)."""
        log = self.docker("logs", db.name, check=False)[since:]
        out = []
        for m in re.finditer(r"duration: [0-9.]+ ms  plan:\s*\n", log):
            start = log.find("{", m.end())
            depth, i, in_str, esc = 0, start, False, False
            while i < len(log):
                ch = log[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                elif ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            try:
                plan = json.loads(log[start:i + 1])
            except ValueError:
                continue
            out.append((plan.get("Query Text", ""), log[start:i + 1], plan["Plan"].get("Actual Rows", 0)))
        return out

    @staticmethod
    def longest_list(text):
        """The most ids any IN (...) list or array literal of the text carries."""
        most = 0
        for m in re.finditer(r"IN \(([0-9, ]+)\)|'\{([0-9,]+)\}'", text):
            items = (m.group(1) or m.group(2)).split(",")
            most = max(most, len(items))
        return most

    def r6_queries(self, db, plans):
        """The plans' breaches of R6: a list of more ids than a page, more rows than a page allows."""
        bound = LENGTH * (1 + 3 + 3)  # a page of cases, each with at most three tags and three tasks
        bad = []
        for query, text, rows in plans:
            ids = self.longest_list(text)
            if ids > LENGTH:
                bad.append("a list of %d ids in %s" % (ids, query[:60].replace("\n", " ")))
            if rows > bound:
                bad.append("%d rows from %s" % (rows, query[:60].replace("\n", " ")))
        return bad

    # The image

    def run_image(self):
        image = self.image
        print("-- %s" % image, flush=True)
        r1, rises, plans_bad, wrong, reads = {}, {}, [], [], []
        for db in self.dbs:
            db.start()
            self.start_app(image, db)
            self.wait_answer(timeout=900)
            level, _ = self.level()
            marks = self.wait_ready()
            if db.n == SIZES[-1]:
                self.first_start(db, marks)
            # The peak just before the requests, so that one the start's upkeep set is not theirs (C16).
            _, peak0 = self.level()
            out, samples = self.measure(db, self.r1_requests(db), sample=True)
            self.broken(out)
            rise, sampled = self.memory_rise(level, peak0, samples)
            rises[db.n] = (rise, sampled)
            r1[db.n] = {r["id"]: r for r in out}
            wrong += self.wrong_answers(self.r1_requests(db), out, db.n)
            if db.n == SIZES[-1]:
                for r in out:
                    if r["count"] and not r["cut"]:
                        self.note("R3 counts of %s: %.0f ms" % (r["id"], self.times(r)[1]))
                self.records(db)
                self.under_mark(db)
            # R6's queries: an untimed pass on an app whose connections load auto_explain.
            self.explain_on(db)
            try:
                self.start_app(image, db)
                self.wait_answer(timeout=900)
                self.wait_ready()
                since = len(self.docker("logs", db.name, check=False))
                sent = self.r1_requests(db) + (self.r2_r5_requests(db) if db.n == SIZES[-1] else [])
                self.broken(self.client({"mode": "once", "requests": sent}, db))
            finally:
                self.explain_off(db)
            plans = self.plans(db, since)
            plans_bad += ["%s: %s" % (db.name, b) for b in self.r6_queries(db, plans)]
            # Each request reads cases at least once: fewer such plans than requests is a pass that read nothing (C14).
            reads.append((db.name, len([q for q, _, _ in plans if re.search(r"\bcases\b", q)]), len(sent)))
            if db.n == SIZES[-1]:
                self.later(db)
            self.stop_app()
            db.stop()
        self.verdict_r1(image, r1, page=True, wrong=wrong)
        self.verdict_r6(image, rises, plans_bad, reads)

    def first_start(self, db, marks):
        built = [t for _, t in marks if " built in " in t or t.startswith("index ")]
        vacuumed = [t for _, t in marks if " vacuumed in " in t]
        ready = [t for _, t in marks if t.startswith("ready: ")]
        self.note("the first start on %d cases, without the indexes: %s" % (db.n, "; ".join(built + vacuumed + ready)))

    def records(self, db):
        out, _ = self.measure(db, self.r2_r5_requests(db))
        self.broken(out)
        slowest = None
        for r in out:
            if r["cut"]:
                self.note("%s: cut after %s s" % (r["id"], r.get("cut_after")))
                continue
            page, counts = self.times(r)
            client = median(r["ms"])
            if r["id"].startswith("R2"):
                self.note("%s: %.0f ms" % (r["id"], page))
            else:
                self.note("%s: %.0f ms%s" % (r["id"], client, "" if counts is None else ", counts %.0f ms" % counts))
            if slowest is None or client > slowest[1]:
                slowest = (r["id"], client)
        # How long a cheap request of another user waits during the slowest request of R2 to R5.
        if slowest:
            req = next(q for q in self.r2_r5_requests(db) if q["id"] == slowest[0])
            cheap = {"id": "cheap", "user": 2, "path": "/case/summary/fetch?cid=%d" % db.last[1]}
            alone = self.client({"mode": "once", "requests": [cheap]}, db)[0]["ms"]
            both = self.client({"mode": "concurrent", "requests": [req, cheap], "delay": 0.5}, db)[0]
            self.broken([dict(v, id=k) for k, v in both.items()])
            self.note("a cheap request of user 2 (the summary of case %d) took %.0f ms during %s (%.0f ms),"
                      " %.0f ms alone" % (db.last[1], both["cheap"]["ms"], slowest[0], both["slow"]["ms"], alone))

    def changed(self, db, sql, k):
        """Runs the state's SQL and checks that it changed k rows in each table."""
        rows = db.sql(None, stdin="SET synchronous_commit = off;\n" + sql + "CHECKPOINT;\n")
        counts = {t: int(c) for t, c in rows}
        if sorted(counts) != sorted(TABLES) or any(c != k for c in counts.values()):
            raise RuntimeError("the state changed %s rows, not %d in each table" % (counts, k))

    def under_mark(self, db):
        """Z22: the state just under the mark beside the vacuumed one, in the same run, then one row more."""
        k = 999
        method = [q for q in self.r2_r5_requests(db) if q["id"].startswith("R2")] + [
            q for q in self.r1_requests(db) if (q.get("expect") or {}).get("filtered") is not None]
        draws = [self.overview("cold, the default view, off", 1, False, counts=True),
                 self.overview("cold, the default view, on", 1, True, counts=True),
                 self.overview("cold, the last page, off", 1, False, start=(db.open - 1) // LENGTH * LENGTH)]
        states = {}
        for state in ("vacuumed", "under the mark"):
            if state == "under the mark":
                since = len(self.marks())
                changed_at = time.time()
                self.changed(db, CASES_UNDER.format(step=db.n // 1000, k=k) + "".join(
                    SPREAD.format(table=t, set=v, k=k) for t, v in (
                        ("user_case_effective_access", "access_level = access_level"),
                        ("case_tags", "tag_id = tag_id"), ("case_tasks", "task_last_update = task_last_update"))), k)
            out, _ = self.measure(db, method)
            self.broken(out)
            cold = {}
            for d in draws:
                for _ in range(3):
                    db.sql(None, stdin=FLUSH)
                    r = self.client({"mode": "once", "requests": [d]}, db)
                    self.broken(r)
                    cold.setdefault(d["id"], []).append(r[0]["ms"])
            states[state] = ({r["id"]: r for r in out}, cold)
        came = [t for _, t in self.marks()[since:] if t.startswith("vacuuming ")]
        self.note("Z22, %d rows changed in each table: %s in %.0f s" % (
            k, "no run came" if not came else "runs came: " + "; ".join(came), time.time() - changed_at))
        (m0, c0), (m1, c1) = states["vacuumed"], states["under the mark"]
        for rid in m0:
            p0, n0 = self.times(m0[rid])
            p1, n1 = self.times(m1[rid])
            self.note("Z22, %s by the method: %.0f ms, %.0f ms vacuumed" % (
                rid, n1 if n1 is not None else p1, n0 if n0 is not None else p0))
        for rid in c0:
            a, b = median(c0[rid]), median(c1[rid])
            self.note("Z22, %s: %.0f ms (%s), %.0f ms vacuumed (%s), %+.0f ms" % (
                rid, b, "/".join("%.0f" % x for x in c1[rid]), a, "/".join("%.0f" % x for x in c0[rid]), b - a))
        # One row more in each table, and the run it brings.
        since = len(self.marks())
        self.changed(db, ONE_MORE.format(n=db.n), 1)
        t0 = time.time()
        seen = {}
        deadline = time.time() + 900
        while time.time() < deadline and len(seen) < len(TABLES):
            for _, text in self.marks()[since:]:
                m = re.match(r"(\S+) vacuumed in ([0-9.]+) s", text)
                if m and m.group(1) in TABLES and m.group(1) not in seen:
                    seen[m.group(1)] = (time.time() - t0, float(m.group(2)))
            time.sleep(2)
        for table in TABLES:
            self.note("Z22, one row more: %s" % (
                "%s vacuumed within %.0f s, in %.1f s" % (table, seen[table][0], seen[table][1]) if table in seen
                else "%s not vacuumed within %d s" % (table, 900)))

    def later(self, db):
        """A start after an interrupted build, then a tenth more cases and the next vacuum."""
        self.stop_app()
        db.sql("DROP INDEX IF EXISTS iw2x_ucea_user_case")
        self.start_app(self.image, db)
        deadline = time.time() + 900
        while time.time() < deadline and not any(t == "building index iw2x_ucea_user_case" for _, t in self.marks()):
            time.sleep(1)
        time.sleep(5)
        self.docker("kill", self.app, check=False)
        db.sql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE query ILIKE 'CREATE INDEX%'")
        invalid = db.sql("SELECT c.relname FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid"
                         " WHERE c.relname = 'iw2x_ucea_user_case' AND NOT i.indisvalid")
        t0 = time.time()
        self.start_app(self.image, db)
        self.wait_answer(timeout=900)
        marks = self.wait_ready()
        self.note("a start after an interrupted build (%s left invalid): ready %.0f s after the container started; %s"
                  % ("the index was" if invalid else "no index was", time.time() - t0,
                     "; ".join(t for _, t in marks if " built in " in t or t.startswith("ready: "))))
        since = len(self.marks())
        t0 = time.time()
        db.add_tenth()
        added = time.time()
        self.note("a tenth more cases added in %.0f s" % (added - t0))
        deadline = time.time() + 3600
        seen = {}
        while time.time() < deadline and len(seen) < len(TABLES):
            for level, text in self.marks()[since:]:
                m = re.match(r"(\S+) vacuumed in ([0-9.]+) s", text)
                if m and m.group(1) in TABLES and m.group(1) not in seen:
                    seen[m.group(1)] = (time.time() - added, float(m.group(2)))
            time.sleep(2)
        for table in TABLES:
            if table in seen:
                self.note("after them, %s was vacuumed within %.0f s, in %.1f s"
                          % (table, seen[table][0], seen[table][1]))
            else:
                self.note("after them, %s was not vacuumed within an hour" % table)

    # --control

    def run_control(self):
        image = self.control
        print("-- --control %s" % image, flush=True)
        r1 = {}
        rises = {}
        plans_bad, reads = [], []
        for db in self.dbs:
            db.start()
            reqs = [{"id": "summary, user 1", "user": 1, "path": "/case/summary/fetch?cid=%d" % db.last[1]},
                    {"id": "summary, user 6", "user": 6, "path": "/case/summary/fetch?cid=%d" % db.last[6]},
                    {"id": "user 6's Overview, off", "user": 6, "path": "/overview/filter?cid=1"},
                    {"id": "user 6's Overview, on", "user": 6, "path": "/overview/filter?cid=1&show_closed=true"},
                    {"id": "the Overview, off", "user": 1, "path": "/overview/filter?cid=1"},
                    {"id": "the Overview, on", "user": 1, "path": "/overview/filter?cid=1&show_closed=true"}]
            r1[db.n] = {}
            self.start_app(image, db, memory=CONTROL_MEMORY)
            self.wait_answer(timeout=900)
            for req in reqs:
                if db.n == SIZES[0]:
                    req["cut"] = CUT
                else:
                    before = r1[SIZES[0]].get(req["id"])
                    if not before or before["cut"]:
                        continue
                    req["cut"] = max(CUT, allowed(median(before["ms"]), 30) / 1000)
                out, _ = self.measure(db, [req])
                self.broken(out)
                r1[db.n][req["id"]] = out[0]
                if out[0]["cut"]:
                    self.start_app(image, db, memory=CONTROL_MEMORY)
                    self.wait_answer(timeout=900)
            # R6's memory: the rise within the window of the Overview of user 1.
            self.start_app(image, db, memory=CONTROL_MEMORY)
            self.wait_answer(timeout=900)
            level, peak0 = self.level()
            samples, stop = [], threading.Event()

            def sampler():
                while not stop.is_set():
                    value = self.memory("memory.current")
                    if value is not None:
                        samples.append(value)
                    time.sleep(0.1)
            th = threading.Thread(target=sampler, daemon=True)
            th.start()
            try:
                self.client({"mode": "once", "requests": [dict(reqs[4], id="memory", cut=MEMORY_WINDOW)]}, db)
            finally:
                stop.set()
            peak1 = self.memory("memory.peak")
            killed = not self.app_running()
            if peak1 is not None and peak0 is not None and peak1 > peak0:
                rises[db.n] = (peak1 - level, False)
            else:
                rises[db.n] = ((max(samples) - level) if samples else 0, True)
            self.note("--control's memory on %d cases: rose %.0f MB within %d s%s" % (
                db.n, rises[db.n][0] / MB, MEMORY_WINDOW, ", the app killed at its limit" if killed else ""))
            # R6's queries: read until the first that R6 forbids.
            self.explain_on(db)
            reader = None
            try:
                self.start_app(image, db, memory=CONTROL_MEMORY)
                self.wait_answer(timeout=900)
                since = len(self.docker("logs", db.name, check=False))
                reader = threading.Thread(target=lambda: self.client(
                    {"mode": "once", "requests": [dict(reqs[4], cut=CUT)]}, db), daemon=True)
                reader.start()
                deadline = time.time() + CUT
                found, plans = [], []
                while time.time() < deadline and not found:
                    time.sleep(2)
                    plans = self.plans(db, since)
                    found = self.r6_queries(db, plans)
                plans_bad += ["%s: %s" % (db.name, b) for b in found[:3]]
                reads.append((db.name, len(plans), None))
            finally:
                self.stop_app()
                self.explain_off(db)
                if reader:
                    reader.join(timeout=CUT + 30)
            db.stop()
        self.verdict_r1(image, r1, page=False)
        self.verdict_r6(image, rises, plans_bad, reads)

    # Verdicts

    def verdict_r1(self, image, r1, page, wrong=()):
        small, big = r1[SIZES[0]], r1[SIZES[-1]]
        bad, shown = list(wrong), []
        for rid, a in small.items():
            # Every answer was 200 and no connection was lost, or the run stopped as broken (C13).
            if a["cut"]:
                shown.append("%s: cut after %s s on %d cases, so not compared" % (rid, a.get("cut_after"), SIZES[0]))
                continue
            b = big.get(rid)
            if b is None:
                continue
            if b["cut"]:
                bad.append("%s: cut on %d cases after %s s, past the %.0f ms R1 allows" % (
                    rid, SIZES[-1], b.get("cut_after"), allowed(median(a["ms"]), 30)))
                continue
            ta = self.times(a)[0] if page else median(a["ms"])
            tb = self.times(b)[0] if page else median(b["ms"])
            line = "%s: %.1f ms, %.1f ms on %d cases (at most %.1f)" % (rid, tb, ta, SIZES[0], allowed(ta, 30))
            (bad if tb > allowed(ta, 30) else shown).append(line)
        for line in shown + bad:
            self.note(line)
        self.record("R1", "on %s" % image, not bad, "; ".join(bad[:3]))

    def verdict_r6(self, image, rises, plans_bad, reads):
        (ra, sa), (rb, sb) = rises[SIZES[0]], rises[SIZES[-1]]
        detail = []
        # The plans read (C14): on the image, at least one that reads cases for each request sent.
        for name, read, sent in reads:
            if sent is None:
                self.note("%s: %d plans read until the first that R6 forbids" % (name, read))
            elif read < sent:
                detail.append("%s: %d plans that read cases for %d requests sent" % (name, read, sent))
            else:
                self.note("%s: R6 read %d plans that read cases, for %d requests sent" % (name, read, sent))
        if rb > allowed(ra, 30 * MB):
            detail.append("the memory rose %.0f MB on %d cases, %.0f MB on %d (at most %.0f)" % (
                rb / MB, SIZES[-1], ra / MB, SIZES[0], allowed(ra, 30 * MB) / MB))
        else:
            self.note("the memory rose %.0f MB%s on %d cases, %.0f MB%s on %d" % (
                rb / MB, " (sampled)" if sb else "", SIZES[-1], ra / MB, " (sampled)" if sa else "", SIZES[0]))
        detail += plans_bad
        self.record("R6", "on %s" % image, not detail, "; ".join(detail[:3]))

    def main(self):
        print("-- building the databases of %s cases" % " and ".join("{:,}".format(n) for n in SIZES), flush=True)
        self.docker("network", "create", "--internal", self.net)
        for db in self.dbs:
            db.build(self.image or self.control)
            db.stop()
        if self.control:
            self.run_control()
        if self.image:
            self.run_image()
        return self.verdict()

    def verdict(self):
        good = True
        for rid, kind, ok in self.results:
            on_control = kind == "on %s" % self.control and self.control != self.image
            good &= (not ok) if on_control else ok
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
                f.write("## The scale test\n\n" + "\n".join("- " + s for s in self.summary) + "\n")
        print("%s the scale test: R1 and R6 %s" % ("ok  " if good else "FAIL", " and ".join(
            p for p in ("hold on " + self.image if self.image else "", "fail on --control " + self.control
                        if self.control else "") if p)))
        return 0 if good else 1

    def cleanup(self):
        clients = ["%s-client-%d" % (self.prefix, i) for i in range(1, self.clients + 1)]
        subprocess.run(["docker", "rm", "-f", "-v", self.app] + clients + [db.name for db in self.dbs],
                       capture_output=True)
        subprocess.run(["docker", "network", "rm", self.net], capture_output=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("image", nargs="?")
    parser.add_argument("--control", metavar="IMAGE", help="the image on which R1 and R6 must fail")
    args = parser.parse_args()
    if not (args.image or args.control):
        parser.error("give <image>, --control <image>, or both")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    work = Path(tempfile.mkdtemp(prefix="iw2x-scale-"))
    run = None
    try:
        run = Run(args, work)
        return run.main()
    except Exception as e:
        text = run.redact(str(e)) if run else str(e)
        print("FAIL the run stopped: %s" % text.strip())
        return 1
    finally:
        if run:
            run.cleanup()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
