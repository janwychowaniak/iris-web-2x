# iris-web-2x

DFIR-IRIS 2.4.29 with two upstream worker fixes backported and two modules built in.

`ghcr.io/janwychowaniak/iris-web-2x:2.4.29-N` is the stock DFIR-IRIS application image,
`ghcr.io/dfir-iris/iriswebapp_app:v2.4.29`, plus ten things and nothing else:

- two fixes for the Celery worker, taken from the IRIS 3.x backend;
- a fix of 2.4.29's attribute tab buttons, which open nothing under its own Bootstrap;
- a fix of 2.4.29's start, whose database migration disables the loggers that exist at that
  moment, Celery's and gunicorn's among them;
- the Overview's columns and a note's editor, shown or hidden by each user and remembered in
  the browser, with the defaults set by the deployment;
- the Overview paged by the server: one page of cases at a time, sorted, searched, filtered
  and counted by the server, on indexes the image creates at start and on tables it keeps
  vacuumed;
- requests that create the same new tag at the same time all succeed;
- the summary editor tells its own unchanged text from a change for any text, and after a
  conflict shows the description from the server;
- the IrisFacadeRenderer module 0.2.0, built from this repository;
- a fork of the IrisWebHooks module, `1.0.9+jw.2`, in place of the stock 1.0.9;
- the image's own version, in labels, in a file and in the start log.

It runs the web application and the Celery worker exactly as the stock image does, from
the same compose file. nginx and the database stay the stock 2.4.29 images. The image is
built for linux/amd64, on the stock image pinned by digest:
`ghcr.io/dfir-iris/iriswebapp_app@sha256:d7d23026bdde593278075821d3abc8649fe28d618d5784cc9875bd7a3d05699b`.

## Why

IRIS 2.4.29 is the last release of the 2.x line, and the 3.x line is in beta. Two gaps of
the stock image stay open on 2.4.29:

- **The worker.** Its prefork pool forks the children from a parent that has already
  opened its database connections. The stock guard, a `task_prerun` handler, needs an
  application context that is pushed only after the signal, so it fails on every task.
  Hook tasks running at the same time in different children then share one connection.
  Upstream fixed this in the 3.x backend only.
- **The modules.** A module installed into running containers with pip is lost at the
  next container recreate, while its registration and hooks stay in the database. Built
  into the image, the modules survive.

## The changes to IRIS

Seventeen files of IRIS change and three are added. Each patch is in [`patches/`](patches)
and each added file in [`added/`](added), at its path under `/iriswebapp`; the build checks
every patched file's sha256 before and after patching, that the base has none of the added
files, and each added file's sha256 (`patches/added.sha256`).

