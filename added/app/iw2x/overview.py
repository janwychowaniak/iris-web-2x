#  iris-web-2x: the Overview paged by the server (README, "The Overview paged by the server").
#  Part of iris-web-2x, a derivative of DFIR-IRIS; LGPL-3.0-or-later, as DFIR-IRIS.
"""The Overview's routes and their queries.

GET /overview/cases answers one page of the cases a user may see, sorted, searched and filtered
by the server, and, unless asked for the page alone (counts=false), its counts; its
Server-Timing header gives the milliseconds of each part. GET /overview/cases/<case_id> answers
the quick view of one case. The queries read the indexes maintenance.py builds; those of one
request share one budget of 30 seconds, each under the milliseconds left of it.
"""
import datetime
import re
import time

from flask import Blueprint, request
from flask_login import current_user
from sqlalchemy.exc import DBAPIError

from app import db
from app.models.models import CaseStatus
from app.util import ac_api_requires, response_error, response_success

iw2x_overview_blueprint = Blueprint('iw2x_overview', __name__)

BUDGET_MS = 30000
STOPPED = 'The request ran longer than 30 seconds and was stopped.'
LENGTHS = (10, 25, 50, 100)
COLUMNS = ('outcome', 'case_id', 'severity', 'title', 'customer', 'classification', 'state', 'tags',
           'open_since', 'open_date', 'tasks', 'owner')
SORTABLE = tuple(c for c in COLUMNS if c != 'tags')
FILTERABLE = tuple(c for c in COLUMNS if c != 'tasks')
OUTCOMES = [s.name for s in sorted(CaseStatus, key=lambda s: s.value)]
# JavaScript's \s, as 2.4.29's isWhiteSpace tests a title.
JS_SPACE = set('\t\n\v\f\r       　﻿') | {chr(c) for c in range(0x2000, 0x200b)}
SPACE = '^[\\t\\n\\v\\f\\r \\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000\\ufeff]+$'
TITLE = "(CASE WHEN c.name ~ %(space)s THEN '#' || c.case_id ELSE coalesce(c.name, '') END)"


class Stopped(Exception):
    """The request's budget is spent."""


def state_text(s, r):
    """The state's text as 2.4.29's renderer composes it with the review status, without its
    trailing spaces."""
    return ("rtrim(CASE WHEN {s}.state_name = 'Closed' THEN 'Closed - ' || coalesce({r}.status_name, 'Not reviewed')"
            " WHEN coalesce({r}.status_name, 'Not reviewed') = 'Not reviewed' THEN {s}.state_name"
            " ELSE {s}.state_name || '  - ' || {r}.status_name END)").format(s=s, r=r)


def words(search):
    """The search box's text split as DataTables 1.10.16's smart search splits it."""
    out = []
    for word in re.findall(r'"[^"]+"|[^ ]+', search) or ['']:
        if word.startswith('"'):
            m = re.match(r'^"(.*)"$', word, re.S)
            word = m.group(1) if m else word
        out.append(word.replace('"', '', 1))
    return out


def can_hold(col, word):
    """Whether a column's searched text can hold the word at all."""
    if col == 'case_id':
        return re.fullmatch(r'[0-9]*', word) is not None
    if col in ('open_since', 'open_date'):
        return re.fullmatch(r'[0-9-]*', word) is not None
    return col != 'tasks'


