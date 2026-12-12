#  iris-web-2x: the Overview's indexes and the vacuum of its tables (README, "The Overview paged by
#  the server"). Part of iris-web-2x, a derivative of DFIR-IRIS; LGPL-3.0-or-later, as DFIR-IRIS.
"""The upkeep of the tables the Overview's queries answer from.

After post-init, the process gunicorn runs starts one background thread with a database
connection of its own. Under a PostgreSQL advisory lock, so that one process does it at a time, the
thread keeps every index of INDEXES that is valid, drops one left invalid by an interrupted build,
and builds each missing one with CREATE INDEX CONCURRENTLY. It then vacuums the four tables of
TABLES, so that the index-only scans find their pages marked in the visibility map, and logs the
ready line. Then it checks every 60 seconds, and vacuums a table again once MARK rows have been
inserted, updated or deleted in it since its last run began, as pg_stat_user_tables counts them,
so that the rows changed while a run lasts count toward the next. Each VACUUM is throttled as
autovacuum is. An index is known by its name: a release that changes one gives it a new name.
"""
import logging
import sys
import threading
import time

# The module's own logger, app.iw2x.maintenance: IRIS's post-init leaves the logger app at INFO and
# the root logger at WARNING, which would drop the INFO lines (W5).
log = logging.getLogger(__name__)

INDEXES = [
    ('iw2x_ucea_user_case', 'user_case_effective_access',
     'ON user_case_effective_access (user_id, case_id) INCLUDE (access_level)'),
    ('iw2x_cases_open', 'cases',
     'ON cases (case_id) INCLUDE (owner_id, client_id, name, state_id, review_status_id, status_id, severity_id,'
     ' classification_id, open_date) WHERE close_date IS NULL'),
    ('iw2x_cases_all', 'cases',
     'ON cases (case_id) INCLUDE (owner_id, client_id, name, state_id, review_status_id, status_id, severity_id,'
     ' classification_id, open_date)'),
    ('iw2x_cases_open_date', 'cases',
     'ON cases (open_date NULLS FIRST, case_id) INCLUDE (owner_id) WHERE close_date IS NULL'),
    ('iw2x_cases_open_date_r', 'cases',
     'ON cases (open_date NULLS FIRST, case_id DESC) INCLUDE (owner_id) WHERE close_date IS NULL'),
    ('iw2x_cases_all_date', 'cases', 'ON cases (open_date NULLS FIRST, case_id) INCLUDE (owner_id)'),
    ('iw2x_cases_all_date_r', 'cases', 'ON cases (open_date NULLS FIRST, case_id DESC) INCLUDE (owner_id)'),
    ('iw2x_case_tasks_case', 'case_tasks', 'ON case_tasks (task_case_id) INCLUDE (task_status_id)'),
]
TABLES = ['cases', 'user_case_effective_access', 'case_tags', 'case_tasks']
MARK = 1000
CHECK = 60
LOCK = 0x69773278  # the advisory lock's key: 'iw2x'


def start():
    """The upkeep's thread, in the process gunicorn runs alone: IRIS imports gunicorn nowhere, and
    the Celery worker loads the same application without it. Flask-SQLAlchemy 3.0 gives the engine
    only inside an application context, which app/views.py does not have at import; the thread
    then uses the engine without one."""
    if 'gunicorn' not in sys.modules:
        return
    from app import app, db
    with app.app_context():
        engine = db.engine
    threading.Thread(target=Upkeep(engine).run, name='iw2x-upkeep', daemon=True).start()


