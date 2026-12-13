#!/usr/bin/env python3
"""The test of the Overview paged by the server, of a new tag added twice at once and of the
summary editor's conflicts, in a browser and through IRIS's API (README, "The Overview paged by
the server").

    check-app.py <image> --old <image> [--browser <path>]
    check-app.py --control <image> [--browser <path>]

The stack and the browser are those of check-ui.py, whose Stack and Profile this script loads:
IRIS from the image's entrypoint against the stock 2.4.29 database, behind the stock 2.4.29
nginx with a certificate made for the run, and a headless Chromium-family browser driven by
Playwright through profiles kept on disk. The app starts as --old, where the cases, a second
user and the tags are made, and where a first profile makes a column choice and loads the
Overview and a case; the app is then swapped for <image>, and swapped back to --old at the end.
The expected orders and sets of cases come from the database, read here, not from the app.

Each check prints "ok" or "FAIL", tagged [new], which holds only with the change, or [same],
which holds on both images. With --control, <image> is also --old, and the run passes when every
[new] check fails and every [same] check passes. The tool, the browser, the secrets and the
cleanup are check-ui.py's (see its docstring); containers and the network are named
iw2x-app-<pid>-*. The browser puts its process socket under TMPDIR, so TMPDIR must be short or
unset.
"""
import argparse
import datetime
import importlib.util
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

_spec = importlib.util.spec_from_file_location("check_ui", Path(__file__).resolve().parent / "check-ui.py")
ui = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui)
expect, Failed, first_line = ui.expect, ui.Failed, ui.first_line

IDS = [i for i, _ in ui.COLUMNS]  # the columns' identifiers, in the table's order
TITLE_OF = dict(ui.COLUMNS)
SORTABLE = [i for i in IDS if i != "tags"]
OUTCOMES = {0: "unknown", 1: "false_positive", 2: "true_positive_with_impact", 3: "not_applicable",
            4: "true_positive_without_impact", 5: "legitimate"}
FILLERS = 30
CONFLICT = "We have a conflict with the remote content."
ERROR = "The cases could not be loaded: "
# A description outside ASCII, with the line endings mixed, and two changes made on the server.
SUMMARY_U = "Zażółć gęślą jaźń\r\nline two\nline three"
SUMMARY_U2 = "Ręcznie zmieniony opis\nline two"
SUMMARY_U3 = "Opis z serwera ÉTÉ\nend"
SUMMARY_A = "plain ascii summary\nsecond line"
# The literal texts of A4 and A5: each finds its own case, and a reading as a regular expression or
# as a pattern of LIKE would find its decoy too.
LITERALS = [("dot", "k.9", "dotx", "kx9"), ("paren", "q(1", None, None), ("pct", "p%7", "pctx", "pz7"),
            ("us", "u_5", "usx", "ux5"), ("bs", "b\\3", "bsx", "b3"), ("quote", "o'2", None, None)]
RENDERED = ["ete", "ab", "b2", "quarter", "canceled", "nocls1", "user2own", "row05", "row12"]


def query_of(url):
    return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query,
                                                      keep_blank_values=True).items()}


def is_page(url):
    return url.startswith("/overview/cases?")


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