def column_match(col, p, word, contains=True):
    """A condition on c: the column's searched text contains %(p)s, folded; for a filter of Tags,
    one of the case's tags equals it."""
    has = "strpos(lower({}), lower(%({})s)) > 0"
    if col == 'outcome':
        return ("c.status_id = ANY (ARRAY(SELECT v - 1 FROM unnest(%(outcomes)s::text[]) WITH ORDINALITY u(n, v)"
                " WHERE " + has.format("n", p) + "))")
    if col == 'case_id':
        return "strpos(c.case_id::text, %({})s) > 0".format(p)
    if col == 'severity':
        return ("c.severity_id = ANY (ARRAY(SELECT severity_id FROM severities WHERE "
                + has.format("severity_name", p) + "))")
    if col == 'title':
        # '#' and the number decide only for a word of '#', digits and \s.
        if all(ch in JS_SPACE or ch == '#' or ch.isdigit() for ch in word):
            return has.format(TITLE, p)
        return has.format("coalesce(c.name, '')", p)
    if col == 'customer':
        return "c.client_id = ANY (ARRAY(SELECT client_id FROM client WHERE " + has.format("name", p) + "))"
    if col == 'classification':
        return ("c.classification_id = ANY (ARRAY(SELECT id FROM case_classification WHERE "
                + has.format("name", p) + "))")
    if col == 'state':
        return ("(c.state_id * 1000 + coalesce(c.review_status_id, 0)) = ANY (ARRAY("
                "SELECT s.state_id * 1000 + coalesce(r.id, 0) FROM case_state s"
                " CROSS JOIN (SELECT id, status_name FROM review_status UNION ALL SELECT NULL, NULL) r"
                " WHERE " + has.format(state_text("s", "r"), p) + "))")
    if col == 'tags':
        if contains and ',' in word:
            # A word with a comma can span two tags of the joined text.
            return has.format("(SELECT string_agg(t.tag_title, ',' ORDER BY t.id) FROM case_tags ct"
                              " JOIN tags t ON t.id = ct.tag_id WHERE ct.case_id = c.case_id)", p)
        cond = has.format("tag_title", p) if contains else "lower(tag_title) = lower(%({})s)".format(p)
        # A case's tags are probed only once some tag matches.
        return ("(EXISTS (SELECT 1 FROM tags WHERE " + cond + ") AND EXISTS (SELECT 1 FROM case_tags ct"
                " WHERE ct.case_id = c.case_id AND ct.tag_id = ANY (ARRAY(SELECT id FROM tags WHERE " + cond + "))))")
    if col == 'open_since':
        return "strpos((%(today)s::date - c.open_date)::text, %({})s) > 0".format(p)
    if col == 'open_date':
        return "strpos(to_char(c.open_date, 'YYYY-MM-DD'), %({})s) > 0".format(p)
    if col == 'owner':
        return "c.owner_id = ANY (ARRAY(SELECT id FROM \"user\" WHERE " + has.format("name", p) + "))"
    raise ValueError(col)


SORT = {
    'outcome': ("CASE c.status_id " + " ".join("WHEN %d THEN '%s'" % (i, n) for i, n in enumerate(OUTCOMES))
                + " END COLLATE \"C\"", ""),
    'severity': ("NULLIF(lower(sv.severity_name), '') COLLATE \"C\"",
                 "LEFT JOIN severities sv ON sv.severity_id = c.severity_id"),
    'customer': ("NULLIF(lower(cl.name), '') COLLATE \"C\"", "LEFT JOIN client cl ON cl.client_id = c.client_id"),
    'classification': ("NULLIF(lower(cc.name), '') COLLATE \"C\"",
                       "LEFT JOIN case_classification cc ON cc.id = c.classification_id"),
    'state': ("NULLIF(lower(" + state_text("st", "rs") + "), '') COLLATE \"C\"",
              "LEFT JOIN case_state st ON st.state_id = c.state_id"
              " LEFT JOIN review_status rs ON rs.id = c.review_status_id"),
    'owner': ("NULLIF(lower(o.name), '') COLLATE \"C\"", "LEFT JOIN \"user\" o ON o.id = c.owner_id"),
    'open_since': ("(%(today)s::date - c.open_date)", ""),
    'open_date': ("c.open_date", ""),
    'tasks': ("k.share", "LEFT JOIN (SELECT task_case_id, count(*) FILTER (WHERE task_status_id = 4)::float8"
              " / count(*) AS share FROM case_tasks WHERE task_status_id BETWEEN 1 AND 4 GROUP BY task_case_id) k"
              " ON k.task_case_id = c.case_id"),
}

