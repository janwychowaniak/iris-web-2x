#!/usr/bin/env python3
"""The test of the image's start: its indexes and its vacuum, the app and the worker started
together, the swap under a database that the stock 2.4.29 or --old has used, and the way back
(README, "The Overview paged by the server").

    check-start.py <image> --old <image>
    check-start.py --control <image>

The stock 2.4.29 database and a broker run on a network of their own; the app and the worker of an
image start together, the worker waiting for the app as the upstream compose makes it. The stock
2.4.29 is the base the Dockerfile names. A worker takes a task when IrisCheck's manual hook, called
on a case, ends in IRIS's task results as a success. The app is called on a port published on
127.0.0.1 only, and the database through psql in its container.

Each check prints "ok" or "FAIL", tagged [new], which holds only with the change, or [same], which
holds on every image. With --control, <image> is also --old, and the run passes when every [new]
check fails and every [same] check passes.

Every secret is generated here, kept in a file only this run reads, masked in the GitHub Actions
log, and never printed: output that may carry one is redacted first. Containers and the network are
named iw2x-start-<pid>-* and removed on exit, with their anonymous volumes. Only the standard
library is needed.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_IMAGE = ("ghcr.io/dfir-iris/iriswebapp_db"
            "@sha256:081ad194332887ca584a9240e8e9dea94129a235e8b38ff42c1938358be432f5")
# rabbitmq:3-management-alpine, the broker of the upstream compose.
BROKER_IMAGE = "rabbitmq@sha256:606d8c0d6b3c18d1da9afc53bc7cdb2a8d5486df91b5a9830e9e07626c9ae281"
INDEXES = ["iw2x_ucea_user_case", "iw2x_cases_open", "iw2x_cases_all", "iw2x_cases_open_date",
           "iw2x_cases_open_date_r", "iw2x_cases_all_date", "iw2x_cases_all_date_r",
           "iw2x_case_tasks_case"]
TABLES = ["cases", "user_case_effective_access", "case_tags", "case_tasks"]
STALL = 190  # how long a build is kept waiting from the app's first answer: past gunicorn's 180 seconds
MARK = re.compile(r" :: (INFO|WARNING|ERROR) :: [^:]* :: [^:]* :: iris-web-2x: (.*)$")


class Failed(Exception):
    pass


def expect(ok, detail):
    if not ok:
        raise Failed(detail)


def first_line(e):
    text = str(e).strip().splitlines()
    return text[0] if text else type(e).__name__


class Session:
    """A psql session in the database container, kept open, fed one statement at a time."""

    def __init__(self, db):
        self.p = subprocess.Popen(["docker", "exec", "-i", db, "psql", "-X", "-q", "-U", "postgres",
                                   "-d", "iris_db", "-At", "-v", "ON_ERROR_STOP=1"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, bufsize=1)
        self.n = 0

    def run(self, statement):
        self.n += 1
        mark = "iw2x-mark-%d" % self.n
        self.p.stdin.write(statement.rstrip().rstrip(";") + ";\nSELECT '%s';\n" % mark)
        self.p.stdin.flush()
        out = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("psql ended: %s" % "".join(out)[-300:])
            if line.strip() == mark:
                return "".join(out)
            out.append(line)

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=30)
        except Exception:
            self.p.kill()


class Stack:
    """The database and the broker on a network of their own, and the app and the worker of an
    image, started together."""

    def __init__(self, work):
        p = "iw2x-start-%d" % os.getpid()
        self.net, self.db, self.broker = p + "-net", p + "-db", p + "-broker"
        self.app, self.worker = p + "-app", p + "-worker"
        self.secrets = [secrets.token_hex(24) for _ in range(6)]
        if os.environ.get("GITHUB_ACTIONS"):
            for s in self.secrets:
                print("::add-mask::" + s, flush=True)
        (pg, pga, key, salt, password, self.api_key) = self.secrets
        self.env = work / "iris.env"
        old = os.umask(0o077)
        try:
            self.env.write_text("\n".join([
                "POSTGRES_USER=postgres", "POSTGRES_PASSWORD=" + pg,
                "POSTGRES_ADMIN_USER=raptor", "POSTGRES_ADMIN_PASSWORD=" + pga,
                "POSTGRES_DB=iris_db", "POSTGRES_SERVER=" + self.db, "POSTGRES_PORT=5432",
                "DB_RETRY_COUNT=60", "DB_RETRY_DELAY=2", "DOCKERIZED=1",
                "IRIS_SECRET_KEY=" + key, "IRIS_SECURITY_PASSWORD_SALT=" + salt,
                "IRIS_ADM_PASSWORD=" + password, "IRIS_ADM_API_KEY=" + self.api_key,
                "IRIS_AUTHENTICATION_TYPE=local", "CELERY_BROKER=amqp://" + self.broker,
                "PYTHONDONTWRITEBYTECODE=1", ""]))
        finally:
            os.umask(old)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.base = "http://127.0.0.1:%d" % self.port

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

    def start(self):
        self.docker("network", "create", self.net)
        self.docker("run", "-d", "--name", self.broker, "--network", self.net, BROKER_IMAGE)
        self.new_database()
        # The app sends a hook's task to the broker when it is called: a broker not yet up fails it.
        for _ in range(90):
            if not subprocess.run(["docker", "exec", self.broker, "rabbitmq-diagnostics", "-q",
                                   "check_port_connectivity"], capture_output=True).returncode:
                return
            time.sleep(2)
        raise RuntimeError("the broker did not start")

    def new_database(self):
        self.docker("rm", "-f", "-v", self.db, check=False)
        self.docker("run", "-d", "--name", self.db, "--network", self.net, "--env-file", str(self.env), DB_IMAGE)
        for _ in range(90):
            if not subprocess.run(["docker", "exec", self.db, "pg_isready", "-q", "-h", "127.0.0.1",
                                   "-U", "postgres"], capture_output=True).returncode:
                return
            time.sleep(2)
        raise RuntimeError("the stock database did not start")

    def start_app(self, image):
        self.docker("rm", "-f", "-v", self.app, check=False)
        self.docker("run", "-d", "--name", self.app, "--network", self.net, "--env-file", str(self.env),
                    "-p", "127.0.0.1:%d:8000" % self.port, image, "./iris-entrypoint.sh", "iriswebapp")
        self.started = time.time()

    def start_worker(self, image):
        self.docker("rm", "-f", "-v", self.worker, check=False)
        self.docker("run", "-d", "--name", self.worker, "--network", self.net, "--env-file", str(self.env),
                    image, "./wait-for-iriswebapp.sh", self.app + ":8000", "./iris-entrypoint.sh", "iris-worker")

    def stop_iris(self):
        """The app and the worker removed, and no task left queued for the next start's worker."""
        self.docker("rm", "-f", "-v", self.app, self.worker, check=False)
        self.docker("exec", self.broker, "rabbitmqctl", "-q", "purge_queue", "celery", check=False)

    def answers(self):
        try:
            with urllib.request.urlopen(self.base + "/login", timeout=10) as r:
                return r.status == 200
        except (urllib.error.URLError, OSError):
            return False

    def wait_answer(self, timeout=300):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.docker("inspect", "-f", "{{.State.Running}}", self.app, check=False).strip() != "true":
                raise RuntimeError("the app stopped; the end of its log:\n" + "\n".join(
                    self.redact(self.app_log()).splitlines()[-30:]))
            if self.answers():
                self.answered = time.time()
                return
            time.sleep(2)
        raise RuntimeError("the app did not answer; the end of its log:\n" + "\n".join(
            self.redact(self.app_log()).splitlines()[-30:]))

    def app_log(self):
        return self.docker("logs", self.app, check=False)

    def worker_log(self):
        return self.docker("logs", self.worker, check=False)

    def marks(self):
        """The app's lines of the image's own upkeep, each (level, message)."""
        out = []
        for line in self.app_log().splitlines():
            m = MARK.search(line)
            if m:
                out.append((m.group(1), m.group(2)))
        return out

    def sql(self, query, database="iris_db"):
        r = subprocess.run(["docker", "exec", self.db, "psql", "-X", "-q", "-U", "postgres", "-d", database,
                            "-At", "-F", "\t", "-v", "ON_ERROR_STOP=1", "-c", query],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("psql: %s" % r.stderr.strip()[-300:])
        return [line.split("\t") for line in r.stdout.splitlines()]

    def api(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method, headers={
            "Authorization": "Bearer " + self.api_key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                status, text = r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode()
        try:
            return status, json.loads(text)
        except ValueError:
            return status, text

    def cleanup(self):
        for c in (self.worker, self.app, self.broker, self.db):
            subprocess.run(["docker", "rm", "-f", "-v", c], capture_output=True)
        subprocess.run(["docker", "network", "rm", self.net], capture_output=True)


class Run:
    def __init__(self, args, work):
        self.args = args
        self.image = args.control or args.image
        self.old = args.control or args.old
        dockerfile = (ROOT / "Dockerfile").read_text()
        self.stock = re.search(r"^FROM (\S+)$", dockerfile, re.M).group(1)
        self.stack = Stack(work)
        self.results = []
        self.starts = []  # (image, None or what failed), for I2

    def check(self, tid, kind, text, fn):
        try:
            fn()
            ok, detail = True, ""
        except Exception as e:  # a check fails on any error, and the run goes on
            ok, detail = False, self.stack.redact(first_line(e))
        self.results.append((tid, kind, ok))
        print("%s [%s]%s %s %s%s" % ("ok  " if ok else "FAIL", kind, " " if kind == "new" else "",
                                     tid, text, "" if ok else ": " + detail), flush=True)

    # IRIS, started and used

    def start(self, image, worker=True):
        """The app and, unless told otherwise, the worker of an image, started together."""
        st = self.stack
        st.start_app(image)
        if worker:
            st.start_worker(image)
        st.wait_answer()

    def worker_task(self):
        """IrisCheck's manual hook on case 1, which the worker must end as a success."""
        st = self.stack
        module = st.sql("SELECT id, is_active FROM iris_module WHERE module_name = 'iris_check_module'")
        expect(module, "IrisCheck is not registered")
        if module[0][1] != "t":
            status, answer = st.api("POST", "/manage/modules/enable/%s" % module[0][0])
            expect(status == 200, "enabling IrisCheck answered %d" % status)

        def done():
            return int(st.sql("SELECT count(*) FROM celery_taskmeta WHERE status = 'SUCCESS'", "iris_tasks")[0][0])

        before = done()
        status, answer = st.api("POST", "/dim/hooks/call?cid=1", {
            "hook_name": "on_manual_trigger_case", "module_name": "iris_check_module",
            "hook_ui_name": "iris_check_module::on_manual_trigger_case", "targets": [1], "type": "case"})
        expect(status == 200, "calling IrisCheck's hook answered %d (%s)"
               % (status, (answer.get("message") if isinstance(answer, dict) else str(answer))[:120]))
        deadline = time.time() + 120
        while time.time() < deadline:
            if done() > before:
                return
            time.sleep(2)
        print("   the end of the worker's log:\n" + "\n".join(
            "   | " + line for line in st.redact(st.worker_log()).splitlines()[-15:]), flush=True)
        raise Failed("the worker ended no task within 120 seconds")

    def make_rows(self):
        """A case with a tag and a task, so that each of the four tables has rows."""
        st = self.stack
        status, answer = st.api("POST", "/manage/cases/add", {
            "case_name": "iw2x check-start", "case_description": "iw2x check-start", "case_customer": 1,
            "case_soc_id": "", "classification_id": 1})
        expect(status == 200, "adding a case answered %d" % status)
        case_id = answer["data"]["case_id"]
        status, _ = st.api("POST", "/manage/cases/update/%d" % case_id, {"case_tags": "iw2x-start"})
        expect(status == 200, "tagging the case answered %d" % status)
        status, _ = st.api("POST", "/case/tasks/add?cid=%d" % case_id, {
            "task_title": "iw2x task", "task_status_id": 1, "task_assignees_id": [1],
            "task_description": "", "task_tags": ""})
        expect(status == 200, "adding a task answered %d" % status)

    def record_start(self, image):
        """For I2: the app answers and the worker takes a task."""
        try:
            expect(self.stack.answers(), "the app does not answer")
            self.worker_task()
            self.starts.append((image, None))
        except Exception as e:
            self.starts.append((image, first_line(e)))

    # The image's upkeep

    def wait_ready(self, timeout=180, since=0):
        """The ready line among the app's lines from index `since` on; an app that logs nothing of
        the image's upkeep within 60 seconds of its first answer has none."""
        st = self.stack
        deadline = time.time() + timeout
        while time.time() < deadline:
            marks = st.marks()[since:]
            for level, text in marks:
                if text.startswith("ready: "):
                    return marks
                if text.startswith("not ready: "):
                    raise Failed("the start logged %r" % text)
            if not st.marks() and time.time() > st.answered + 60:
                raise Failed("the app logged nothing of its indexes or vacuum")
            time.sleep(2)
        raise Failed("no ready line within %d seconds" % timeout)

    def wait_mark(self, pattern, since, timeout=150):
        st = self.stack
        deadline = time.time() + timeout
        while time.time() < deadline:
            marks = st.marks()
            for i in range(since, len(marks)):
                if re.search(pattern, marks[i][1]):
                    return i
            if not marks and time.time() > st.answered + 60:
                raise Failed("the app logged nothing of its indexes or vacuum")
            time.sleep(2)
        raise Failed("no line matching %r within %d seconds" % (pattern, timeout))

    def indexes(self):
        """{name: (valid, ready)} of the iw2x_ indexes."""
        rows = self.stack.sql("SELECT c.relname, i.indisvalid, i.indisready FROM pg_index i"
                              " JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relname LIKE 'iw2x\\_%'")
        return {name: (valid == "t", ready == "t") for name, valid, ready in rows}

    def expect_valid(self):
        found = self.indexes()
        expect(sorted(found) == sorted(INDEXES), "the indexes are %s" % sorted(found))
        bad = [n for n, (valid, _) in found.items() if not valid]
        expect(not bad, "invalid: %s" % bad)

    def expect_marked(self):
        """Every page of the four tables marked in the visibility map. ANALYZE writes into pg_class
        the pages and the marked pages as they are now, and marks nothing itself; a table without
        a page would prove nothing."""
        st = self.stack
        st.sql("ANALYZE %s" % ", ".join(TABLES))
        rows = st.sql("SELECT relname, relpages, relallvisible FROM pg_class WHERE relname IN (%s)"
                      % ", ".join("'%s'" % t for t in TABLES))
        empty = [n for n, p, v in rows if int(p) == 0]
        expect(len(rows) == len(TABLES) and not empty, "tables without a page: %s" % empty)
        bad = ["%s %s of %s" % (n, v, p) for n, p, v in rows if p != v]
        expect(not bad, "pages not all marked: %s" % bad)

    def expect_built(self, marks):
        built = sorted({t.split()[2] for _, t in marks if t.startswith("building index ")})
        expect(built == sorted(INDEXES), "the start built %s" % built)
        vacuumed = sorted({t.split()[1].rstrip(":") for _, t in marks if t.startswith("vacuuming ")})
        expect(vacuumed == sorted(TABLES), "the start vacuumed %s" % vacuumed)

    def drop_indexes(self):
        for name in INDEXES:
            self.stack.sql("DROP INDEX IF EXISTS %s" % name)

    def add_rows(self, tables):
        """1,100 rows in each table, past the mark of the image's next run, 1,000 changed rows."""
        st = self.stack
        n = 1100
        tag = "iw2x-start-" + secrets.token_hex(4)
        st.sql("""
            WITH new AS (
                INSERT INTO cases (name, client_id, user_id, owner_id, open_date, status_id, description)
                SELECT 'iw2x start ' || g, 1, 1, 1, current_date, 0, 'iw2x check-start'
                FROM generate_series(1, %d) g RETURNING case_id),
            access AS (
                INSERT INTO user_case_effective_access (user_id, case_id, access_level)
                SELECT 1, case_id, 4 FROM new RETURNING case_id),
            tag AS (INSERT INTO tags (tag_title) VALUES ('%s') RETURNING id),
            links AS (
                INSERT INTO case_tags (case_id, tag_id) SELECT new.case_id, tag.id FROM new, tag
                RETURNING case_id)
            INSERT INTO case_tasks (task_title, task_case_id, task_status_id)
            SELECT 'iw2x start', case_id, 1 FROM new
            """ % (n, tag))
        if "case_tasks" in tables and tables != TABLES:
            st.sql("INSERT INTO case_tasks (task_title, task_case_id, task_status_id)"
                   " SELECT 'iw2x start more', 1, 1 FROM generate_series(1, %d)" % n)

    def backend(self, where, timeout=120):
        deadline = time.time() + timeout
        while time.time() < deadline:
            rows = self.stack.sql("SELECT pid FROM pg_stat_activity WHERE %s" % where)
            if rows:
                return int(rows[0][0])
            time.sleep(1)
        raise Failed("no backend where %s within %d seconds" % (where, timeout))

    # The checks

    def i1(self):
        self.expect_built(self.wait_ready())
        self.expect_valid()

    def i10(self):
        self.expect_marked()

    def i2(self):
        bad = ["%s: %s" % (image.split("@")[0], why) for image, why in self.starts if why]
        expect(self.starts and not bad, "; ".join(bad))

    def way_back(self, image):
        """The way back: the app and the worker of an earlier image on the database the image has used."""
        st = self.stack
        st.stop_iris()
        self.start(image)
        expect(st.answers(), "the app does not answer")
        self.worker_task()

    def i4(self):
        self.expect_valid()

    def i7(self):
        st = self.stack
        st.stop_iris()
        self.drop_indexes()
        snapshot = Session(st.db)
        try:
            snapshot.run("BEGIN ISOLATION LEVEL REPEATABLE READ")
            snapshot.run("SELECT count(*) FROM cases")
            self.start(self.image)
            while time.time() < st.answered + STALL:
                expect(st.answers(), "the app stopped answering %.0f seconds after its first answer"
                       % (time.time() - st.answered))
                time.sleep(10)
            log = st.app_log()
            boots = len(re.findall(r"Booting worker with pid", log))
            expect(boots == 1 and "WORKER TIMEOUT" not in log, "gunicorn booted its worker %d time(s)" % boots)
            self.worker_task()
            status, _ = st.api("GET", "/overview/cases?length=10")
            expect(status == 200, "the Overview answered %d" % status)
            marks = st.marks()
            expect(marks and not any(t.startswith("ready: ") for _, t in marks),
                   "while the build waits the log reads %s" % [t for _, t in marks][-3:])
            since = len(marks)
        finally:
            snapshot.run("COMMIT")
            snapshot.close()
        self.wait_ready(since=since)

    def i8(self):
        st = self.stack
        st.stop_iris()
        self.drop_indexes()
        snapshot = Session(st.db)
        try:
            snapshot.run("BEGIN ISOLATION LEVEL REPEATABLE READ")
            snapshot.run("SELECT count(*) FROM cases")
            self.start(self.image, worker=False)
            deadline = time.time() + 120
            while time.time() < deadline and not any(not v for v, _ in self.indexes().values()):
                expect(st.marks() or time.time() < st.answered + 60, "the app logged nothing of its indexes")
                time.sleep(2)
            invalid = sorted(n for n, (v, _) in self.indexes().items() if not v)
            expect(invalid, "no build was waiting")
            st.docker("kill", st.app)
            # A database connection outlives its client while it waits, so the build's is ended too.
            st.sql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE query ILIKE 'CREATE INDEX%'")
        finally:
            snapshot.run("COMMIT")
            snapshot.close()
        time.sleep(2)
        still = sorted(n for n, (v, _) in self.indexes().items() if not v)
        expect(still == invalid, "after the stop the invalid indexes are %s, not %s" % (still, invalid))
        self.start(self.image, worker=False)
        marks = self.wait_ready()
        again = [t for _, t in marks if "was left invalid by an interrupted build" in t]
        expect(again, "the next start did not log the invalid index")
        self.expect_valid()

    def i9(self):
        st = self.stack
        self.start(self.image, worker=False)
        marks = self.wait_ready()
        built = [t for _, t in marks if t.startswith("building index ")]
        expect(not built, "a start with every index present built %s" % built)
        vacuumed = sorted({t.split()[1].rstrip(":") for _, t in marks if t.startswith("vacuuming ")})
        expect(vacuumed == sorted(TABLES), "the start vacuumed %s" % vacuumed)

    def i11(self):
        st = self.stack
        since = len(st.marks())
        expect(since, "the app logged nothing of its indexes or vacuum")
        self.add_rows(TABLES)
        for table in TABLES:
            i = self.wait_mark(r"^vacuuming %s: \d+ rows changed" % table, since)
            self.wait_mark(r"^%s vacuumed in " % table, i)
        self.expect_marked()

    def i12(self):
        st = self.stack
        since = len(st.marks())
        expect(since, "the app logged nothing of its indexes or vacuum")
        lock = Session(st.db)
        try:
            lock.run("BEGIN")
            lock.run("LOCK TABLE case_tasks IN SHARE UPDATE EXCLUSIVE MODE")
            self.add_rows(["case_tasks"])
            pid = self.backend("query ILIKE 'VACUUM%case_tasks%' AND wait_event_type = 'Lock'")
            st.sql("SELECT pg_cancel_backend(%d)" % pid)
            failed = self.wait_mark(r"^vacuuming case_tasks failed", since, timeout=60)
            expect(st.marks()[failed][0] == "ERROR", "the failed run is not logged as an ERROR")
        finally:
            lock.run("COMMIT")
            lock.close()
        i = self.wait_mark(r"^vacuuming case_tasks", failed + 1)
        self.wait_mark(r"^case_tasks vacuumed in ", i)
        # The thread's connection, the one holding its advisory lock, ended.
        since = len(st.marks())
        pid = self.backend("pid IN (SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND granted)")
        st.sql("SELECT pg_terminate_backend(%d)" % pid)
        i = self.wait_mark(r"^vacuuming case_tasks", since)
        self.wait_mark(r"^case_tasks vacuumed in ", i)

    def i15(self):
        """C17: rows past the mark added to a table while a run of it waits on a lock count toward
        its next run, so a later check brings one more run of it (W4)."""
        st = self.stack
        since = len(st.marks())
        expect(since, "the app logged nothing of its indexes or vacuum")
        tasks = ("INSERT INTO case_tasks (task_title, task_case_id, task_status_id)"
                 " SELECT 'iw2x start more', 1, 1 FROM generate_series(1, 1100)")
        lock = Session(st.db)
        try:
            lock.run("BEGIN")
            lock.run("LOCK TABLE case_tasks IN SHARE UPDATE EXCLUSIVE MODE")
            st.sql(tasks)
            self.backend("query ILIKE 'VACUUM%case_tasks%' AND wait_event_type = 'Lock'")
            st.sql(tasks)
        finally:
            lock.run("COMMIT")
            lock.close()
        i = self.wait_mark(r"^case_tasks vacuumed in ", since)
        # Nothing changes now: the rows added while the run waited bring one more run.
        i = self.wait_mark(r"^vacuuming case_tasks: \d+ rows changed", i + 1)
        self.wait_mark(r"^case_tasks vacuumed in ", i)

    def i13(self):
        st = self.stack
        since = len(st.marks())
        expect(since, "the app logged nothing of its indexes or vacuum")
        st.sql("SELECT pg_stat_reset()")
        for table in TABLES:
            i = self.wait_mark(r"^vacuuming %s: its counters fell back" % table, since)
            self.wait_mark(r"^%s vacuumed in " % table, i)

    def i14(self):
        st = self.stack
        lock = Session(st.db)
        try:
            lock.run("BEGIN")
            lock.run("LOCK TABLE case_tasks IN SHARE UPDATE EXCLUSIVE MODE")
            self.start(self.image, worker=False)
            pid = self.backend("query ILIKE 'VACUUM%case_tasks%' AND wait_event_type = 'Lock'")
            st.sql("SELECT pg_cancel_backend(%d)" % pid)
            i = self.wait_mark(r"^not ready: ", 0, timeout=60)
            expect(st.marks()[i][0] == "WARNING", "the line not ready is no WARNING")
        finally:
            lock.run("COMMIT")
            lock.close()
        self.wait_mark(r"^ready: ", i + 1)

    def i16(self):
        """C19: with case_tags owned by another role, the start logs that table's line and ends not
        ready, naming it, and no ready line comes at a later check; once the table is the role's own
        again, the next start is ready."""
        st = self.stack
        owner = st.sql("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE relname = 'case_tags'")[0][0]
        st.sql("CREATE ROLE iw2x_start_other NOLOGIN")
        st.sql("ALTER TABLE case_tags OWNER TO iw2x_start_other")
        try:
            self.start(self.image, worker=False)
            i = self.wait_mark(r"^not ready: .*; not the app role's own: case_tags(;|$)", 0)
            marks = self.stack.marks()
            expect(marks[i][0] == "WARNING", "the line not ready is no WARNING")
            expect(any(t.startswith("the table case_tags is not the app role's own") for _, t in marks[:i]),
                   "the start did not log the line of case_tags")
            time.sleep(75)  # past the next check
            late = [t for _, t in st.marks()[i + 1:] if t.startswith("ready: ")]
            expect(not late, "a later check logged %r" % late[:1])
        finally:
            st.sql("ALTER TABLE case_tags OWNER TO \"%s\"" % owner)
            st.sql("DROP ROLE iw2x_start_other")
        self.start(self.image, worker=False)
        self.wait_ready()

    def main(self):
        st = self.stack
        print("-- the stock 2.4.29 on a fresh database, then %s, and back" % self.image, flush=True)
        st.start()
        self.start(self.stock)
        self.make_rows()
        self.record_start(self.stock)
        st.stop_iris()
        self.start(self.image)
        self.check("I1", "new", "swapped in under the stock 2.4.29's database: eight indexes built, four tables vacuumed, ready", self.i1)
        self.check("I10", "new", "at the ready line every page of the four tables is marked", self.i10)
        self.record_start(self.image)
        self.check("I3", "same", "back on the stock 2.4.29, it starts and runs", lambda: self.way_back(self.stock))
        self.check("I4", "new", "after that way back the eight indexes are still there, valid", self.i4)
        st.stop_iris()

        print("-- %s on a fresh database, then %s, and back" % (self.old, self.image), flush=True)
        st.new_database()
        self.start(self.old)
        self.make_rows()
        self.record_start(self.old)
        st.stop_iris()
        self.start(self.image)
        self.check("I5", "new", "swapped in under --old's database: eight indexes built, four tables vacuumed, ready", self.i1)
        self.record_start(self.image)
        self.check("I6", "same", "back on --old, it starts and runs", lambda: self.way_back(self.old))
        st.stop_iris()

        print("-- %s again, on that database" % self.image, flush=True)
        self.start(self.image)
        self.record_start(self.image)
        self.check("I9", "new", "a start with every index present builds none, vacuums the four tables, is ready", self.i9)
        self.check("I11", "new", "rows past the mark are followed by a logged vacuum of each table", self.i11)
        self.check("I12", "new", "a later run canceled, or its connection ended, is logged and run again", self.i12)
        self.check("I15", "new", "rows past the mark added while a run waits on a lock bring one more run", self.i15)
        self.check("I13", "new", "after a statistics reset the next check vacuums the four tables", self.i13)
        self.check("I14", "new", "a start whose vacuum fails ends not ready, then ready without a restart", self.i14)
        self.check("I16", "new", "a table not the app role's own: not ready naming it, then ready once it is", self.i16)
        self.check("I7", "new", "a build kept waiting past 180 seconds: the app, the worker and the Overview go on", self.i7)
        self.check("I8", "new", "a build interrupted leaves an index invalid; the next start builds it", self.i8)
        self.check("I2", "same", "on each start of the image, and of the earlier images before the swap, the app answers and the worker takes a task", self.i2)
        return self.verdict()

    def verdict(self):
        new = [ok for _, kind, ok in self.results if kind == "new"]
        same = [ok for _, kind, ok in self.results if kind == "same"]
        if not self.args.control:
            failed = [tid for tid, _, ok in self.results if not ok]
            print("%d check(s) failed" % len(failed) if failed else "all checks passed")
            return 1 if failed else 0
        good = not any(new) and all(same)
        print("%s control: %d of %d [new] check(s) fail and %d of %d [same] check(s) pass on %s"
              % ("ok  " if good else "FAIL", new.count(False), len(new), same.count(True), len(same),
                 self.image))
        return 0 if good else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("image", nargs="?")
    parser.add_argument("--old", help="the image before the swap and after the way back")
    parser.add_argument("--control", metavar="IMAGE", help="run on IMAGE as both images")
    args = parser.parse_args()
    if bool(args.control) == bool(args.image and args.old) or (args.control and (args.image or args.old)):
        parser.error("give <image> --old <image>, or --control <image>")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    work = Path(tempfile.mkdtemp(prefix="iw2x-start-"))
    run = None
    try:
        run = Run(args, work)
        return run.main()
    except Exception as e:
        text = run.stack.redact(str(e)) if run else str(e)
        print("FAIL the run stopped: %s" % text.strip())
        return 1
    finally:
        if run:
            run.stack.cleanup()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