class AppStack(ui.Stack):
    """check-ui.py's stack, with the database at hand."""

    def __init__(self, work):
        super().__init__(work, prefix="iw2x-app")

    def sql(self, query):
        """The rows of a query, each a list of strings, None for NULL."""
        r = subprocess.run(["docker", "exec", self.db, "psql", "-X", "-q", "-U", "postgres", "-d",
                            "iris_db", "-At", "-F", "\t", "-P", "null=\\N", "-v", "ON_ERROR_STOP=1",
                            "-c", query], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("psql: %s" % r.stderr.strip()[-300:])
        return [[None if f == "\\N" else f for f in line.split("\t")] for line in r.stdout.splitlines()]

    def description(self, case_id):
        """A case's description, line breaks included."""
        rows = self.sql("SELECT encode(convert_to(description, 'UTF8'), 'hex') FROM cases"
                        " WHERE case_id = %d" % case_id)
        return bytes.fromhex(rows[0][0]).decode("utf-8") if rows and rows[0][0] is not None else None

    def request(self, method, path, body=None, key=None):
        """(status, answer) through nginx, whatever the status."""
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.api_base + path, data=data, method=method, headers={
            "Authorization": "Bearer " + (key or self.api_key), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, context=self.tls, timeout=120) as r:
                status, text = r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode()
        try:
            return status, json.loads(text)
        except ValueError:
            return status, text

    def stop_app(self):
        """The app stopped, then a request through nginx repeated until it answers 502 within a few
        seconds (C24). The first request after the stop waits until the kernel gives up on the app's
        address, at times past nginx's 60 s connect timeout, which answers 504; once one fails fast,
        the page's own request fails within seconds too. What each request answered is printed."""
        self.docker("stop", self.app)
        start, seen = time.time(), []
        while True:
            t = time.time()
            status, _ = self.request("GET", "/login")
            took = time.time() - t
            seen.append("%d in %.0f s" % (status, took))
            if status == 502 and took < 5:
                break
            if status not in (502, 504) or time.time() - start > 300:
                raise RuntimeError("with the app stopped nginx answered " + ", ".join(seen))
        print("   the app stopped: nginx answered %s, %.0f s in all" % (", ".join(seen), time.time() - start),
              flush=True)

    def restart_app(self):
        self.docker("start", self.app)
        self.docker("restart", self.nginx)  # it resolves the app's name once
        self._ready()


class AppProfile(ui.Profile):
    """check-ui.py's profile, signed in as a given user, with the requests it sends."""

    def __init__(self, run, name, user=ui.ADMIN, password=None):
        self.user, self.password = user, password or run.stack.password
        self.requests = []
        super().__init__(run, name)

    def _launch(self):
        super()._launch()
        base = self.run.stack.base
        self.ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
        self.ctx.on("request", lambda r: self.requests.append(
            (r.method, r.url[len(base):] if r.url.startswith(base) else r.url)))

    def login(self):
        p = self.page
        p.goto("/login")
        if "/login" not in p.url:
            return
        p.fill("#username", self.user)
        p.fill("#password", self.password)
        p.click("button[type=submit]")
        p.wait_for_url(lambda url: "/login" not in url)

    def mark(self):
        return len(self.requests)

    def pages_asked(self, mark):
        return [u for m, u in self.requests[mark:] if is_page(u)]

    def data_asked(self, mark):
        return [u for m, u in self.requests[mark:]
                if u.startswith("/overview/cases") or u.startswith("/overview/filter")]

    # The Overview

    def rows(self):
        return self.page.evaluate("() => OverviewTable.rows({order: 'current', page: 'current'})"
                                  ".data().toArray().map(r => r.case_id)")

    def info(self):
        return self.page.evaluate("() => OverviewTable.page.info()")

    def length(self, n):
        self.page.select_option("select[name=overview_table_length]", str(n))
        self.settle()

    def search(self, text):
        box = self.page.locator("#overview_table_filter input")
        box.fill("")
        if text:
            box.press_sequentially(text)
        self.settle()

    def clear_filter(self, title):
        self.filter_field(title).locator("i.fa-times-circle").click()
        self.settle()

    def order(self, ident, direction):
        self.page.evaluate("([i, d]) => OverviewTable.order([i, d]).draw()", [IDS.index(ident), direction])
        self.settle()

    def header(self, title):
        return self.page.locator("#overview_table thead tr:not(.filters) th").filter(
            has_text=re.compile(r"^\s*%s\s*$" % re.escape(title))).first

    def refresh(self, wait=False):
        """Refresh, and with wait until its data has come: 2.4.29 asks through IRIS's own loader,
        not DataTables' processing indicator."""
        p = self.page
        button = p.locator('button[onclick^="get_cases_overview"]').first
        if not wait:
            button.click()
            return
        with p.expect_response(lambda r: "/overview/filter" in r.url or "/overview/cases?" in r.url):
            button.click()
        self.settle()

    def switch(self):
        """Show closed cases, on or off, until its data has come."""
        p = self.page
        with p.expect_response(lambda r: "/overview/filter" in r.url or "/overview/cases?" in r.url):
            p.get_by_text("Show closed cases").first.click()
        self.settle()

    def table_error(self, timeout):
        """The message in the table's body, once one starts with ERROR."""
        p = self.page
        p.wait_for_function("e => Array.from(document.querySelectorAll('#overview_table tbody td'))"
                            ".some(td => td.textContent.trim().startsWith(e))", arg=ERROR, timeout=timeout)
        return p.evaluate("e => { const td = Array.from(document.querySelectorAll('#overview_table tbody td'))"
                          ".find(td => td.textContent.trim().startsWith(e));"
                          " return [td.textContent.trim(), td.children.length]; }", ERROR)

    # A case's summary

    def case(self, case_id):
        p = self.page
        self.goto(p, "/case?cid=%d" % case_id)
        p.wait_for_function("() => typeof editor !== 'undefined' && document.getElementById('fetched_crc')"
                            " && document.getElementById('fetched_crc').value !== ''")
        p.wait_for_timeout(500)
        return p

    def summary(self):
        return self.page.evaluate("() => editor.getSession().getValue()")

    def sync(self):
        """The summary's Save or Refresh button: sync_editor with its check."""
        p = self.page
        with p.expect_response(lambda r: "/case/summary/fetch" in r.url):
            p.click("#sum_refresh_btn")
        p.wait_for_timeout(1500)  # a post, if any, follows the fetch

    def posts(self, mark):
        return [u for m, u in self.requests[mark:] if m == "POST" and u.startswith("/case/summary/update")]

    def type_in_summary(self, text):
        p = self.page
        if not p.locator("#container_editor_summary").is_visible():
            p.click("#sum_edit_btn")
            p.wait_for_timeout(300)
        p.evaluate("() => { editor.focus(); editor.navigateFileEnd(); }")
        p.keyboard.type(text)
        p.wait_for_timeout(300)


class Run:
    def __init__(self, args, pw, work):
        self.args, self.pw, self.work = args, pw, work
        self.image = args.control or args.image
        self.old = args.control or args.old
        self.stack = AppStack(work)
        self.results = []
        self.ids = {}

    def check(self, tid, kind, text, fn):
        try:
            fn()
            ok, detail = True, ""
        except Exception as e:  # a check fails on any error, and the run goes on
            ok, detail = False, self.stack.redact(first_line(e))
        self.results.append((tid, kind, ok))
        print("%s [%s]%s %s %s%s" % ("ok  " if ok else "FAIL", kind, " " if kind == "new" else "",
                                     tid, text, "" if ok else ": " + detail), flush=True)

    # The data, made on --old

    def case(self, key, name, **extra):
        body = {"case_name": name, "case_description": "iw2x check-app", "case_customer": 1,
                "case_soc_id": ""}
        body.update(extra)
        case_id = self.stack.api("POST", "/manage/cases/add", body)["case_id"]
        self.ids[key] = case_id
        return case_id

    def task(self, case_id, status):
        self.stack.api("POST", "/case/tasks/add?cid=%d" % case_id, {
            "task_title": "iw2x task", "task_status_id": status, "task_assignees_id": [1],
            "task_description": "", "task_tags": ""})

    def setup(self):
        st, api = self.stack, self.stack.api
        states = [int(r[0]) for r in st.sql("SELECT state_id FROM case_state"
                                             " WHERE state_name <> 'Closed' ORDER BY state_id")]
        for i in range(FILLERS):
            c = self.case("row%02d" % i, "iw2x row %02d" % i, classification_id=1 + i % 7,
                          severity_id=1 + i % 6)
            api("POST", "/manage/cases/update/%d" % c, {"status_id": i % 6, "state_id": states[i % len(states)]})
        self.case("ete", "Été 2026 iw2x", classification_id=1)
        for key, text, decoy, decoy_text in LITERALS:
            self.case(key, "lit " + text, classification_id=2)
            if decoy:
                self.case(decoy, "lit " + decoy_text, classification_id=2)
        api("POST", "/manage/cases/update/%d" % self.case("ab", "iw2x tagged ab", classification_id=3),
            {"case_tags": "alpha,beta"})
        api("POST", "/manage/cases/update/%d" % self.case("b2", "iw2x tagged b2", classification_id=3),
            {"case_tags": "beta2"})
        quarter = self.case("quarter", "iw2x quarter done", classification_id=4)
        for status in (4, 1, 2, 3):
            self.task(quarter, status)
        self.task(self.case("canceled", "iw2x canceled task", classification_id=4), 5)
        self.case("nocls1", "iw2x no classification one")
        self.case("nocls2", "iw2x no classification two")
        self.case("noowner", "iw2x no owner", classification_id=5)
        self.case("dup", "iw2x two access rows", classification_id=5)
        self.case("user2own", "iw2x owned by the second user", classification_id=6)
        for n in range(3):
            api("POST", "/manage/cases/close/%d" % self.case("closed%d" % n, "iw2x closed %d" % n,
                                                              classification_id=6))
        self.case("sum_u", "iw2x summary outside ascii", classification_id=7)
        self.case("sum_a", "iw2x summary ascii", classification_id=7)
        self.case("race1", "iw2x race one", classification_id=7)
        self.case("race2", "iw2x race two", classification_id=7)
        self.case("ioc", "iw2x with an ioc", classification_id=7)

        self.user2_password = "Aa1!" + secrets.token_hex(16)
        st.secrets.append(self.user2_password)
        if os.environ.get("GITHUB_ACTIONS"):
            print("::add-mask::" + self.user2_password, flush=True)
        user2 = api("POST", "/manage/users/add", {"user_name": "Second User", "user_login": "second",
                                                  "user_email": "second@example.net",
                                                  "user_password": self.user2_password})
        self.user2 = user2["id"]
        self.user2_key = user2["user_api_key"]
        st.secrets.append(self.user2_key)
        if os.environ.get("GITHUB_ACTIONS"):
            print("::add-mask::" + self.user2_key, flush=True)
        api("POST", "/manage/users/%d/cases-access/update" % self.user2, {
            "cases_list": [self.ids[k] for k in ("ete", "ab", "noowner", "quarter")], "access_level": 2})
        api("POST", "/manage/cases/update/%d" % self.ids["user2own"], {"owner_id": self.user2})
        # What the API cannot make: open dates over a few days, a case without an owner, and a second
        # access row of the administrator for one case.
        for i in range(FILLERS):
            st.sql("UPDATE cases SET open_date = current_date - %d WHERE case_id = %d" % (i % 5, self.ids["row%02d" % i]))
        st.sql("UPDATE cases SET owner_id = NULL WHERE case_id = %d" % self.ids["noowner"])
        st.sql("INSERT INTO user_case_effective_access (user_id, case_id, access_level) VALUES (1, %d, 4)"
               % self.ids["dup"])

    # The oracle: what the Overview should list, read from the database

    def visible(self, user_id=1, show_closed=False, every=False):
        """The cases the Overview should list for a user; with every, all cases that have an owner,
        whoever may see them, for the sort keys of whatever the table lists."""
        rows = self.stack.sql("""
            SELECT c.case_id, c.name, c.status_id, s.severity_name, cl.name, cc.name, cs.state_name,
                   rs.status_name, c.open_date, u.name, current_date - c.open_date,
                   (SELECT count(*) FROM case_tasks t WHERE t.task_case_id = c.case_id
                    AND t.task_status_id IN (1, 2, 3)),
                   (SELECT count(*) FROM case_tasks t WHERE t.task_case_id = c.case_id
                    AND t.task_status_id = 4)
            FROM cases c
            JOIN client cl ON cl.client_id = c.client_id
            JOIN "user" u ON u.id = c.owner_id
            LEFT JOIN severities s ON s.severity_id = c.severity_id
            LEFT JOIN case_classification cc ON cc.id = c.classification_id
            LEFT JOIN case_state cs ON cs.state_id = c.state_id
            LEFT JOIN review_status rs ON rs.id = c.review_status_id
            WHERE (%s OR EXISTS (SELECT 1 FROM user_case_effective_access a WHERE a.user_id = %d
                          AND a.case_id = c.case_id AND a.access_level <> 1)) %s
            """ % ("true" if every else "false", user_id,
                   "" if show_closed or every else "AND c.close_date IS NULL"))
        cases = []
        for (case_id, name, status, severity, customer, classification, state, review, open_date,
             owner, days, open_tasks, done) in rows:
            cases.append({"case_id": int(case_id), "name": name, "status": int(status),
                          "severity": severity, "customer": customer, "classification": classification,
                          "state": state, "review": review, "open_date": open_date, "owner": owner,
                          "days": None if days is None else int(days), "open_tasks": int(open_tasks),
                          "done": int(done)})
        return cases

    @staticmethod
    def key(case, ident):
        """(0,) for an empty or missing value, else (1, the sort key of the order's §4.6)."""
        def text(v):
            return (0,) if v is None or v == "" else (1, v.lower())
        if ident in ("case_id", "title"):
            return (1, case["case_id"])
        if ident == "outcome":
            return text(OUTCOMES.get(case["status"]))
        if ident in ("severity", "customer", "classification", "owner"):
            return text(case[ident])
        if ident == "state":
            if case["state"] is None:
                return (0,)
            review = case["review"] or "Not reviewed"
            if case["state"] == "Closed":
                return text("Closed - " + review)
            return text((case["state"] + " " + ("" if review == "Not reviewed" else " - " + review)).rstrip())
        if ident == "open_since":
            return (0,) if case["days"] is None else (1, case["days"])
        if ident == "open_date":
            return (0,) if case["open_date"] is None else (1, case["open_date"])
        if ident == "tasks":
            counted = case["open_tasks"] + case["done"]
            return (0,) if not counted else (1, case["done"] / counted)
        raise ValueError(ident)

    def ordered(self, cases, ident, direction):
        groups = {}
        for c in cases:
            groups.setdefault(self.key(c, ident), []).append(c["case_id"])
        out = []
        for k in sorted(groups, reverse=direction == "desc"):
            out += sorted(groups[k], reverse=True)
        return out

    def names(self, *keys):
        return {self.ids[k] for k in keys}

    # The checks

    def filter_answers(self):
        """GET /overview/filter, open and all cases, each case and its lists in a fixed order."""
        out = []
        for path in ("/overview/filter?cid=1", "/overview/filter?cid=1&show_closed=true"):
            status, answer = self.stack.request("GET", path)
            expect(status == 200 and isinstance(answer, dict), "%s answered %s" % (path, status))
            cases = sorted(answer["data"], key=lambda c: c["case_id"])
            for c in cases:
                c["tags"] = sorted(c.get("tags") or [], key=lambda t: t.get("id", 0))
                for k in ("alerts", "note_directories"):
                    if isinstance(c.get(k), list):
                        c[k] = sorted(c[k], key=json.dumps)
            out.append(cases)
        return out

    def a11(self):
        now = self.filter_answers()
        for label, before, after in zip(("open", "all"), self.filter_old, now):
            expect([c["case_id"] for c in before] == [c["case_id"] for c in after],
                   "the %s cases differ" % label)
            for b, n in zip(before, after):
                diff = sorted(k for k in set(b) | set(n) if b.get(k) != n.get(k))
                expect(not diff, "case %d answers otherwise in %s" % (b["case_id"], diff))

    def s1(self):
        a = self.a
        mark = a.mark()
        a.overview()
        asked = a.data_asked(mark)
        expect(any(is_page(u) for u in asked) and not any(u.startswith("/overview/filter") for u in asked),
               "the Overview asked %s" % asked)
        expect("Outcome" in a.shown(), "the column choice made on --old is lost: %s" % a.shown())
        p = a.case(self.ids["sum_a"])
        scripts = [s for s in p.evaluate("() => Array.from(document.scripts).map(s => s.src)")
                   if "case.summary.js" in s]
        expect(scripts and all("case.summary.js?v=" in s for s in scripts),
               "the case page loads %s" % scripts)

    def a1(self):
        a = self.a
        mark = a.mark()
        a.overview()
        asked = a.pages_asked(mark)
        expect(asked, "the Overview asked %s for its data" % (a.data_asked(mark) or "nothing"))
        expect(query_of(asked[-1]).get("length") == "25" and len(a.rows()) == 25 and a.count() > 25,
               "the first page holds %d of %d rows" % (len(a.rows()), a.count()))
        for size in (10, 50, 100, 25):
            mark = a.mark()
            a.length(size)
            sent = [query_of(u).get("length") for u in a.pages_asked(mark)]
            expect(sent and sent[-1] == str(size) and len(a.rows()) == min(size, a.count()),
                   "the page size %d asked %s and shows %d rows" % (size, sent, len(a.rows())))

    def a2(self):
        """The two numbers against the rows the table lists, whichever those are."""
        a = self.a
        a.overview()
        a.length(100)

        def numbers(what, total=None):
            """The numbers the information line shows: '… of N entries (filtered from M total
            entries)', the part in brackets while a search or a filter is set."""
            text = a.page.locator("#overview_table_info").inner_text().strip()
            m = re.search(r"of ([\d,]+) entries(?: \(filtered from ([\d,]+) total entries\))?$", text)
            expect(m, "%s: the information line reads %r" % (what, text))
            shown, whole = int(m.group(1).replace(",", "")), int((m.group(2) or m.group(1)).replace(",", ""))
            listed = len(a.rows())
            expect(shown == listed, "%s: the information line counts %d, the table lists %d" % (what, shown, listed))
            expect(total is None or whole == total, "%s: the total reads %d, not %s" % (what, whole, total))
            return whole

        total = numbers("no search")
        expect(total == len(a.rows()), "the total reads %s for %d rows listed" % (total, len(a.rows())))
        a.search("Été")
        numbers("a search", total)
        a.search("")
        a.set_filter("Title", "lit ")
        numbers("a filter", total)
        a.clear_filter("Title")

    def a3(self):
        """Each order against the keys of the cases the table lists, whichever those are."""
        a = self.a
        p = a.overview()
        data = {c["case_id"]: c for c in self.visible(every=True)}
        first = a.rows()
        a.length(100)
        listed = a.rows()
        cases = [data[i] for i in listed if i in data]
        expect(len(cases) == len(listed), "the table lists cases without an owner: %s"
               % sorted(set(listed) - set(data)))
        want = self.ordered(cases, "case_id", "desc")
        expect(listed == want and first == want[:25], "the Overview opens with %s, not %s" % (first[:5], want[:5]))
        for ident in SORTABLE:
            for direction in ("asc", "desc"):
                a.order(ident, direction)
                want = self.ordered(cases, ident, direction)
                expect(a.rows() == want, "sorted by %s %s: %s, not %s"
                       % (ident, direction, a.rows()[:6], want[:6]))
        # Pages of ten under an order full of ties neither overlap nor skip a case.
        a.order("customer", "asc")
        whole = a.rows()
        a.length(10)
        paged = []
        for n in range((len(whole) + 9) // 10):
            p.evaluate("n => OverviewTable.page(n).draw('page')", n)
            a.settle()
            paged += a.rows()
        expect(paged == whole, "pages of ten list %d cases, %d of them distinct, for %d"
               % (len(paged), len(set(paged)), len(whole)))
        a.overview()
        before = p.evaluate("() => OverviewTable.order()")
        a.header("Tags").click()
        a.settle()
        expect(p.evaluate("() => OverviewTable.order()") == before, "Tags' header sorts")
        a.header("Customer").click()
        a.settle()
        a.header("Owner").click(modifiers=["Shift"])
        a.settle()
        order = p.evaluate("() => OverviewTable.order()")
        expect(len(order) == 1, "shift-click sorts by %d columns" % len(order))

    def a4(self):
        a = self.a
        a.overview()
        a.length(100)
        rows = {i: self.ids["row%02d" % i] for i in range(FILLERS)}
        tests = [("ÉTÉ", self.names("ete")),
                 ("row critical", {rows[i] for i in range(FILLERS) if i % 6 == 5}),
                 ('"lit k.9"', self.names("dot"))]
        tests += [(text, self.names(key)) for key, text, _, _ in LITERALS]
        for text, want in tests:
            a.search(text)
            got = set(a.rows())
            expect(got == want, "searching %r finds %s, not %s" % (text, sorted(got), sorted(want)))
        a.search("")
        # A word that only a hidden column holds: an outcome's name, no title nor other column has.
        hide = "Outcome" in a.shown()
        if hide:
            a.toggle("Outcome")
        try:
            a.search("legitimate")
            got = set(a.rows())
            want = {c["case_id"] for c in self.visible() if OUTCOMES[c["status"]] == "legitimate"}
            expect(want and got == want, "searching 'legitimate' with Outcome hidden finds %s, not %s"
                   % (sorted(got), sorted(want)))
        finally:
            a.search("")
            if hide:
                a.toggle("Outcome")

    def a5(self):
        a = self.a
        a.overview()
        a.length(100)
        tests = [("Title", text, self.names(key)) for key, text, _, _ in LITERALS]
        tests += [("Title", "ÉTÉ", self.names("ete")), ("Tags", "Beta", self.names("ab"))]
        for title, text, want in tests:
            a.set_filter(title, text)
            got = set(a.rows())
            a.clear_filter(title)
            expect(got == want, "%s's filter %r finds %s, not %s" % (title, text, sorted(got), sorted(want)))
        expect(not a.filter_field("Tasks").locator("input").is_visible(), "Tasks has a filter field")
        a.set_filter("Title", "lit")
        a.search("k.9")
        got = set(a.rows())
        a.search("")
        a.clear_filter("Title")
        expect(got == self.names("dot"), "a filter with a search finds %s" % sorted(got))

    def a6(self):
        a = self.a
        p = a.overview()
        box = p.locator("#overview_table_filter input")
        box.click()
        mark = a.mark()
        box.press_sequentially("abcdef", delay=50)
        a.settle()
        sent = a.pages_asked(mark)
        a.search("")
        expect(len(sent) == 1, "six characters typed at once sent %d request(s)" % len(sent))
        expect(not p.locator(".dtsb-add").count() and not p.get_by_text("Add filter", exact=True).count(),
               "the Overview has SearchBuilder")

    def cells(self, prof):
        """The rendering of the cases of RENDERED: each cell's text, and its elements' tags,
        classes and links."""
        prof.overview()
        prof.length(100)
        return prof.page.evaluate("""ids => { const out = {};
            OverviewTable.rows({page: 'current'}).every(function () {
                const d = this.data();
                if (ids.includes(d.case_id)) {
                    out[d.case_id] = Array.from(this.node().querySelectorAll('td')).map(td =>
                        [td.innerText.trim(), Array.from(td.querySelectorAll('*')).map(e => e.tagName
                         + '.' + (e.getAttribute('class') || '') + '@' + (e.getAttribute('href') || '')).join(' ')]);
                }
            });
            return out; }""", [self.ids[k] for k in RENDERED])

    def a7(self):
        r = self.r
        now = self.cells(r)
        expect(sorted(now) == sorted(self.cells_old), "the cases shown differ: %s" % sorted(now))
        for case_id in sorted(now):
            expect(now[case_id] == self.cells_old[case_id],
                   "case %s renders otherwise: %s" % (case_id, [c[0] for c in now[case_id]]))
        r.toggle("Outcome")
        r.overview()
        shown = r.shown()
        r.toggle("Outcome")
        expect("Outcome" in shown, "a column shown through the control is hidden after a reload")

    def quick_view(self, prof):
        """The quick view of the case "quarter", which no other check changes, as the page shows it,
        its time since the last update apart; and the paths it fetched."""
        p = prof.page
        case_id = self.ids["quarter"]
        name = [c for c in self.visible() if c["case_id"] == case_id][0]["name"]
        mark = prof.mark()
        p.locator(".btn-quick-view").filter(has_text=re.compile(r"^\s*%s\s*$" % re.escape(name))).first.click()
        p.locator("#caseViewModal").wait_for(state="visible")
        p.wait_for_function("n => document.querySelector('#caseViewModal .modal-title').textContent.trim() === n",
                            arg=name)
        p.wait_for_timeout(500)
        text = p.locator("#caseViewModal .modal-content").inner_text()
        p.keyboard.press("Escape")
        p.locator("#caseViewModal").wait_for(state="hidden")
        fetched = [u for m, u in prof.requests[mark:] if re.match(r"/overview/cases/%d(\?|$)" % case_id, u)]
        return re.sub(r"\d+ (second|minute|hour|day)\(s\) ago", "…", text), fetched

    def a8(self):
        a = self.a
        a.overview()
        a.length(100)
        text, fetched = self.quick_view(a)
        expect(fetched, "the quick view fetched nothing")
        old, new = self.quick_old.splitlines(), text.splitlines()
        diff = [(x, y) for x, y in zip(old, new) if x != y] or [(len(old), len(new))]
        expect(text == self.quick_old, "the quick view shows otherwise than on --old, first: %r" % (diff[0],))
        seen, unseen = self.ids["ete"], self.ids["dup"]
        s1, _ = self.stack.request("GET", "/overview/cases/%d" % seen, key=self.user2_key)
        s2, _ = self.stack.request("GET", "/overview/cases/%d" % unseen, key=self.user2_key)
        expect(s1 == 200 and s2 == 404, "the second user's quick view answers %d and %d" % (s1, s2))

    def a9(self):
        u, a = self.u, self.a
        u.overview()
        u.length(100)
        want = {c["case_id"] for c in self.visible(self.user2)}
        expect(set(u.rows()) == want and len(u.rows()) == len(want),
               "the second user sees %s, not %s" % (sorted(u.rows()), sorted(want)))
        expect(self.ids["noowner"] not in u.rows(), "the second user sees the case without an owner")
        a.overview()
        a.length(100)
        rows = a.rows()
        expect(self.ids["noowner"] not in rows, "the case without an owner is listed")
        expect(rows.count(self.ids["dup"]) == 1, "the case with two access rows shows %d times"
               % rows.count(self.ids["dup"]))
        a.switch()
        want = {c["case_id"] for c in self.visible(show_closed=True)}
        expect(set(a.rows()) == want and len(a.rows()) == len(want),
               "all cases are %d rows, not %d" % (len(a.rows()), len(want)))

    def a10(self):
        a = self.a
        p = a.overview()
        lock = Session(self.stack.db)
        try:
            lock.run("BEGIN")
            lock.run("LOCK TABLE user_case_effective_access IN ACCESS EXCLUSIVE MODE")
            start = time.time()
            a.refresh()
            try:
                text, children = a.table_error(45000)
            except Exception:
                raise Failed("no error in the table after 45 seconds")
            took = time.time() - start
            info = p.locator("#overview_table_info").inner_text().strip()
        finally:
            lock.run("COMMIT")
            lock.close()
        expect(25 <= took <= 40, "the error came after %.0f seconds" % took)
        expect(info == "", "the information line reads %r" % info)
        a.refresh(wait=True)
        expect(len(a.rows()) > 0, "Refresh shows no rows once the lock is gone")

    def a12(self):
        a = self.a
        a.overview()
        a.search("0.25")
        found = a.count()
        a.search("")
        expect(found == 0, "searching 0.25 finds %d case(s)" % found)

    def a13(self):
        a = self.a
        a.overview()
        a.length(100)
        data = {c["case_id"]: c for c in self.visible(every=True)}
        for ident in ("classification", "tasks"):
            for direction in ("asc", "desc"):
                a.order(ident, direction)
                got = a.rows()
                cases = [data[i] for i in got if i in data]
                want = self.ordered(cases, ident, direction)
                empty = {c["case_id"] for c in cases if self.key(c, ident) == (0,)}
                expect(empty, "no case without a %s is listed" % ident)
                expect(got == want, "sorted by %s %s, the empty ones come as %s at %s, not as %s at %s"
                       % (ident, direction, [i for i in got if i in empty],
                          [got.index(i) for i in got if i in empty],
                          [i for i in want if i in empty], [want.index(i) for i in want if i in empty]))

    def a14(self):
        a, st = self.a, self.stack
        p = a.overview()
        try:
            st.stop_app()
            a.refresh()
            try:
                text, children = a.table_error(20000)
            except Exception:
                raise Failed("no error in the table with the app stopped")
        finally:
            st.restart_app()
        expect(text == ERROR + "HTTP 502 Bad Gateway" and children == 0,
               "with the app stopped the table shows %r (%d element(s))" % (text, children))
        # The table shows rows again before nginx stops, so that the error read next is the new one.
        a.refresh(wait=True)
        expect(len(a.rows()) > 0, "Refresh shows no rows once the app runs again")
        st.docker("stop", st.nginx)
        try:
            a.refresh()
            try:
                text, children = a.table_error(20000)
            except Exception:
                raise Failed("no error in the table with nginx stopped")
        finally:
            st.docker("start", st.nginx)
            st._ready()
        expect(text == ERROR + "no answer from the server" and children == 0,
               "with nginx stopped the table shows %r (%d element(s))" % (text, children))
        a.refresh(wait=True)
        expect(len(a.rows()) > 0, "Refresh shows no rows once both run again")

    def a15(self):
        a, st = self.a, self.stack
        p = a.overview()

        def counted(mark, what):
            sent = a.pages_asked(mark)
            expect(sent, "%s sent no request" % what)
            return query_of(sent[-1]).get("counts") != "false"

        held = a.info()
        for what, act in (("a page click", lambda: (p.locator("#overview_table_paginate .paginate_button.next")
                                                     .first.click(), a.settle())),
                          ("a sort", lambda: (a.header("Customer").click(), a.settle())),
                          ("a page size", lambda: a.length(10))):
            mark = a.mark()
            act()
            expect(not counted(mark, what), "%s counted again" % what)
            info = a.info()
            expect((info["recordsTotal"], info["recordsDisplay"]) == (held["recordsTotal"], held["recordsDisplay"]),
                   "after %s the numbers read %s" % (what, info))
        for what, act in (("a search", lambda: a.search("iw2x")),
                          ("a filter", lambda: a.set_filter("Title", "row")),
                          ("the switch", a.switch),
                          ("Refresh", lambda: a.refresh(wait=True))):
            mark = a.mark()
            act()
            expect(counted(mark, what), "%s did not count" % what)
        # A counting draw that fails: the next sort counts, and the page click after it does not.
        a.overview()
        try:
            st.stop_app()
            a.search("iw2x")  # more cases than a page, so that the next page click has a page to go to
        finally:
            st.restart_app()
        mark = a.mark()
        a.header("Customer").click()
        a.settle()
        expect(counted(mark, "the sort after a failed search"), "the sort after a failed search did not count")
        mark = a.mark()
        p.locator("#overview_table_paginate .paginate_button.next").first.click()
        a.settle()
        expect(not counted(mark, "the page click after it"), "the page click after it counted again")
        # A counting draw that a newer one overtakes.
        a.overview()
        lock = Session(st.db)
        try:
            lock.run("BEGIN")
            lock.run("LOCK TABLE user_case_effective_access IN ACCESS EXCLUSIVE MODE")
            mark = a.mark()
            box = p.locator("#overview_table_filter input")
            box.fill("row")
            deadline = time.time() + 10
            while not a.pages_asked(mark) and time.time() < deadline:
                p.wait_for_timeout(100)
            mark = a.mark()
            a.header("Customer").click()
            p.wait_for_timeout(500)
        finally:
            lock.run("COMMIT")
            lock.close()
        a.settle()
        expect(counted(mark, "the sort that overtook a search"), "the sort that overtook a search did not count")
        mark = a.mark()
        p.locator("#overview_table_paginate .paginate_button.next").first.click()
        a.settle()
        expect(not counted(mark, "the page click after it"), "the page click after the overtaking sort counted again")

    def a16(self):
        """C18: values the route does not allow answer 400 in IRIS's envelope, a NUL in the search
        and in a filter included, and a request after them answers 200."""
        st = self.stack
        for query in ("length=7", "order=tags", "dir=up", "start=-1", "filter_tasks=1",
                      "search=a%00b", "filter_title=a%00b"):
            status, answer = st.request("GET", "/overview/cases?" + query)
            envelope = isinstance(answer, dict) and answer.get("status") == "error"
            expect(status == 400 and envelope, "%s answers %d%s" % (query, status, "" if envelope else ", not in IRIS's envelope"))
        status, _ = st.request("GET", "/overview/cases?search=a")
        expect(status == 200, "the request after them answers %d" % status)

    def e1(self):
        st, a = self.stack, self.a
        case_id = self.ids["sum_u"]
        st.sql("UPDATE cases SET description = %s WHERE case_id = %d" % (literal(SUMMARY_U), case_id))
        before = self.activities(case_id)
        a.case(case_id)
        mark = a.mark()
        a.sync()
        expect(not a.posts(mark), "a sync without a change posted %d time(s)" % len(a.posts(mark)))
        expect(self.activities(case_id) == before, "a sync without a change logged an update")

    def e2(self):
        st, a = self.stack, self.a
        case_id = self.ids["sum_u"]
        st.sql("UPDATE cases SET description = %s WHERE case_id = %d" % (literal(SUMMARY_U2), case_id))
        mark = a.mark()
        a.sync()
        conflict = a.page.locator(".swal-modal").is_visible()
        if conflict:
            a.page.locator(".swal-button--confirm").click()
            a.page.wait_for_timeout(500)
        expect(not conflict, "a change on the server made a conflict")
        expect(a.summary() == SUMMARY_U2, "the editor holds %r" % a.summary())
        expect(not a.posts(mark), "the sync posted")

    def e3(self):
        st, a = self.stack, self.a
        case_id = self.ids["sum_u"]
        p = a.page
        a.type_in_summary(" local-edit")
        local = a.summary()
        st.sql("UPDATE cases SET description = %s WHERE case_id = %d" % (literal(SUMMARY_U3), case_id))
        with p.expect_response(lambda r: "/case/summary/fetch" in r.url):
            p.click("#sum_refresh_btn")
        try:
            p.locator(".swal-modal").wait_for(state="visible", timeout=5000)
        except Exception:
            raise Failed("no conflict was shown")
        message = p.locator(".swal-modal .swal-text").inner_text()
        p.locator(".swal-button--confirm").click()
        p.wait_for_timeout(1500)
        clipboard = p.evaluate("() => navigator.clipboard.readText()")
        expect(CONFLICT in message, "the message reads %r" % message[:80])
        expect(clipboard == local, "the clipboard holds %r, not the local text" % clipboard[:60])
        expect(a.summary() == SUMMARY_U3, "after the conflict the editor holds %r" % a.summary())
        badge = p.locator("#last_saved").inner_text().strip()
        expect(badge == "Changes saved", "after the conflict the badge reads %r" % badge)
        mark = a.mark()
        a.sync()
        expect(not a.posts(mark), "the next sync posted")
        held = self.stack.description(case_id)
        expect(held == SUMMARY_U3, "the server's description became %r" % held)

    def e4(self):
        st, a = self.stack, self.a
        case_id = self.ids["sum_a"]
        st.sql("UPDATE cases SET description = %s WHERE case_id = %d" % (literal(SUMMARY_A), case_id))
        a.case(case_id)
        mark = a.mark()
        a.sync()
        expect(not a.posts(mark), "a sync of ASCII text without a change posted")
        a.type_in_summary(" typed")
        text = a.summary()
        mark = a.mark()
        a.sync()
        expect(a.posts(mark), "typing then saving posted nothing")
        held = self.stack.description(case_id)
        expect(held == text, "the server holds %r, not the editor's text" % (held or "")[:60])

    def activities(self, case_id):
        status, answer = self.stack.request("GET", "/case/activities/list?cid=%d" % case_id)
        expect(status == 200, "the activities answered %d" % status)
        return len([x for x in answer["data"] if "summary" in (x.get("activity_desc") or "").lower()])

    def race(self, requests, tag):
        """The requests, each (method, path, body), made to interleave on the insert of the tag:
        a session holds the table in SHARE mode until both wait on it."""
        st = self.stack
        lock = Session(st.db)
        results = [None] * len(requests)

        def send(i, method, path, body):
            results[i] = st.request(method, path, body)

        threads = [threading.Thread(target=send, args=(i,) + r) for i, r in enumerate(requests)]
        try:
            lock.run("BEGIN")
            lock.run("LOCK TABLE tags IN SHARE MODE")
            for t in threads:
                t.start()
            deadline, waiting = time.time() + 60, 0
            while time.time() < deadline:
                waiting = int(st.sql("SELECT count(*) FROM pg_locks l JOIN pg_class c ON c.oid = l.relation"
                                     " WHERE c.relname = 'tags' AND NOT l.granted")[0][0])
                if waiting >= len(requests):
                    break
                time.sleep(0.2)
        finally:
            lock.run("COMMIT")
            lock.close()
        for t in threads:
            t.join(120)
        expect(waiting >= len(requests), "the requests did not interleave (%d waited)" % waiting)
        failed = [s for s, a in results if not (s == 200 and isinstance(a, dict) and a.get("status") == "success")]
        expect(not failed, "%d of %d requests failed (%s)" % (len(failed), len(requests), failed))
        rows = st.sql("SELECT id FROM tags WHERE tag_title = '%s'" % tag)
        expect(len(rows) == 1, "the database has %d tag(s) %s" % (len(rows), tag))
        return int(rows[0][0])

    def linked(self, case_id, tag_id):
        return bool(self.stack.sql("SELECT 1 FROM case_tags WHERE case_id = %d AND tag_id = %d" % (case_id, tag_id)))

    def b1(self):
        tag = "iw2x-race-" + secrets.token_hex(4)
        cases = [self.ids["race1"], self.ids["race2"]]
        tag_id = self.race([("POST", "/manage/cases/update/%d" % c, {"case_tags": tag}) for c in cases], tag)
        expect(all(self.linked(c, tag_id) for c in cases), "a case does not link the tag")

    def b2(self):
        tag = "iw2x-template-" + secrets.token_hex(4)
        template = self.stack.api("POST", "/manage/case-templates/add", {"case_template_json": json.dumps({
            "name": "iw2x-" + tag, "display_name": tag, "summary": "iw2x template", "tags": [tag]})})["id"]
        body = {"case_name": "iw2x from a template", "case_description": "iw2x check-app", "case_customer": 1,
                "case_soc_id": "", "case_template_id": str(template)}
        tag_id = self.race([("POST", "/manage/cases/add", body)] * 2, tag)
        cases = [int(r[0]) for r in self.stack.sql("SELECT case_id FROM cases WHERE name LIKE '%%iw2x from a template'")]
        expect(len(cases) == 2 and all(self.linked(c, tag_id) for c in cases),
               "the cases made from the template link the tag: %s" % [self.linked(c, tag_id) for c in cases])

    def b3(self):
        st = self.stack
        tag = "iw2x-alone-" + secrets.token_hex(4)
        st.api("POST", "/manage/cases/update/%d" % self.ids["ioc"], {"case_tags": tag})
        rows = st.sql("SELECT id FROM tags WHERE tag_title = '%s'" % tag)
        expect(len(rows) == 1 and self.linked(self.ids["ioc"], int(rows[0][0])), "the case does not link its tag")
        tag2 = "iw2x-ioc-" + secrets.token_hex(4)
        ioc = st.api("POST", "/case/ioc/add?cid=%d" % self.ids["ioc"], {
            "ioc_value": "203.0.113.7", "ioc_type_id": 76, "ioc_tlp_id": 2, "ioc_description": "",
            "ioc_tags": tag2})
        held = st.sql("SELECT ioc_tags FROM ioc WHERE ioc_id = %d" % ioc["ioc_id"])[0][0]
        expect(tag2 in (held or "").split(","), "the IOC's tags field holds %r" % held)
        expect(len(st.sql("SELECT id FROM tags WHERE tag_title = '%s'" % tag2)) == 1, "the IOC's tag is not a tag")

    def s2(self):
        a = self.a
        mark = a.mark()
        a.overview()
        asked = a.data_asked(mark)
        expect(any(u.startswith("/overview/filter") for u in asked) and not any(is_page(u) for u in asked),
               "the Overview asked %s" % asked)
        shown = a.shown()
        expect("Outcome" in shown and "Owner" not in shown, "the column choice reads %s" % shown)
        p = a.case(self.ids["sum_a"])
        scripts = [s for s in p.evaluate("() => Array.from(document.scripts).map(s => s.src)")
                   if "case.summary.js" in s]
        expect(scripts and not any("?v=" in s for s in scripts), "the case page loads %s" % scripts)

    def main(self):
        stack = self.stack
        print("-- %s, the stock database and nginx; cases, a second user, tags" % self.old, flush=True)
        stack.start(self.old)
        self.setup()
        self.a = AppProfile(self, "a")
        self.r = AppProfile(self, "r")
        self.a.overview()
        self.a.toggle("Outcome")
        self.a.case(self.ids["sum_a"])
        self.cells_old = self.cells(self.r)
        self.quick_old = self.quick_view(self.r)[0]
        self.filter_old = self.filter_answers()

        print("-- swap to %s" % self.image, flush=True)
        stack.swap(self.image)
        self.check("A11", "same", "GET /overview/filter answers as on --old", self.a11)
        self.check("S1", "new", "the profile that used --old gets the new Overview and summary editor", self.s1)
        self.check("A1", "new", "the Overview asks the server for one page, in the page sizes of 2.4.29", self.a1)
        self.check("A2", "same", "the information line counts the cases seen, and those a search or filter finds", self.a2)
        self.check("A3", "new", "the newest case first; each column sorts by its key, ties by case number", self.a3)
        self.check("A4", "same", "the search: words in any column, a hidden one too, quotes, letter case, characters read literally", self.a4)
        self.check("A5", "new", "a filter reads its text literally; Tags matches a whole tag; Tasks has no field", self.a5)
        self.check("A6", "new", "six characters typed at once send one request; no SearchBuilder", self.a6)
        self.check("A7", "same", "the cells render as on --old; the column control and its choice work", self.a7)
        self.check("A8", "new", "the quick view fetches its case and shows what --old shows for it", self.a8)
        self.u = AppProfile(self, "u", user="second", password=self.user2_password)
        self.check("A9", "same", "a user sees exactly their cases, each once, none without an owner", self.a9)
        self.check("A10", "new", "a query stopped at 30 seconds shows an error, and the next request runs", self.a10)
        self.check("A12", "same", "Tasks is not searched", self.a12)
        self.check("A13", "new", "empty values first ascending and last descending, ties by case number", self.a13)
        self.check("A14", "new", "an answer that is not IRIS's shows its status, as text", self.a14)
        self.check("A15", "new", "the page keeps the numbers it counted for the switch, search and filters", self.a15)
        self.check("A16", "new", "values the route does not allow answer 400, a NUL in the search or a filter included", self.a16)
        self.check("E1", "new", "a sync of text outside ASCII without a change posts nothing", self.e1)
        self.check("E2", "new", "a change on the server with no local change replaces the text", self.e2)
        self.check("E3", "new", "a conflict: the message, the clipboard, then the server's description", self.e3)
        self.check("E4", "same", "ASCII text: a sync without a change posts nothing, typing posts", self.e4)
        self.check("B1", "new", "two requests through add_db_tag, interleaved, both succeed", self.b1)
        self.check("B2", "new", "two requests through Tags.save(), interleaved, both succeed", self.b2)
        self.check("B3", "same", "a new tag added alone links to its case and stays in an IOC's field", self.b3)
        self.u.close()
        self.r.close()
        self.a.overview()
        self.a.toggle("Owner")  # the choice that S2 reads after the way back

        print("-- back to %s" % self.old, flush=True)
        stack.swap(self.old)
        self.check("S2", "same", "after the way back: the Overview and summary editor of --old, the choice kept", self.s2)
        self.a.close()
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


def literal(text):
    """A PostgreSQL literal for text that may hold quotes, backslashes and line breaks."""
    return "E'%s'" % text.replace("\\", "\\\\").replace("'", "\\'").replace("\r", "\\r").replace("\n", "\\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("image", nargs="?")
    parser.add_argument("--old", help="the image before the swap and after the way back")
    parser.add_argument("--control", metavar="IMAGE", help="run on IMAGE as both images")
    parser.add_argument("--browser", help="a Chromium-family browser instead of Google Chrome")
    args = parser.parse_args()
    if bool(args.control) == bool(args.image and args.old) or (args.control and (args.image or args.old)):
        parser.error("give <image> --old <image>, or --control <image>")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    work = Path(tempfile.mkdtemp(prefix="iw2x-app-"))
    run = None
    try:
        with sync_playwright() as pw:
            run = Run(args, pw, work)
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