VISIBLE = ("c.owner_id IS NOT NULL AND EXISTS (SELECT 1 FROM user_case_effective_access a"
           " WHERE a.user_id = %(user)s AND a.case_id = c.case_id AND a.access_level <> 1)")


def conditions(req, params):
    """The search's and the filters' conditions on c, each word or filter one of them."""
    out = []
    for i, word in enumerate(words(req['search'])):
        if not word:
            continue
        p = 'w%d' % i
        params[p] = word
        out.append("(" + " OR ".join(column_match(col, p, word) for col in COLUMNS if can_hold(col, word)) + ")")
    for col, text in sorted(req['filters'].items()):
        p = 'f_' + col
        params[p] = text
        out.append(column_match(col, p, text, contains=False) if can_hold(col, text) else "false")
    return out


def base_params(req):
    return {'user': req['user'], 'today': req['today'], 'space': SPACE, 'outcomes': OUTCOMES}


def page_query(req):
    """One query: the ids of the page's cases from the indexes, then their rows, tags and tasks."""
    params = base_params(req)
    order, direction = req['order'], req['dir']
    if order in ('case_id', 'title'):
        join, by = "", "c.case_id " + direction.upper()
    else:
        key, join = SORT[order]
        by = "%s %s NULLS %s, c.case_id DESC" % (key, direction.upper(), "FIRST" if direction == 'asc' else "LAST")
    where = (["c.close_date IS NULL"] if not req['closed'] else []) + [VISIBLE] + conditions(req, params)
    params.update(start=req['start'], length=req['length'])
    sql = ("WITH ids AS (SELECT c.case_id, row_number() OVER () AS pos FROM (SELECT c.case_id FROM cases c "
           + join + " WHERE " + " AND ".join(where) + " ORDER BY " + by + " LIMIT %(length)s OFFSET %(start)s) c)"
           " SELECT c.case_id, c.name, c.status_id, c.open_date, %(today)s::date - c.open_date,"
           " sv.severity_id, sv.severity_name, cl.client_id, cl.name, cc.id, cc.name, st.state_id, st.state_name,"
           " rs.id, rs.status_name, o.id, o.name,"
           " (SELECT json_agg(json_build_object('id', t.id, 'tag_title', t.tag_title) ORDER BY t.id)"
           " FROM case_tags ct JOIN tags t ON t.id = ct.tag_id WHERE ct.case_id = c.case_id),"
           " k.open, k.done, k.total"
           " FROM ids JOIN cases c ON c.case_id = ids.case_id"
           " LEFT JOIN severities sv ON sv.severity_id = c.severity_id"
           " LEFT JOIN client cl ON cl.client_id = c.client_id"
           " LEFT JOIN case_classification cc ON cc.id = c.classification_id"
           " LEFT JOIN case_state st ON st.state_id = c.state_id"
           " LEFT JOIN review_status rs ON rs.id = c.review_status_id"
           " LEFT JOIN \"user\" o ON o.id = c.owner_id"
           " CROSS JOIN LATERAL (SELECT count(*) FILTER (WHERE t.task_status_id BETWEEN 1 AND 3) AS open,"
           " count(*) FILTER (WHERE t.task_status_id = 4) AS done, count(*) AS total"
           " FROM case_tasks t WHERE t.task_case_id = c.case_id) k ORDER BY ids.pos")
    return sql, params


def count_query(req, with_search=True):
    """The cases the user may see under the switch, read first behind a fence, then the search's
    and the filters' conditions on them: the plan does not turn on how many the planner guesses
    pass them."""
    params = base_params(req)
    rest = conditions(req, params) if with_search else []
    sql = ("SELECT count(*) FROM (SELECT c.case_id, c.owner_id, c.client_id, c.name, c.state_id,"
           " c.review_status_id, c.status_id, c.severity_id, c.classification_id, c.open_date FROM cases c WHERE "
           + ("" if req['closed'] else "c.close_date IS NULL AND ") + VISIBLE + " OFFSET 0) c"
           + (" WHERE " + " AND ".join(rest) if rest else ""))
    return sql, params