class Upkeep:
    def __init__(self, engine):
        self.engine = engine
        self.conn = None
        self.counters = {}   # each table's changed rows as they stood when its last run began
        self.pending = set()  # the tables whose run failed, or is still to come
        self.ready = False
        self.waiting_logged = False
        self.valid, self.built, self.started = 0, 0, time.monotonic()
        self.lost_once = False  # the connection was lost at the last check, and is opened again soon
        self.begun = False  # the start's work done on the current connection
        self.not_owned = []  # the tables that are not the app role's own, as the last start found them
        self.failed = 0  # the index builds that failed at the last start

    # The connection, its lock

    def connect(self):
        """A connection of the thread's own, out of SQLAlchemy's pool, holding the advisory lock;
        None while another process holds it."""
        raw = self.engine.raw_connection()
        raw.detach()
        conn = raw.dbapi_connection
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,))
            held = cur.fetchone()[0]
        if not held:
            conn.close()
            if not self.waiting_logged:
                log.info('iris-web-2x: another process holds the upkeep of the indexes and the vacuum;'
                         ' it is left to that one, checked again every %d seconds' % CHECK)
                self.waiting_logged = True
            return None
        return conn

    def sql(self, query, args=()):
        with self.conn.cursor() as cur:
            cur.execute(query, args)
            return cur.fetchall() if cur.description else None

    def owned(self, table):
        return bool(self.sql("SELECT pg_get_userbyid(relowner) = current_user FROM pg_class"
                             " WHERE oid = to_regclass(%s)", (table,))[0][0])

    # A start's work

    def begin(self):
        """The indexes, then the four tables vacuumed, then the ready line."""
        started = time.monotonic()
        not_owned = self.not_owned = [t for t in TABLES if not self.owned(t)]
        for table in not_owned:
            log.warning('iris-web-2x: the table %s is not the app role\'s own; it is neither indexed nor vacuumed'
                        % table)
        built, valid, failed = 0, 0, 0
        for name, table, definition in INDEXES:
            if table in not_owned:
                continue
            state = self.sql("SELECT i.indisvalid FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid"
                             " WHERE c.relname = %s", (name,))
            if state and state[0][0]:
                valid += 1
                continue
            try:
                if state:
                    log.warning('iris-web-2x: index %s was left invalid by an interrupted build; building it again'
                                % name)
                    self.sql("DROP INDEX CONCURRENTLY IF EXISTS %s" % name)
                log.info('iris-web-2x: building index %s' % name)
                t0 = time.monotonic()
                self.sql("CREATE INDEX CONCURRENTLY %s %s" % (name, definition))
                log.info('iris-web-2x: index %s built in %.1f s' % (name, time.monotonic() - t0))
                built += 1
                valid += 1
            except Exception as e:
                if self.lost(e):
                    raise
                log.error('iris-web-2x: building index %s failed (%s); the next start tries again' % (name, first(e)))
                failed += 1
        self.valid, self.failed = valid, failed
        self.pending = {t for t in TABLES if t not in not_owned}
        self.counters = {}
        for table in TABLES:
            if table in self.pending:
                self.vacuum(table, None)
        self.started = started
        self.built = built
        self.report()

    def report(self, at_start=True):
        """The ready line once every index is valid and every table vacuumed, else at a start the
        WARNING of what is missing and why. A table that is not the app role's own counts as neither
        indexed nor vacuumed, and only a later start takes it, once it is the role's own (C19)."""
        vacuumed = len(TABLES) - len(self.pending) - len(self.not_owned)
        if self.valid == len(INDEXES) and not self.pending and not self.not_owned:
            if not self.ready:
                log.info('iris-web-2x: ready: %d of %d indexes, %d built at this start; %d of %d tables vacuumed;'
                         ' in %.1f s' % (self.valid, len(INDEXES), self.built, vacuumed, len(TABLES),
                                         time.monotonic() - self.started))
                self.ready = True
        elif at_start:
            why = (["not the app role's own: %s" % ', '.join(self.not_owned)] if self.not_owned else []) \
                + (['the next start tries again'] if self.failed else []) \
                + (['a later check tries again'] if self.pending else [])
            log.warning('iris-web-2x: not ready: %d of %d indexes; %d of %d tables vacuumed; %s'
                        % (self.valid, len(INDEXES), vacuumed, len(TABLES), '; '.join(why)))

    # The vacuum

    def changed(self):
        """Each table's rows inserted, updated and deleted, as pg_stat_user_tables counts them."""
        rows = self.sql("SELECT relname, n_tup_ins + n_tup_upd + n_tup_del FROM pg_stat_user_tables"
                        " WHERE relname = ANY (%s) AND schemaname = current_schema()", (TABLES,))
        return {name: n for name, n in rows}

    def vacuum(self, table, reason):
        """A run of the table. Its counter is read just before the run and remembered once the run
        has ended, so that the rows changed while it lasts count toward the next one."""
        log.info('iris-web-2x: vacuuming %s%s' % (table, ': ' + reason if reason else ''))
        t0 = time.monotonic()
        try:
            before = self.changed().get(table, 0)
            self.sql("SET vacuum_cost_delay = '2ms'")
            self.sql("VACUUM %s" % table)
        except Exception as e:
            if self.lost(e):
                raise
            log.error('iris-web-2x: vacuuming %s failed (%s); a later check tries again' % (table, first(e)))
            self.pending.add(table)
            return
        log.info('iris-web-2x: %s vacuumed in %.1f s' % (table, time.monotonic() - t0))
        self.pending.discard(table)
        self.counters[table] = before

    def check(self):
        """A table vacuumed again once MARK rows have changed in it since its last run began, a table
        whose run failed tried again, and one whose counters fell back vacuumed at once."""
        now = self.changed()
        for table in TABLES:
            if table not in now:
                continue
            last = self.counters.get(table)
            if table in self.pending:
                self.vacuum(table, None)
            elif last is not None and now[table] < last:
                self.vacuum(table, 'its counters fell back (statistics reset)')
            elif last is not None and now[table] - last >= MARK:
                self.vacuum(table, '%d rows changed since its last run' % (now[table] - last))
        self.report(at_start=False)

    # The thread

    def lost(self, e):
        """Whether the error lost the connection, which the next check opens again."""
        return self.conn is None or getattr(self.conn, 'closed', 1) != 0

    def run(self):
        while True:
            soon = False
            try:
                if self.conn is None or self.conn.closed:
                    self.conn = self.connect()
                    self.begun = False
                if self.conn is not None and not self.begun:
                    # A start's work, on a new connection, or again after an error during it (C20).
                    self.ready = False
                    self.begin()
                    self.begun = True
                elif self.conn is not None:
                    self.check()
                self.lost_once = False
            except Exception as e:
                if self.lost(e):
                    log.error('iris-web-2x: the upkeep lost its database connection (%s); the next check opens'
                              ' a new one and does the work of a start again' % first(e))
                    try:
                        self.conn.close()
                    except Exception:
                        pass
                    self.conn = None
                    # The first check after a loss comes soon; a database that stays away is tried
                    # again every CHECK seconds.
                    soon, self.lost_once = not self.lost_once, True
                else:
                    log.exception('iris-web-2x: the upkeep met an error it does not expect; it goes on checking')
            time.sleep(5 if soon else CHECK)


def first(e):
    text = str(e).strip().splitlines()
    return text[0] if text else type(e).__name__