| File, under `/iriswebapp` | Change | Origin |
|---|---|---|
| `app/iris_engine/module_handler/module_handler.py` | at the entry of `task_hook_wrapper`, `db.session.remove()` and `db.engine.dispose()` | [`dfir-iris/iris-backend` `294ed4a1`](https://github.com/dfir-iris/iris-backend/commit/294ed4a19bf7cfe60c75f20cacdbc79d91ce6a9f) |
| `app/iris_engine/tasker/tasks.py` | the `task_prerun` handler becomes a `worker_process_init` handler that discards the inherited pool with `db.engine.dispose(close=False)` inside an application context | [`dfir-iris/iris-backend` `9098c754`](https://github.com/dfir-iris/iris-backend/commit/9098c754089d28e9ebe448fb37a9ae55403b8b7e), its change to this file only |
| `iris-entrypoint.sh` | the start line (below) | this repository |
| `app/templates/modals/modal_attributes_nav.html`, `app/blueprints/manage/templates/modal_case_info_from_case.html`, `app/blueprints/manage/templates/modal_add_case.html` | each attribute tab button names its pane in a `data-target` (below) | this repository |
| `app/alembic/env.py` | its `fileConfig` call passes `disable_existing_loggers=False`, so the loggers that exist when the migration configures logging stay enabled (below) | this repository |
| `app/configuration.py` | reads `IW2X_OVERVIEW_COLUMNS` and `IW2X_NOTE_EDITOR` at start; the app's start log names the defaults in effect | this repository |
| `app/blueprints/overview/templates/overview.html`, `app/static/assets/js/iris/overview.js` | the Overview's column control and the choice it makes; the table paged by the server, without SearchBuilder (below) | this repository |
| `app/views.py` | registers the Overview's routes and starts the upkeep of its indexes and tables | this repository |
| `app/models/models.py`, `app/datamgmt/manage/manage_tags_db.py` | a new tag inserted with `ON CONFLICT DO NOTHING`, the tag the database holds returned (below) | this repository |
| `app/blueprints/case/templates/case.html`, `app/static/assets/js/iris/case.summary.js` | the summary editor's conflicts (below) | this repository |
| `app/iw2x/__init__.py`, `app/iw2x/overview.py`, `app/iw2x/maintenance.py` (added) | the Overview's routes and queries, and the upkeep of its indexes and tables (below) | this repository |
| `app/blueprints/case/templates/case_notes_v2.html`, `app/static/assets/js/iris/case.notes.js` | the choice to show or hide a note's editor, one for every note | this repository |

The two worker patches carry upstream's added and removed lines byte for byte, written
against the 2.4.29 files; CI proves it. The docstring of the second describes the 3.x
layout and stays as upstream wrote it: it refers to a gunicorn `post_fork` hook, which
2.4.29 does not have, and to `pool_pre_ping` in `app/db.py`, which 2.4.29 sets in
`app/__init__.py`.

**The attribute tab buttons.** In stock 2.4.29, the attribute tab buttons of the IOC,
asset, event, evidence, task, note, customer, attribute preview and case information
modals open nothing: they target a pane whose id starts with a digit (`#1_vt_report`),
which the Bootstrap 4.6.2 that 2.4.29 ships cannot select; the new-case modal's break the
same way on a tab name with punctuation. Each button now names its pane in a
`data-target` attribute selector, which holds any name; the panes and everything else in
the modals stay as they are.

**The loggers.** With `IRIS_WORKER` unset, as the upstream compose leaves it, IRIS's
post-init runs the database migration on every start of the app and of the worker.
Alembic's `env.py` then configures logging from `alembic.ini` with `fileConfig`, which by
default disables every existing logger outside those the file names and their children. In
stock 2.4.29 that silences, in the worker's pool children, Celery's lines on how each task
ended and on a signal handler that raised, and, in the gunicorn worker, gunicorn's error
log. The call now leaves those loggers enabled; the levels, handlers and formats it sets
stay as they were.

One ERROR comes with it at every start of the worker, after post-init:
`Signal handler <function setup_periodic_update_checks at 0x…> raised: TypeError("setup_periodic_update_checks() missing 1 required positional argument: 'self'")`,
with its traceback. It is IRIS 2.4.29's own fault, hidden until now by the disabled logger:
`app/iris_engine/updater/updater.py` connects that function to Celery's
`on_after_finalize` with a signature Celery cannot call, so the daily check for IRIS updates
is never scheduled at start. The image leaves it as it is.

## The Overview's columns and the notes editor

**The Overview.** A button with the column visibility icon, titled `Toggle columns`, opens a
menu of the table's columns but Title, which carries the case's link and
its quick view and stays shown. A check marks each column shown, and each entry shows or hides
its column; the last one, `Default columns`, brings back the defaults and forgets the choice. A column shown later comes with its filter
field; hiding a column empties its field and clears its filter. Export, Copy and row
selection stay absent, as in 2.4.29.

**The notes editor.** The round button beside `Save note` shows or hides a note's editor, as
in 2.4.29, and the choice now holds for every note: a note opens with its editor as the user
last left it, but for a note just created, which opens with it. Hiding the editor while it is
expanded ends the expansion, so that the rendered view takes the width.

**Where the choices live.** In the browser's storage for the IRIS site
(`iw2x.overview.columns`, `iw2x.notes.editor`), as IRIS keeps its own. They survive reloads,
new visits and signing out and in. Another browser or browser profile, another host name or
port for the same IRIS, a private window once it is closed, and clearing the site's data start
from the defaults; the users of one browser profile share its choices.

**The defaults.** Two variables of the app set them. With the upstream compose they go into
`.env`, which the compose passes to the app, and `docker compose up -d` applies a change. A
choice the user has made takes precedence over them.

| Variable | Value | Unset, empty or blank |
|---|---|---|
| `IW2X_OVERVIEW_COLUMNS` | the columns shown by default: identifiers separated by commas, in any order, spaces around them ignored; Title is shown whether listed or not | the columns 2.4.29 shows |
| `IW2X_NOTE_EDITOR` | `shown` or `hidden` | `shown` |

| Identifier | Column | Shown by 2.4.29 |
|---|---|---|
| `outcome` | Outcome | no |
| `case_id` | Case ID | no |
| `severity` | Severity | no |
| `title` | Title | always |
| `customer` | Customer | yes |
| `classification` | Classification | yes |
| `state` | State | yes |
| `tags` | Tags | yes |
| `open_since` | Open since | yes |
| `open_date` | Open date | yes |
| `tasks` | Tasks | yes |
| `owner` | Owner | yes |

A value the image cannot use, an identifier outside the table, commas and nothing else, or
anything but `shown` or `hidden` (letter case included), leaves the default of 2.4.29 for what
that variable sets. The app's start log names the defaults in effect, after one warning per
unusable value; the worker loads the same configuration and logs neither:

```
… :: WARNING :: configuration :: iw2x_ui_defaults :: iris-web-2x: IW2X_NOTE_EDITOR='maybe' cannot be used (expected 'shown' or 'hidden'); the default of 2.4.29 applies
… :: INFO :: configuration :: iw2x_ui_defaults :: iris-web-2x defaults: Overview columns title,customer,classification,state,tags,open_since,open_date,tasks,owner (2.4.29); note editor shown (2.4.29)
```

**The swap and the way back.** The stock nginx lets a browser keep `/static` for a year
without asking again, so the pages name the patched scripts with a version
(`overview.js?v=2.4.29-4`, `case.notes.js?v=2.4.29-3`, `case.summary.js?v=2.4.29-4`): a
browser that used an earlier image
loads them at once, and after a way back it takes the earlier image's scripts from its cache
or from that image. The choices stay in the browser, unused by an earlier image, and apply
again after a later swap.

## The modules

### IrisFacadeRenderer 0.2.0

A processor module that renders the IOC field `ioc_enrichment`, a JSON object keyed by
service (`vt`, `abuseipdb`, `urlscan`), each value one answer of a reputation facade
(vt-proxy, abuseipdb-proxy) under their shared contract, ENVELOPE.md version 1. For each key
it writes one IOC attribute tab with one `html` field, on every IOC update and on the manual
trigger `Render facade reports`. It makes no outbound calls and holds no credentials.

| Value under a key | Badge |
|---|---|
| known, score above 0 | red: `score N/T`, with T the sum of the analysis stats; `score N` without them |
| known, score 0 or below | green: as above |
| not known, no record | grey: `unknown (no record)` |
| not known, with a record | grey: `no findings (score N)` |
| an error body | amber: `lookup failed (CODE)` |
| anything else | grey: `?`, and a warning in the task's log |

One bad value affects only its own tab. A tab IRIS fails to write, or a fault while
rendering, is logged and makes the task fail, while the other tabs and IOCs are written.

**The image does not register it.** Register and enable it in Manage → Modules (add
`iris_facade_renderer_module`, then enable it), or through the API:

```bash
curl -sX POST https://iris.example.net/manage/modules/add \
     -H "Authorization: Bearer $IRIS_API_KEY" -H 'Content-Type: application/json' \
     -d '{"module_name": "iris_facade_renderer_module"}'
# the answer's data.id is the module's id
curl -sX POST https://iris.example.net/manage/modules/enable/<id> \
     -H "Authorization: Bearer $IRIS_API_KEY"
```

These names stay fixed, so 0.2.0 replaces 0.1.1 in place on a database that registered
0.1.1, without registering it again: the import name `iris_facade_renderer_module`, the
module name `IrisFacadeRenderer`, interface version 1.2.0, the parameters
`frr_on_update_hook_enabled` and `frr_manual_hook_enabled`, the manual hook name, the tabs
`VT Report`, `AbuseIPDB Report`, `URLScan Report` and `<key> Report`, and the field
`HTML report`.

Manage → Modules shows the version stored when the module was registered, not the
installed one: a database that registered 0.1.1 keeps showing 0.1.1.

### IrisWebHooks 1.0.9+jw.2

The fork at
[`janwychowaniak/iris-webhooks-module`](https://github.com/janwychowaniak/iris-webhooks-module),
branch `init-user-case-id`, annotated tag `v1.0.9+jw.2` on commit `8b30028e`; its README
describes its three changes to the stock module. The build checks that the tag resolves to
that commit. The stock wheel stays in `/iriswebapp/dependencies/`.

On a fresh database IRIS registers the module itself, disabled, as one of its default
modules, and stores `1.0.9+jw.2`; a database that registered 1.0.9 keeps showing 1.0.9.

## The Overview paged by the server

The Overview's table asks the server for one page of cases at a time, in the page sizes of
2.4.29, 10, 25, 50 and 100, with 25 by default. The server sorts, searches, filters and counts,
so the cost of a page stops depending on how many cases the database holds. The columns, their
rendering, the column control and its defaults stay as above.

- **Which cases.** A user sees the cases that have an owner and at least one access row of the
  user whose level is not `deny_all`, each once; with `Show closed cases` off, only those
  without a close date. The quick view follows the same rule.
- **The order.** The newest case first: Title, descending, whose key is the case number. A
  header sorts by its column's key in either direction, one column at a time; Tags does not
  sort. Names are folded by PostgreSQL's `lower()` and compared by code point, Open since by the
  days open, Tasks by the share of done tasks among open and done ones. Empty and missing
  values come first in ascending order and last in descending; ties go by case number,
  descending, so pages neither overlap nor skip a case.
- **The search and the filters.** The search box splits its text into words as DataTables'
  smart search does; a case matches when each word occurs, letter case folded, in the text of
  at least one of its columns, shown or hidden. Tasks is not searched, as in 2.4.29 with any
  case without tasks. A column's filter matches the text typed, taken literally; on Tags, a tag
  equal to it. Both send their request 400 ms after the last change.
- **The numbers.** The information line keeps both numbers of 2.4.29. The page holds them while
  the switch, the search and the filters stay as they are, and asks for the page alone; a
  change of these, and Refresh, count again.
- **Errors.** An error shows in the table's body as `The cases could not be loaded: <message>`,
  never as a dialog, and the next request runs as usual.

**The routes.** Both are under IRIS's API authentication, as `/overview/filter`, which keeps its
2.4.29 behaviour for its other clients.

- `GET /overview/cases` answers one page: `show_closed` (`true` for all cases), `start`,
  `length` (10, 25, 50 or 100), `order` (a column's identifier, as in the table above, but
  `tags`), `dir` (`asc` or `desc`), `search`, `filter_<identifier>` (every column but `tasks`),
  `counts` (`false` for the page alone) and `draw`, echoed. Its `data` holds `draw`,
  `recordsFiltered`, `recordsTotal` and `data`, the page's rows; its `Server-Timing` header the
  milliseconds of the page and of the counts (`page;dur=…, count;dur=…`).
- `GET /overview/cases/<case_id>` answers the quick view of one case, and 404 for a case the
  user may not see.
- A value the table does not allow answers 400, as does a search or a filter that holds a NUL
  character. The queries of one request share 30 seconds; a request that runs longer is stopped
  and answers 503, `The request ran longer than 30 seconds and was stopped.`

**The indexes.** The image creates eight indexes, none unique, outside IRIS's migrations, each
named `iw2x_…`. The database changes by nothing else.

| Index | Definition |
|---|---|
| `iw2x_ucea_user_case` | `ON user_case_effective_access (user_id, case_id) INCLUDE (access_level)` |
| `iw2x_cases_open` | `ON cases (case_id) INCLUDE (owner_id, client_id, name, state_id, review_status_id, status_id, severity_id, classification_id, open_date) WHERE close_date IS NULL` |
| `iw2x_cases_all` | the same, without `WHERE` |
| `iw2x_cases_open_date` | `ON cases (open_date NULLS FIRST, case_id) INCLUDE (owner_id) WHERE close_date IS NULL` |
| `iw2x_cases_open_date_r` | `ON cases (open_date NULLS FIRST, case_id DESC) INCLUDE (owner_id) WHERE close_date IS NULL` |
| `iw2x_cases_all_date`, `iw2x_cases_all_date_r` | the last two, without `WHERE` |
| `iw2x_case_tasks_case` | `ON case_tasks (task_case_id) INCLUDE (task_status_id)` |

They go with:

```sql
DROP INDEX CONCURRENTLY IF EXISTS iw2x_ucea_user_case;
DROP INDEX CONCURRENTLY IF EXISTS iw2x_cases_open;
DROP INDEX CONCURRENTLY IF EXISTS iw2x_cases_all;
DROP INDEX CONCURRENTLY IF EXISTS iw2x_cases_open_date;
DROP INDEX CONCURRENTLY IF EXISTS iw2x_cases_open_date_r;
DROP INDEX CONCURRENTLY IF EXISTS iw2x_cases_all_date;
DROP INDEX CONCURRENTLY IF EXISTS iw2x_cases_all_date_r;
DROP INDEX CONCURRENTLY IF EXISTS iw2x_case_tasks_case;
```

**The upkeep.** After post-init, the app's gunicorn worker starts one background thread with a
database connection of its own; the Celery worker builds nothing. Under a PostgreSQL advisory
lock, so that one process does it at a time, the thread keeps each valid index, builds a
missing one again, drops and builds again one an interrupted build left invalid, each with
`CREATE INDEX CONCURRENTLY`, which blocks no read or write. It then vacuums the four tables the
Overview's queries answer from, `cases`, `user_case_effective_access`, `case_tags` and
`case_tasks`, so that the queries answer from the indexes alone, and only then logs the ready
line. Until then the Overview answers as it would without them. Then it checks every 60
seconds and vacuums a table again once 1,000 of its rows have been inserted, updated or
deleted since its last run began, whatever the table's size, so that the rows changed while a
run lasts count toward the next one. Each `VACUUM` is throttled as autovacuum is. A table the
app's role does not own is neither indexed nor vacuumed, and the log says so: the start ends
`not ready`, naming the table, and once the table is the role's own, the next start takes it;
no check does. In a stock deployment the role owns all four. The app's log:

```
… :: INFO :: maintenance :: begin :: iris-web-2x: building index iw2x_ucea_user_case
… :: INFO :: maintenance :: begin :: iris-web-2x: index iw2x_ucea_user_case built in 41.2 s
… :: WARNING :: maintenance :: begin :: iris-web-2x: index iw2x_cases_all was left invalid by an interrupted build; building it again
… :: INFO :: maintenance :: vacuum :: iris-web-2x: vacuuming cases
… :: INFO :: maintenance :: vacuum :: iris-web-2x: cases vacuumed in 212.4 s
… :: INFO :: maintenance :: report :: iris-web-2x: ready: 8 of 8 indexes, 3 built at this start; 4 of 4 tables vacuumed; in 310.5 s
… :: INFO :: maintenance :: vacuum :: iris-web-2x: vacuuming case_tags: 1000 rows changed since its last run
… :: ERROR :: maintenance :: vacuum :: iris-web-2x: vacuuming case_tasks failed (…); a later check tries again
… :: WARNING :: maintenance :: report :: iris-web-2x: not ready: 7 of 8 indexes; 4 of 4 tables vacuumed; the next start tries again
```

A failed build waits for the next start; a failed vacuum, for a later check. The first start
on a large database reads every table to build and vacuum: on the reference database of the
scale test (below), a million cases, it takes minutes.

**The database's ctype.** Letter case is folded by PostgreSQL's `lower()` under the database's
`LC_CTYPE`: the stock database's `en_US.utf8` folds every letter, a database created with `C`
folds ASCII letters alone. Names compare by code point (`COLLATE "C"`) whatever the database's
collation, as 2.4.29's table compared them in the browser.

**The swap and the way back.** The image swaps in under a database of an earlier release or of
the stock 2.4.29 without a migration, and builds its indexes at its first start; an earlier
image ignores them and keeps them current with its writes.

**The scale test.** `scripts/check-scale.py` builds a database of 100,000 cases and a reference
database of 1,000,000, each in the stock database under 1 GiB of memory, and checks that a page
of the Overview and a request within a case take no longer on the reference database than 1.2
times their time on 100,000 cases, or 30 ms more, and that the app's memory rises no more than
that; its docstring has the requirements, R1 to R7.

Its last run, on GitHub's `ubuntu-24.04` runner on the image of `2.4.29-4`, built the databases
in 58 s (0.78 GB) and 412 s (7.65 GB). On the reference database:

| | |
|---|---|
| R1: a page of the Overview | 8.9 to 18.3 ms (8.8 to 17.7 ms on 100,000 cases), each at least 28.6 ms under its allowance |
| R1: a case's summary | 4.5 and 4.7 ms |
| R2: the last page | 125 ms, 302 ms with all cases |
| R3: the counts of a draw | 80 to 366 ms, 207 to 1,009 ms with all cases |
| R4: a sort, the search, a filter | at most 378 ms (the tag `all`) |
| R5: the same with all cases | at most 1,535 ms (Open date's filter that finds nothing) |
| R6: the app's memory and queries | rose 1 MB; no query held more case ids, or returned more rows, than a page |
| A cheap request of another user | 13 ms during the slowest request, 12 ms alone |
| The first start, without the indexes | ready after 336 s: the eight indexes built in 5.4 s at most, `cases` vacuumed in 277 s |
| 999 rows changed in each table | no vacuum within 257 s, R2 and R3 up to 54 ms slower; one row more, each table vacuumed within 46 s |
| A tenth more cases | the four tables vacuumed within 44 s |

On `2.4.29-3` R1 and R6 fail: its Overview takes longer than 30 seconds on 100,000 cases, and
its memory rises 456 MB within 120 seconds on the reference database.

## A new tag added twice at once

In 2.4.29, two requests that create the same new tag at the same time race on the unique title,
and the loser fails; a case's update answers 400. `Tags.save()` now inserts an absent tag with
`INSERT … ON CONFLICT (tag_title) DO NOTHING` and returns the tag the database holds, so both
requests succeed and link the one tag; `add_db_tag`, which the schemas of alerts, IOCs, assets,
events and tasks call, returns it too. Every path that creates tags goes through the two. Two
requests that change the tags of one case at once still race on that case's links, as in 2.4.29.

## The summary editor

In 2.4.29, the summary editor compares the CRC-32 of its text, computed in the browser over the
low byte of each UTF-16 code unit, with the server's, computed over the UTF-8 bytes; for a text
outside ASCII the two never agree, so every sync posts the text back and logs an update, and a
change on the server becomes a conflict. On a conflict it sets the editor to a field the answer
does not carry, which leaves it empty. The editor now keeps the text it last loaded or saved,
as Ace gives it back, and a local change is a difference from it; the server's CRC-32 is
compared with the server's alone. A sync with no local change posts nothing, and takes a change
on the server without a conflict; a real conflict shows the message of 2.4.29, copies the local
text to the clipboard, then shows the server's description. After either, the badge reads
`Changes saved`.

## Using it with the upstream compose

The upstream compose of 2.4.29 runs the app and the worker from the same two variables.
In its `.env`, set the first and add the second, which `.env.model` does not have:

```
APP_IMAGE_NAME=ghcr.io/janwychowaniak/iris-web-2x
APP_IMAGE_TAG=2.4.29-4
```

and recreate the containers with `docker compose up -d`. nginx and the database stay
stock. The variables of the defaults (above) go into the same `.env`.

**The way back** to the stock image is removing both lines and `docker compose up -d`
again. Disable the renderer in Manage → Modules first: the stock image does not have it,
while its registration and hooks stay in the database. The webhooks module goes back to
the stock 1.0.9. The users' column and editor choices stay in their browsers, unused by the
stock image.

## Reading the version

- **The labels:** `org.opencontainers.image.version` is the image's version, `.revision`
  the commit it was built from, `.base.digest` the stock image's digest:

  ```bash
  docker image inspect --format '{{json .Config.Labels}}' ghcr.io/janwychowaniak/iris-web-2x:2.4.29-4
  ```

- **The start log:** in both the app's and the worker's log, the entrypoint names the image,
  its version and the IRIS version of its base before gunicorn or Celery starts. In the
  worker's, the lines of `wait-for-iriswebapp.sh`, which the upstream compose runs first,
  come before it.

  ```
  iris-web-2x 2.4.29-4 (DFIR-IRIS v2.4.29)
  ```

- **The file:** `/usr/share/doc/iris-web-2x/VERSION`.

## Using a release file on a host without registry access

Every release on GitHub carries the published image as a file,
`iris-web-2x-<version>.tar.gz` (the image saved by its full tag, about 550 MB), with
`iris-web-2x-<version>.tar.gz.sha256` beside it. On the target host:

```bash
sha256sum -c iris-web-2x-2.4.29-4.tar.gz.sha256
docker load -i iris-web-2x-2.4.29-4.tar.gz
docker image inspect --format '{{.Id}}' ghcr.io/janwychowaniak/iris-web-2x:2.4.29-4
```

The last line must print the image Id (configuration digest) that
[`CHANGELOG.md`](CHANGELOG.md) records for the version. The Id survives the transfer where
the registry digest does not: on Docker's default `overlay2` image store it is the digest
of the image's configuration, which the archive carries byte for byte. Before it attaches
the file, the release workflow checks that the archive carries the configuration digest it
published, and loads the archive back into a store without the image.

The same Id can be checked without Docker: the archive's `manifest.json` names the
configuration blob, and that blob's SHA-256 is the Id.

```bash
config=$(tar -xzOf iris-web-2x-2.4.29-4.tar.gz manifest.json | grep -o '"Config":"[^"]*"' | cut -d'"' -f4)
tar -xzOf iris-web-2x-2.4.29-4.tar.gz "$config" | sha256sum   # the Id, without "sha256:"
```

The archive loads under `ghcr.io/janwychowaniak/iris-web-2x:2.4.29-4`, the name the two
compose variables above give, so `docker compose up -d` uses it without a pull.

## Building and checking

The Dockerfile builds with the classic builder. Each script below runs in CI
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) on every push:

- `scripts/build.sh [<tag>]`: the build, with the labels' build arguments; the build itself
  checks the patches, the fork's tag and the version;
- `scripts/test-renderer.sh`: the renderer's tests, in the stock base image;
- `scripts/check-upstream-lines.py`: the worker patches against upstream's commits;
- `scripts/check-image.py <image>`: packages, filesystem, labels and configuration against
  the stock image, and that no template names a patched script without its version;
- `scripts/check-iris.sh <image>`: IRIS against the stock 2.4.29 database: the modules'
  health, the start line, and the worker's log of the exception that a signal handler
  raises in a pool child; CI also runs that last check on `2.4.29-1` as a control
  (`--control`), where the exception must stay out of the log;
- `scripts/check-ui.py <image> --old <image>`: the Overview's columns and the notes editor in
  a browser, against the stock 2.4.29 database and nginx, with the swap from `--old` and the
  way back; CI runs it with `--old` set to `2.4.29-2`, and runs `--control` on `2.4.29-2`,
  where every check of the new behaviour must fail and every other pass. Its tool, Playwright
  for Python, is pinned with hashes in `scripts/check-ui-requirements.txt` and installed with
  the hashes checked into a virtual environment (the script's docstring has the commands); it
  drives Google Chrome, or the Chromium-family browser `--browser` names. A wait or an action
  that runs out, or fails in the browser, names what did not come and why, the end of the app's
  and nginx's logs and the database's sessions following; T17 forces such a wait at each run and
  checks its line.
- `scripts/check-app.py <image> --old <image>`: the Overview paged by the server, a new tag
  added twice at once and the summary editor's conflicts, in a browser and through IRIS's API,
  with the swap from `--old` and the way back; CI runs it with `--old` set to `2.4.29-3`, and
  `--control` on `2.4.29-3`. It uses the browser test's virtual environment.
- `scripts/check-start.py <image> --old <image>`: the image's indexes and its vacuum, the app
  and the worker started together, the swap under a database of the stock 2.4.29 and of
  `--old`, and the way back; CI runs it likewise, on the standard library alone.

The scale test, `scripts/check-scale.py <image> --control <image>`, builds its two databases
(about 9 GB) and runs by hand only, in
[`.github/workflows/scale.yml`](.github/workflows/scale.yml), never on a push.

The browser test also runs again and again by hand, never on a push, on a published image in
[`.github/workflows/ui-repeat.yml`](.github/workflows/ui-repeat.yml): it stops at the first run
that fails, or after the runs asked for.

Secret scanning runs as git hooks (`git config core.hooksPath .githooks`, once per clone)
and in CI.

## Releasing

A release is one annotated tag, `v<version>`, and
[`.github/workflows/release.yml`](.github/workflows/release.yml) does the rest. A later fix
of the 2.x line is a release of its own, `2.4.29-N`.

1. `VERSION` holds the new version, the only place it is declared; the build checks its
   base part against IRIS's own version.
2. `CHANGELOG.md` gets the version's entry: placeholders for the date, the digest, the
   image Id and the Python, the base digest, and the notes, which are the tag message to be.
   A version that changes a script under `app/static` again gives it a new `v` in every
   template that names it.
3. `main` is pushed and CI is green on the commit the tag will name. The release runs the
   same checks on the runner before it publishes, and a tag is never pushed again, so a
   failure after the tag would cost the version.
4. The annotated tag names that commit, with the message the `CHANGELOG.md` entry carries.
   The workflow refuses a lightweight tag, or one that differs from `VERSION`, before it
   builds anything.
5. The workflow publishes `ghcr.io/janwychowaniak/iris-web-2x:<version>` (no `latest`),
   then attaches the archive and its checksum to the GitHub Release. Its archive job first
   reads the image without a credential: should the package not be public, it stops there;
   make the package public and re-run the failed job.
6. The date, the digest, the Id and the Python from the run's step summary go into the
   `CHANGELOG.md` entry, in a commit of their own.

## License

LGPL-3.0-or-later, as IRIS. [`LICENSE`](LICENSE) carries the LGPL-3.0 text,
[`COPYING`](COPYING) the GPL-3.0 text it builds on, and [`NOTICE`](NOTICE) the files of
IRIS this image modifies and where each change comes from. The image carries all three in
`/usr/share/doc/iris-web-2x/`.