def row(r):
    """A page's row, in the shape 2.4.29's Overview gives the fields its table renders."""
    (case_id, name, status_id, open_date, days, sev_id, sev_name, client_id, client_name, cls_id, cls_name,
     state_id, state_name, rs_id, rs_name, owner_id, owner_name, tags, n_open, n_done, n_total) = r
    return {
        'case_id': case_id, 'name': name, 'status_name': CaseStatus(status_id).name,
        'severity': {'severity_id': sev_id, 'severity_name': sev_name} if sev_id is not None else None,
        'client': {'customer_id': client_id, 'customer_name': client_name},
        'classification': {'id': cls_id, 'name': cls_name} if cls_id is not None else None,
        'state': {'state_id': state_id, 'state_name': state_name} if state_id is not None else None,
        'review_status': {'id': rs_id, 'status_name': rs_name} if rs_id is not None else None,
        'tags': tags or [],
        'case_open_since_days': days,
        'open_date': open_date.isoformat() if open_date is not None else None,
        'tasks_status': {'open_tasks': n_open, 'closed_tasks': n_done} if n_total else None,
        'owner': {'id': owner_id, 'user_name': owner_name},
    }


class Budget:
    """The queries of one request, in one transaction of their own, sharing 30 seconds."""

    def __init__(self):
        self.deadline = time.monotonic() + BUDGET_MS / 1000
        db.session.commit()
        self.conn = db.session.connection()

    def run(self, sql, params):
        """(rows, milliseconds); a query starts only with a whole millisecond left, since
        PostgreSQL 12 reads a statement_timeout of 0 as no limit."""
        left = int((self.deadline - time.monotonic()) * 1000)
        if left < 1:
            raise Stopped()
        self.conn.exec_driver_sql("SET LOCAL jit = off")
        self.conn.exec_driver_sql("SET LOCAL statement_timeout = %d" % left)
        start = time.monotonic()
        try:
            rows = self.conn.exec_driver_sql(sql, params).fetchall()
        except DBAPIError as e:
            if getattr(e.orig, 'pgcode', None) == '57014':  # query_canceled: the timeout
                raise Stopped()
            raise
        return rows, (time.monotonic() - start) * 1000

    def close(self):
        db.session.rollback()


def parse(args):
    """The request of §4.1's parameters, or the message of a 400."""
    def number(name, default):
        value = args.get(name)
        if value is None or value == '':
            return default
        if not re.fullmatch(r'[0-9]{1,9}', value):
            raise ValueError("%s must be a whole number" % name)
        return int(value)

    req = {'closed': args.get('show_closed') == 'true', 'start': number('start', 0),
           'length': number('length', 25), 'order': args.get('order') or 'case_id',
           'dir': args.get('dir') or 'desc', 'search': args.get('search') or '',
           'counts': args.get('counts') != 'false', 'draw': number('draw', 0), 'filters': {}}
    # PostgreSQL's text cannot hold a NUL, which psycopg2 refuses before it sends anything (C18).
    if '\x00' in req['search']:
        raise ValueError("search must not hold a NUL character")
    if req['length'] not in LENGTHS:
        raise ValueError("length must be one of %s" % ", ".join(str(n) for n in LENGTHS))
    if req['order'] not in SORTABLE:
        raise ValueError("order must be one of %s" % ", ".join(SORTABLE))
    if req['dir'] not in ('asc', 'desc'):
        raise ValueError("dir must be asc or desc")
    for name, value in args.items():
        if name.startswith('filter_'):
            col = name[len('filter_'):]
            if col not in FILTERABLE:
                raise ValueError("no filter for %s" % col)
            if '\x00' in value:
                raise ValueError("%s must not hold a NUL character" % name)
            if value:
                req['filters'][col] = value
    return req


@iw2x_overview_blueprint.route('/overview/cases', methods=['GET'])
@ac_api_requires()
def iw2x_overview_cases():
    try:
        req = parse(request.args)
    except ValueError as e:
        return response_error(str(e), status=400)
    req.update(user=current_user.id, today=datetime.date.today())
    budget = Budget()
    timing = []
    try:
        rows, ms = budget.run(*page_query(req))
        timing.append('page;dur=%.1f' % ms)
        data = {'draw': req['draw'], 'data': [row(r) for r in rows]}
        if req['counts']:
            started = time.monotonic()
            filtered, _ = budget.run(*count_query(req))
            data['recordsFiltered'] = filtered[0][0]
            if req['search'] or req['filters']:
                total, _ = budget.run(*count_query(req, with_search=False))
                data['recordsTotal'] = total[0][0]
            else:
                data['recordsTotal'] = data['recordsFiltered']
            timing.append('count;dur=%.1f' % ((time.monotonic() - started) * 1000))
    except Stopped:
        return response_error(STOPPED, status=503)
    finally:
        budget.close()
    answer = response_success('', data=data)
    answer.headers['Server-Timing'] = ', '.join(timing)
    return answer


QUICK_VIEW = (
    "SELECT c.case_id, c.name, c.case_uuid, o.name, u.name, c.open_date, c.close_date,"
    " (SELECT json_agg(json_build_object('id', t.id, 'tag_title', t.tag_title) ORDER BY t.id)"
    " FROM case_tags ct JOIN tags t ON t.id = ct.tag_id WHERE ct.case_id = c.case_id),"
    " st.state_description,"
    " (SELECT max(k::float8) FROM json_object_keys(c.modification_history) k),"
    " sv.severity_name, c.status_id, cl.name, cc.name_expanded, c.soc_id,"
    " (SELECT count(*) FROM alert_case_association aca WHERE aca.case_id = c.case_id),"
    " k.open, k.done, k.total, rs.status_name, rv.name, c.description"
    " FROM cases c LEFT JOIN \"user\" o ON o.id = c.owner_id LEFT JOIN \"user\" u ON u.id = c.user_id"
    " LEFT JOIN case_state st ON st.state_id = c.state_id LEFT JOIN severities sv ON sv.severity_id = c.severity_id"
    " LEFT JOIN client cl ON cl.client_id = c.client_id"
    " LEFT JOIN case_classification cc ON cc.id = c.classification_id"
    " LEFT JOIN review_status rs ON rs.id = c.review_status_id LEFT JOIN \"user\" rv ON rv.id = c.reviewer_id"
    " CROSS JOIN LATERAL (SELECT count(*) FILTER (WHERE t.task_status_id BETWEEN 1 AND 3) AS open,"
    " count(*) FILTER (WHERE t.task_status_id = 4) AS done, count(*) AS total"
    " FROM case_tasks t WHERE t.task_case_id = c.case_id) k"
    " WHERE c.case_id = %(case)s AND " + VISIBLE)


@iw2x_overview_blueprint.route('/overview/cases/<int:case_id>', methods=['GET'])
@ac_api_requires()
def iw2x_overview_case(case_id):
    budget = Budget()
    try:
        rows, _ = budget.run(QUICK_VIEW, {'case': case_id, 'user': current_user.id})
    except Stopped:
        return response_error(STOPPED, status=503)
    finally:
        budget.close()
    if not rows:
        return response_error('Case not found', status=404)
    (cid, name, uuid, owner, opener, open_date, close_date, tags, state_description, last_update, severity,
     status_id, customer, classification, soc_id, alerts, n_open, n_done, n_total, review, reviewer,
     description) = rows[0]
    return response_success('', data={
        'case_id': cid, 'name': name, 'case_uuid': str(uuid), 'owner': owner, 'opener': opener,
        'open_date': open_date.isoformat() if open_date is not None else None,
        'close_date': close_date.isoformat() if close_date is not None else None,
        'tags': tags or [], 'state_description': state_description, 'last_update': last_update,
        'severity': severity, 'status_name': CaseStatus(status_id).name, 'customer': customer,
        'classification': classification, 'soc_id': soc_id, 'alerts': alerts,
        'tasks_status': {'open_tasks': n_open, 'closed_tasks': n_done} if n_total else None,
        'review_status': review, 'reviewer': reviewer, 'description': description})
