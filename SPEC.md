# iris-web-2x — specification of `v2.4.29-4`

This is the implementation specification of `v2.4.29-4`, agreed in rounds between the
owner, the consumer and the maintainer; the rounds themselves are kept outside the
repository. It is temporary: after the release, what lasts moves into `README.md` and
`CHANGELOG.md`, and this file is removed. The specifications of the earlier releases stay
readable as `git show 5a8af53:SPEC.md` (`v2.4.29-1`), `git show 260485d:SPEC.md`
(`v2.4.29-2`) and `git show 1cc1693:SPEC.md` (`v2.4.29-3`).

## 1. The release

`2.4.29-4` is `2.4.29-3` (same stock base, same changes) plus:

- **A.** the Overview's table asks the server for one page of cases at a time, and the
  server sorts, searches, filters and counts them, on indexes the image creates at start and
  on tables it keeps vacuumed (§4);
- **B.** requests that create the same new tag at the same time all succeed, on every path
  that creates tags (§5);
- **C.** the summary editor tells its own unchanged text from a change for any text, and
  after a conflict it shows the description from the server (§6).

The image swaps in under a database of `2.4.29-3` or of the stock 2.4.29, and back, without a
migration; a browser that has used `2.4.29-3` gets the new pages without clearing anything
(§7). No comment under `scripts/` names a `SPEC.md` (§10). Nothing else changes; the labels
keep their keys and values but for the version, the revision and the creation time.

## 2. Decisions

IDs: `O` the owner's decisions in the order; `Z` the maintainer's assumptions, held unless
vetoed; `W` decisions for the owner; `P` gaps in the order, for the consumer; `C` the
consumer's points in a query. Round 01 is the order with `reply-01`, round 02 `query-02` with
`reply-02`, round 03 `query-03` with `reply-03`, round 04 `query-04` with `reply-04`, round 05
`query-05` with `reply-05`, round 06 `query-06` with `reply-06`, round 07 `query-07` and the
owner's go, round 08 `reply-08`, which ends step 1, round 09 `query-09`, which accepts step 1,
with `reply-09`, round 10 `reply-10`, which ends step 2, round 11 `query-11`, which accepts it,
with `reply-11`, and rounds 12 to 14, `query-12` to `query-14` with `reply-12` to `reply-14`,
which settle the vacuum's mark before step 3, round 15, `query-15`, which reads rounds 11 to 14
and vetoes nothing, with `reply-15`, which raises W3 and W4 from a dry read of the change, and
round 16, `query-16` with `reply-16`, which settle W3, W4 and C17 and raise Z23, round 17,
`query-17`, which reads rounds 15 and 16 and vetoes nothing, with `reply-17`, which raises W5
from the first runs of step 3, round 18, `query-18` with `reply-18`, which settle W5, C18, C20
and C21 and put C19 to the consumer, round 19, `query-19` with `reply-19`, which settle C19, C22
and C23, round 20, `query-20`, which reads rounds 17 to 19 and vetoes nothing, with `reply-20`,
which puts two corrections of tests to the consumer, round 21, `query-21` with `reply-21`, which
settle them as C24 and C25, round 22, `query-22`, which reads rounds 20 and 21 and vetoes
nothing, with `reply-22`, which ends step 3, and round 23, `query-23`, which verifies step 3 on a
fresh clone of `e40915c` and accepts the local build so far: K2 to K7 and K13 hold, while K11 and
K12 wait for the owner's word on the consumer's side, and round 24, `query-24`, in which K11 and
K12 hold and the consumer accepts the local build, K2 to K7 and K11 to K14, with `reply-24`,
which begins step 4 and puts a correction of A14 to the consumer, round 25, `query-25`, which
takes it as C26, with `reply-25`, which ends step 4 and puts the tag message to the consumer,
round 26, `query-26`, which finds it right, with `reply-26` after the release, and round 27,
`query-27`, which accepts the published image and the archive, K1 to K3, K5 and K8 to K10,
the README's scale result waiting for the rest of step 5, and reports T15 of `check-ui.py`
failing once in CI on `7a0b541`, with `reply-27`, which finds that failure not reproduced in ten
local runs and puts a change of `check-ui.py` to the consumer at the owner's request for its view,
and round 28, `query-28`, which gives that view (C27 to C29), after which the owner settles W6 and
W7 as the maintainer and the consumer recommend, and Z24 and Z25 stand, with `reply-28`, which
hands over `eeab6fe`, and round 29, `query-29`, which checks it and finds three gaps and four
smaller points, closed before the push on the owner's word (C30 to C36), with `reply-29`, which
hands over `86b8fe9`, and round 30, `query-30`, which checks it and finds nothing that holds the
push, after which `main` is pushed and `ui-repeat.yml` started, and round 31, `query-31`, which
reports CI red on `86b8fe9` at `check-app.py`'s first profile, settled on the owner's word (C37,
C38), with `reply-31`, which reports CI green on `1e30551` and `ui-repeat.yml`'s 30 runs on
`86b8fe9` passed, and round 32, `query-32`, which checks `1e30551`, `check-app.py` included, and
finds nothing open on `check-ui.py`, after which the owner closes T15 as unresolved and gives the
word for the rest of step 5 (W9).

| ID | Decision | Status | Round |
|---|---|---|---|
| O1–O9 | As in the order's §3: A, B and C and nothing else, with the comments that name the removed `SPEC.md` tidied; the order's §4–§8 are the requirements, the mechanism the maintainer's; the database changes only by indexes, none unique, created by the image idempotently outside Alembic, named `iw2x_…`, listed in the README with the SQL that removes them; `GET /overview/filter` keeps its behaviour and the Overview stops using it; the indexes the Overview's queries need, the one on `user_case_effective_access` also serving the check of one case, and no index or `IN` list of other routes; added files recorded as patched ones are; version `2.4.29-4`, tag `v2.4.29-4`, the README's release procedure; nothing public without the owner's word, implementation only after the owner's go on this file; the scale test a script and a CI job started by hand | agreed | 01 |
| Z1 | One request per draw returns a page and, unless the page asks for it alone (W1), its counts; a `Server-Timing` header gives the time of each part (§4.1) | agreed | 02 |
| Z2 | The routes, their parameters, answers and errors of §4.1 | agreed | 02 |
| Z3 | Letters fold by PostgreSQL's `lower()` under the database's ctype; text keys compare by code point of the folded text, as 2.4.29's DataTables compares them (§4.3) | agreed | 02 |
| Z4 | The searched texts as §4.4 details them | agreed | 02 |
| Z5 | Empty and missing values first in ascending order for every key, Tasks included; the default order shown on Title; one column at a time (§4.3) | agreed | 02 |
| Z6 | The search box and the filter fields send their request 400 ms after the last change (§4.7) | agreed | 02 |
| Z7 | The queries of §4.5, those of one request stopped together at 30 seconds (C3); the error shown in the table (§4.5, §4.7) | agreed | 02 |
| Z8 | The eight indexes of §4.6; the scale test confirms each, and a change comes back in a round | agreed | 02 |
| Z9 | The build at start of §4.6: in the app's gunicorn worker alone, in the background, under an advisory lock, concurrently; the log lines of §4.6 | agreed | 02 |
| Z10 | The quick view fetches its case when it opens; a row carries only what the table renders (§4.1, §4.7) | agreed | 02 |
| Z11 | B through `Tags.save()` and `add_db_tag`; two requests that change the tags of one case at once stay out of B (§5) | agreed | 02 |
| Z12 | C by the text the editor last loaded or saved; a save announced over the collaboration socket reloads without a check, as in 2.4.29 (§6) | agreed | 02 |
| Z13 | The versioned script URLs of §7 | agreed | 02 |
| Z14 | Seven patches and three added files, as §8 lists them | agreed | 02 |
| Z15 | The tests of §9: `check-ui.py` kept with T7 replaced; `check-app.py`, `check-start.py` and `check-scale.py`, the first two with a control on `2.4.29-3` | agreed | 02 |
| Z16 | Documentation as §10; steps as §11; the tag message of §12 | agreed | 02 |
| P1 | The memory of the order's §5.6 is the rise itself: the peak after the requests less the level at the first answer when the requests set the peak, else the highest sampled level less it, said so; K13 takes the same (§9.5) | agreed | 02 |
| C1 | For a request of the Overview, the page's time is the median of the client's times less `count;dur`; the counts' time the median of `count;dur`; the client's time alone for the order's §5.4 and §5.5 (§9.5) | agreed | 02 |
| W1 | Yes: the page keeps its two numbers while the switch, the search and the filters stay as they are, and asks for the page alone (`counts=false`); Refresh, the switch, a search or a filter count again (§4.1, §4.7) | agreed (owner) | 04 |
| C3 | A draw runs at most three queries, which share one budget of 30 seconds, and none starts with less than a millisecond of it left; an answer that is not IRIS's envelope shows its status, and every message shows as text (§4.5, §4.7, A14) | agreed | 03 |
| C4 | The app is the process gunicorn runs (`'gunicorn' in sys.modules`), whatever `IRIS_WORKER` holds (§4.6) | agreed | 03 |
| C5 | Z11 read as the order's §6.1 means it: requests on different objects; `save_case_tags`, which clears a case's links and appends them again, is another race, out of this release | agreed | 02 |
| C6 | The checks of literal special characters, of Tasks left out of the search, and of empty values in a sort (A4, A5, A12, A13) | agreed | 02 |
| C7 | K13 runs the database as §9.5 does: the stock image with its settings, 1 GiB, no swap | agreed | 02 |
| O10 | After its rows are inserted, the reference database is analyzed and never vacuumed, and neither scale test vacuums it; the database of 100,000 cases likewise. This adds to the order's §5 | agreed (owner) | 04 |
| O11 | The image keeps the visibility map of the tables its queries answer from: on a database no one has vacuumed, the order's §5 holds from the ready line on, and while the image runs it vacuums those tables again on its own, so that §5 goes on holding as they grow. This adds to the order's §8.1; a `VACUUM` is not a change of the database in the sense of O3 | agreed (owner) | 04 |
| Z17 | O11 by the thread of the index build: `cases`, `user_case_effective_access`, `case_tags` and `case_tasks` vacuumed at each start before the ready line, and again once 1,000 rows plus a twentieth of a table's rows have changed since its last run, checked every 60 seconds; throttled as autovacuum is; each run logged; the added file `indexes.py` becomes `maintenance.py` (§4.6, §8) | agreed; its mark superseded by O13 and W2 | 05 |
| C8 | The page sends `counts=false` only while it holds numbers that an answer counted for the current switch, search and filters; a counting draw that fails or is overtaken leaves the next draw to count (§4.7, A15) | agreed | 05 |
| C9 | After the ready line, a check or a `VACUUM` that fails is logged, the thread goes on, and the table is tried again at a later check; a counter lower than the one remembered, after a statistics reset, has its table vacuumed at that check (§4.6, I12, I13) | agreed | 06 |
| C10 | After a start that ends `not ready` because a vacuum failed, the checks go on, the next one takes that table again, and the ready line comes once all four tables are vacuumed and all eight indexes valid; an index that failed waits for the next start (§4.6) | agreed | 06 |
| O12 | The owner's go on this file for the implementation | given (owner) | 07 |
| Z18 | The tests as step 1 left them (§9.3, §9.4): A2 and A12 hold on 2.4.29-3 too and are `[same]`; A2, A3 and A13 judge the rows the table lists, A3 also pages of ten; the summary changes on the server are made in the database; a worker takes a task through IrisCheck, each start with the broker up and its queue empty; I2 leaves the way backs to I3 and I6; I8 ends the build's connection with the app; I10 and I11 read the visibility map after an `ANALYZE`, every table with pages | agreed | 09 |
| C11 | A4 also finds a case by a word that only a hidden column holds, such as a customer's name with Customer hidden; not by a case number, which a title IRIS saves holds too (§3, §9.3); in step 3 | agreed | 09 |
| C12 | A8 keeps the quick view's text of a case on `--old` and compares it on the image, the relative time apart, as A7 compares the cells (§9.3); in step 3 | agreed | 09 |
| Z19 | The four date indexes on `open_date NULLS FIRST`, so that Open date's orders of §4.3, empty values first ascending and last descending, are an index's scan either way (§4.6) | agreed | 11 |
| Z20 | The queries as step 2 timed them: a count reads the cases the user may see first, then tests the search and the filters on them; a case's tags are probed only once a tag matches; Title reads `#` and the number only where that can decide; a draw's transaction sets `jit` off (§4.5) | agreed | 11 |
| Z21 | `check-scale.py` as step 2 built it, its checks R1 to R7 the order's §5.1 to §5.7; users 2 to 6 service accounts made through IRIS's API; random descriptions and custom attributes; each answer of R1 checked for its page and its count; `--control` cut and bounded as §9.5 says (§9.5) | agreed | 11 |
| C13 | On `--control` R1 fails by time alone: a request that answered 200 on 100,000 cases and then took longer than R1 allows on the reference database; an answer other than 200, or a connection lost otherwise than by the cut, stops the run as broken, on either image (§9.5) | agreed | 11 |
| C14 | R6's pass on the image fails unless it has read the plans of the requests it sent, and its line says how many (§9.5) | agreed | 11 |
| C15 | On the reference database a run of `--control` is cut at 30 seconds, as a discarded one is, and a request that ends within them shows its median against R1's allowance (§9.5) | agreed | 11 |
| C16 | The image's `memory.peak` is read again just before R1's requests, so that a peak of the start's build and vacuum is not taken for their rise (§9.5) | agreed | 11 |
| O13 | The vacuum's mark changes before step 3: the image vacuums a table soon after it changes, not once a twentieth of its rows have changed. Passed on by the consumer in `query-12` | agreed (owner) | 12 |
| W2 | The mark: 1,000 rows inserted, updated or deleted in a table since its last run, the same for each of the four tables, with no time (§4.6) | agreed (owner); read with W4 | 14 |
| Z22 | `check-scale.py` records the state just under the mark: 999 rows changed in each table, in `cases` closed cases on pages that hold an open one, then a checkpoint; R2 and R3 by the method, and three cold samples of three draws, each after a run by the method, beside the same on the vacuumed database; then one row more and the run it brings (§9.5) | agreed | 15 |
| W3 | The upkeep's start reads the engine inside an application context, which Flask-SQLAlchemy 3.0 requires and `app/views.py` lacks at import; nothing guards the call, so an upkeep that cannot start stops the app's start, as post-init does (§4.6) | agreed (owner) | 16 |
| W4 | A table's counter is read just before each of its runs and remembered once the run has ended: the mark counts the rows changed since the last run began, so those changed while a run lasts count toward the next; likewise after a statistics reset (§4.6) | agreed (owner) | 16 |
| C17 | A check that tells W4 from a counter read after the run: rows past the mark added while a run of the table waits on a lock bring one more run of it (§9.4, I15) | agreed | 16 |
| Z23 | The log line of a run the mark brings keeps its words, `vacuuming <table>: <n> rows changed since its last run`, its count now the rows changed since the last run began (§4.6, W4) | agreed | 17 |
| W5 | The upkeep logs through its own logger, `app.iw2x.maintenance`, under the logger `app` that post-init leaves at INFO, where it sets the root logger to WARNING; the lines keep their levels and format (§4.6) | agreed (owner) | 18 |
| C18 | A `search` or filter text that holds a NUL character answers 400, since PostgreSQL's text cannot hold one and psycopg2 refuses it before sending; A16 checks the 400s of §4.1 (§4.1, §9.3) | agreed | 18 |
| C19 | A table that is not the app role's own counts as neither indexed nor vacuumed, so the ready line does not come, and the start's `not ready` names the table rather than promising a retry (§4.6) | agreed | 19 |
| C20 | An error the thread does not expect during a start's work has the next check do that work again, as a lost connection does (§4.6) | agreed | 18 |
| C21 | Open since shows an empty cell for a case without an open date, as Open date does (§4.4, §4.7) | agreed | 18 |
| C22 | The README says what ends that state: once the table is the app role's own, the next start takes it, and no check does (§4.6, §10) | agreed | 19 |
| C23 | A check of C19: with a table owned by another role, a start ends `not ready` naming it and no ready line comes at a later check; once the table is the role's own again, the next start is ready (§9.4, I16) | agreed | 19 |
| C24 | Where `check-app.py` stops the app (A14, A15), the stack first repeats a request through nginx until it answers 502 within a few seconds, a 504 taken on the way, and prints what each answered: the first request after the stop waits until the kernel gives up on the app's address, at times past nginx's 60 s connect timeout (§9.3) | agreed | 21 |
| C25 | `check-ui.py`'s T12 to T15 read the start log's lines of the module `configuration` alone, where the defaults are logged, since the upkeep's lines begin with the same prefix (§9.2) | agreed | 21 |
| C26 | A14 draws the table again between its parts, Refresh with its data and rows expected, so that its second part reads the error its own request draws; on GitHub it read the first part's error (§9.3) | agreed | 25 |
| W6 | Every timeout a check of `check-ui.py` can meet names what did not come and why: each wait by its name, with what became of the request it depends on and the page's state; any other action by what it waited for, with each open page's requests amiss (§9.2) | agreed (owner) | 28 |
| W7 | No more local runs for T15's failure; `check-ui.py` runs again and again on GitHub with the new lines, by hand, on the published image, until a run fails or the runs asked for pass (§9.2) | agreed (owner) | 28 |
| Z24 | A check's verdict stays one line, and the waits keep their 20 s; the server's side follows it on lines of their own (C28) | agreed | 28 |
| Z25 | Before the hand-over, variants outside the repository make each of T15's two waits run out for each outcome of C27, and each line names its outcome and no other | agreed | 28 |
| C27 | A wait's line tells five outcomes apart: no answer; an error status or a failure; an answer the page does not show, with its scripts' errors; a request never sent, with the page's requests amiss, its scripts' included; a page that gives no answer about its state | agreed | 28 |
| C28 | The server's side follows a timeout's verdict: the end of the app's log and of nginx's, and the database's sessions, since only they tell the image from the rest | agreed | 28 |
| C29 | A wait forced to run out at every run checks its line, T17 | agreed | 28 |
| C30 | A wait whose condition raises fails at once, as before, with a line as a timeout's, its condition's error named; any other error that Playwright ends a check with gives the line of an action (§9.2) | agreed (owner) | 29 |
| C31 | A wait that follows an action of its own reads the request of its name sent since that action began: the Overview's rows, a note's label, T7's count, T8's label after the reload, T9's created note; the table's draw reads its last request, which alone can be in flight or failed | agreed (owner) | 29 |
| C32 | A run that an error stops, between checks or in one's setting up, prints the same line, then the server's side | agreed (owner) | 29 |
| C33 | A response that a failure follows keeps its status: `answered 502 after 0.1 s, then failed: …` | agreed (owner) | 29 |
| C34 | An answer names its status alone, without "the page does not show it": the page's state tells | agreed (owner) | 29 |
| C35 | Socket.IO's requests that failed or were answered with an error are counted in one item, never listed | agreed (owner) | 29 |
| C36 | `ui-repeat.yml` reads `runs` as a decimal number and refuses one below 1 | agreed (owner) | 29 |
| C37 | The base `Profile` adds itself to a run's list of open profiles only where the run keeps one: `check-app.py`, which builds its profiles on it with a `Run` of its own, keeps none, and CI on `86b8fe9` stopped at its first profile | agreed (owner) | 31 |
| C38 | `check-app.py` stays as it is: its waits through the base `Profile`'s methods name what did not come, while its own three waits and its `check()` do not change, and no server's side follows its lines | agreed (owner) | 31 |
| W9 | T15's one failure in CI stays unresolved: not reproduced in ten local runs and thirty on GitHub, and `check-ui.py` names its outcome if it comes again. The rest of step 5 follows: the scale test's last result in the README (§9.5), and this file removed | agreed (owner) | 32 |

## 3. What IRIS 2.4.29 does

In the sources of IRIS 2.4.29 (`dfir-iris/iris-web` tag `v2.4.29`, commit `340ce040`, under
`source/`), whose files equal the base image's. The order's reading (§2) holds; these findings
shape the design.

- **The Overview's data.** `get_overview_db` dumps each case with `CaseDetailsSchema`, which
  includes every relationship of `Cases`, `note_directories` among them (a backref of
  `NoteDirectory`). DataTables is 1.10.16 (`datatables.min.js`, which the default layout loads).
- **The schema's indexes**, read from a database the stock 2.4.29 has just set up: `cases`,
  `case_tasks`, `note_directory` and `user_case_effective_access` have their primary keys alone,
  the last since the model's `UniqueConstraint('case_id', 'user_id')` is a bare expression in the
  class body, which SQLAlchemy never applies; `case_tags` has its primary key `(case_id, tag_id)`,
  named `case_tags_case_id_tag_id_key`, and an index on `tag_id`; `tags` has two unique
  constraints on `tag_title`, `tags_tag_title_key` and `tags_tag_title_key1`, the second from the
  migration `50f28953a485`. The database is PostgreSQL 12.22 on Alpine, whose `en_US.utf8`
  folds every letter in `lower()` and orders text by code point, as `C` does.
- **What DataTables searches and sorts** is what the renderers of `overview.js` return: the
  outcome as the enum's name (`true_positive_with_impact`); the title, or `#` and the case number
  when `isWhiteSpace` (`/^\s+$/`) holds, so not for an empty name; the severity, the customer, the
  classification and the owner by name; the state composed with the review status (`Open `,
  `Open  - Reviewed`, `Closed - Not reviewed`); the customer, the state and the owner through
  `sanitizeHTML` (`filterXSS`); the tags as an array, which DataTables joins with commas; the days
  open, from the app's `date.today()`; the tasks' share. It sorts text lowercased and compared
  by UTF-16 code unit, an empty value first.
- **2.4.29 searches Tasks only where every case the table holds has tasks.** DataTables types a
  column by its cells' `type` data, which the Tasks renderer leaves as the raw `tasks_status`. One
  `null`, a case without tasks, is enough for the type `html`, whose search formatter passes on
  only what DataTables counts as empty: the share then reaches the row's searched text only as
  `0`, or as `NaN` for a case whose tasks all have other statuses. Where every case has tasks, no
  type matches, the column falls back to `string`, and the share is searched as text (`0.25`).
  The image searches no share, as the order's §4.6 asks; the test has cases without tasks, so A12
  holds on both images.
- **DataTables 1.10.16 with server-side processing.** A request carries `draw`, `start`,
  `length`, the order and each column's search; an answer older than the last `draw` is
  dropped. The smart search splits at spaces, keeps a phrase in double quotes as one word, and
  removes the first `"` of each word. The search box's `searchDelay` is then 400 ms, applied as
  a throttle that sends the first keystroke at once. Shift-click sorts by several columns
  (`orderMulti`), and an error in an answer calls `alert()` (`errMode`).
- **The start.** `app/views.py` registers the blueprints, then runs post-init, in the app and in
  the worker alike. gunicorn 20.1.0 imports the app in its one eventlet worker, whose
  `eventlet.monkey_patch()` also makes psycopg2 cooperative, and stops a worker that boots for
  more than 180 seconds. The stock nginx passes an error answer of the app through (no
  `proxy_intercept_errors`) and gives up on the app after 90 seconds (`proxy_read_timeout`).
- **Tags.** `add_db_tag` looks the title up, calls `Tags.save()`, which looks it up again and
  inserts, and returns its own object rather than the one `save()` returns.
- **Titles.** `Cases.save()` (`app/models/cases.py`) renames a case `#<number> - <name>` after its
  first commit, so the title of a case made through IRIS holds its number (C11).
- **The summary editor.** Ace's `auto` newline mode joins the lines with the first line ending it
  finds, so a text with mixed line endings does not come back byte for byte either; the
  collaboration socket's `save` calls `sync_editor(true)`, which reloads without a check. The
  Save button, Ctrl-S and a pause of 10 seconds after a key call `sync_editor` with the check.

## 4. Part A — the Overview paged by the server

### 4.1 The routes (Z1, Z2, Z10)

Two routes of the image, under IRIS's API authentication, as `/overview/filter`.

`GET /overview/cases` answers one page and its counts:

| Parameter | Value | Default |
|---|---|---|
| `show_closed` | `true` for all cases, anything else for the open ones | open ones |
| `start` | the offset of the page's first row | `0` |
| `length` | `10`, `25`, `50` or `100` | `25` |
| `order` | the identifier of a column (§4.3) but `tags` | `case_id` |
| `dir` | `asc` or `desc` | `desc` |
| `search` | the search box's text (§4.4) | none |
| `filter_<identifier>` | a column filter's text (§4.4), for every column but `tasks` | none |
| `counts` | `false` for the page alone (W1) | the counts too |
| `draw` | a number, echoed | `0` |

The answer is IRIS's envelope, whose `data` is what DataTables reads: `draw`,
`recordsFiltered` (the cases that match), `recordsTotal` (the cases the user may see under the
switch, counted apart only while a search or a filter is set) and `data`, the page's rows. A
row has the fields the table renders, in the shape 2.4.29 gives them: `case_id`, `name`,
`status_name`, `severity`, `client`, `classification`, `state`, `review_status`, `tags` (by tag
id), `case_open_since_days`, `open_date`, `tasks_status` and `owner`. `tasks_status` is `null`
for a case without tasks, and counts its open and done tasks otherwise, both 0 when every task
has another status. The header `Server-Timing: page;dur=…, count;dur=…` gives the milliseconds
of the page and of the counts. With `counts=false` the answer carries neither number, and
`Server-Timing` the page alone.

`GET /overview/cases/<case_id>` answers the quick view's data for one case (§4.7): the title,
the UUID, the owner, the opening user, the open and close dates, the tags, the state's
description, the time of the last update, the severity, the outcome, the customer, the
classification's expanded name, the SOC ID, the number of related alerts, the tasks, the review
status, the reviewer and the description.

Errors come in IRIS's envelope: 400 for a value the table above does not allow, a filter of an
unknown column or of `tasks` included, and for a `search` or filter text that holds a NUL
character, which PostgreSQL's text cannot hold (C18); 404 for a case the user may not see, as for
one that does not exist; 503 for a request stopped at 30 seconds (§4.5). Other parameters, such
as `cid`, are ignored.

### 4.2 Which cases

A user sees the cases that have an owner and at least one access row of the user whose level
is not `deny_all`, each once, however many rows it has; with the switch off, only those
without a close date. The quick view's route follows the same rule, whatever the switch.

### 4.3 Sorting (Z3, Z5)

| Identifier | Column | Sort key |
|---|---|---|
| `outcome` | Outcome | the outcome's name |
| `case_id` | Case ID | the case number |
| `severity` | Severity | the severity's name |
| `title` | Title | the case number |
| `customer` | Customer | the customer's name |
| `classification` | Classification | the classification's name |
| `state` | State | the state's text (§4.4) |
| `tags` | Tags | not sortable |
| `open_since` | Open since | the days open, the reverse of the open date |
| `open_date` | Open date | the open date |
| `tasks` | Tasks | the share of done tasks (status 4) among open (1 to 3) and done ones |
| `owner` | Owner | the owner's name |

- Text keys fold with PostgreSQL's `lower()` and compare by code point (`COLLATE "C"`). 2.4.29's
  DataTables lowercases them too and compares UTF-16 code units, the same order for every
  character up to U+FFFF. The stock database orders text so anyway (§3); `COLLATE "C"` keeps the
  order on a database whose collation orders otherwise. `lower()` follows the database's
  `LC_CTYPE`: the stock database's `en_US.utf8` folds every letter, a database created with `C`
  folds ASCII letters alone. The README says so.
- Empty and missing values come first in ascending order and last in descending, for every
  key; a case without tasks, or whose tasks all have other statuses, has no share. Ties go by
  case number, descending, in both directions.
- The default order is Title, descending, whose key is the case number, so the header shows it.
  One column sorts at a time (`orderMulti` off).

### 4.4 Search and filters (Z4)

- **Words.** The search box's text splits as DataTables 1.10.16's smart search splits it (§3);
  an empty word matches any case. A case matches when each word occurs, folded, in the
  searched text of at least one of its columns, shown or hidden.
- **Searched texts**, as the order's §4.6 gives them, read this way: the names as stored, not
  passed through `filterXSS`, which changes only a name with `<` or `>`; the state's text keeps
  the renderer's inner double space (`Open  - Reviewed`); Title reads `#` and the number only
  for a name of one or more whitespace characters, as JavaScript's `\s` counts them, and an
  empty or missing name reads as empty; the tags join by commas in the order of their ids,
  which the table shows too; Open since and Open date read as empty for a case without an open
  date, on which 2.4.29's route fails.
- **Column filters.** A case matches when its column's searched text contains the text typed,
  taken literally and folded; on Tags, when one of its tags equals it, folded. The filters and
  the search all apply.
- **Columns that cannot hold a word** are left out of its test: the outcome, the severity, the
  customer, the classification, the state, the owner and the tags become lists of matching ids,
  read from their own small tables, so that a case is tested on its own columns alone; a word
  of anything but digits and dashes cannot occur in Case ID, Open since or Open date.

### 4.5 The queries (Z7)

- A draw runs at most three queries. The page is one: the ids of its cases from the indexes of
  §4.6 alone, with the user's access by `EXISTS`, then its rows, tags and tasks for those ids, at
  most one page of them; the lists of matching ids of §4.4 are subqueries of it. The counts are
  one query each: the cases that match, and, while a search or a filter is set, the cases the
  user may see. The quick view runs one query. No query carries more case ids than a page.
- A count reads the cases the user may see under the switch first, from the indexes, and tests
  the search and the filters on them, behind a fence (`OFFSET 0`) that keeps its plan from
  turning on how many cases the planner guesses they pass (Z20). A case's tags are probed only
  once some tag matches the word or the text, and Title reads `#` and the number only for a word
  made of `#`, digits and JavaScript's `\s`, the only words that can decide. The transaction of a
  draw sets `jit` off, as it sets `statement_timeout`; the database's own settings stay as they
  are.
- The queries of one request share one budget of 30 seconds: each runs under
  `SET LOCAL statement_timeout` set to the whole milliseconds left of it, so no query runs
  longer than 30 seconds and a request ends well within nginx's 90 (C3). With less than a
  millisecond left no query starts, since PostgreSQL 12 reads a `statement_timeout` of 0 as no
  limit, rounds one under a millisecond to 0 and refuses a negative one. A request stopped
  either way answers 503 with the message
  `The request ran longer than 30 seconds and was stopped.`; the connection goes back to the
  pool clean, and the next request runs as usual.
- The days open use the app's `date.today()`, passed to the query.

### 4.6 The indexes and the vacuum (Z8, Z9, Z17)

| Index | Definition | Serves |
|---|---|---|
| `iw2x_ucea_user_case` | `ON user_case_effective_access (user_id, case_id) INCLUDE (access_level)` | the Overview's access and the check of one case |
| `iw2x_cases_open` | `ON cases (case_id) INCLUDE (owner_id, client_id, name, state_id, review_status_id, status_id, severity_id, classification_id, open_date) WHERE close_date IS NULL` | open cases: the default order, search, filters, the other sorts, the counts |
| `iw2x_cases_all` | the same without `WHERE` | all cases, likewise |
| `iw2x_cases_open_date` | `ON cases (open_date NULLS FIRST, case_id) INCLUDE (owner_id) WHERE close_date IS NULL` | open cases by open date, descending, empty dates last |
| `iw2x_cases_open_date_r` | `ON cases (open_date NULLS FIRST, case_id DESC) INCLUDE (owner_id) WHERE close_date IS NULL` | open cases by open date, ascending, empty dates first, ties by case number descending |
| `iw2x_cases_all_date`, `iw2x_cases_all_date_r` | the last two without `WHERE` | all cases by open date |
| `iw2x_case_tasks_case` | `ON case_tasks (task_case_id) INCLUDE (task_status_id)` | the page's tasks and the sort by tasks |

None is unique. The scale test (§9.5) confirms each against the order's §5; a change of this
table comes back in a round. Each goes with `DROP INDEX CONCURRENTLY IF EXISTS <name>;`, which
the README lists.

**The build at start.** After post-init, the app's gunicorn worker reads the database engine
inside an application context, which Flask-SQLAlchemy 3.0 requires and `app/views.py` lacks at
import, and starts one background thread with a database connection of its own; nothing guards
the call, so an error in it stops the app's start, as an error of post-init does (W3). The
worker builds nothing. A process knows it is the app when gunicorn runs it (`'gunicorn' in sys.modules`), as for the lines of the defaults of
`2.4.29-3`: IRIS imports gunicorn nowhere, and the Celery worker loads the same application
without it, whatever `IRIS_WORKER` holds (C4). Under a PostgreSQL advisory lock, so that one
process builds at a time (another that finds it taken logs so and leaves the build to the
holder), the thread keeps every index of the table that is valid, drops one left invalid with
`DROP INDEX CONCURRENTLY`, and builds each missing one with `CREATE INDEX CONCURRENTLY`, which
blocks no read or write but waits for the transactions open when it starts. Meanwhile the
Overview answers as it does without them. A build interrupted at any point leaves an index
invalid or absent, and the next start completes it. An index is known by its name: a release
that changes one gives it a new name.

**The vacuum (O11).** An index-only scan answers from the index alone only for the table's pages
that the visibility map marks, which `VACUUM` alone marks, and PostgreSQL 12 does not vacuum a
table for inserts alone. So the same thread vacuums the four tables the Overview's queries
answer from: `cases`, `user_case_effective_access`, `case_tags` and `case_tasks`.

- At each start, once the indexes are done, it vacuums all four, and only then logs the ready
  line. The first `VACUUM` of a table no one has vacuumed reads all of it, its TOAST table
  included; a later one skips the pages already marked.
- Then it checks every 60 seconds, and vacuums a table again once the rows inserted, updated or
  deleted in it since its last run began reach 1,000 (W2, W4), whatever the table's size, as the
  counters of `pg_stat_user_tables` count them; `relpages` and `relallvisible` in `pg_class`
  change only when `VACUUM` or `ANALYZE` writes them. The thread reads a table's counter just
  before each run and remembers it once the run has ended, so the rows changed while a run lasts
  count toward the next one. With 999 rows changed in each table, no run comes; one row more
  brings a run within 60 seconds, without a restart. A tenth more cases, by the rules of the
  order's §5, passes the mark of all four tables.
- Each `VACUUM` runs with `vacuum_cost_delay` at 2 ms in the thread's session, the throttle
  PostgreSQL 12 gives autovacuum, so that it shares the disk with the requests as autovacuum
  does. It takes the lock `CREATE INDEX CONCURRENTLY` takes, so the thread runs one at a time,
  and it waits for an autovacuum that holds the lock, which PostgreSQL then cancels unless it
  prevents wraparound.
- A table the app's role does not own is neither indexed nor vacuumed, since PostgreSQL would
  skip such a `VACUUM` with a warning only; the log says so. It counts as neither, so the ready
  line does not come, and the start's `not ready` names it rather than promising a retry: once
  the table is the role's own, the next start takes it, and no check does (C19, C22). In a stock
  deployment the app's role owns all four.
- On a quiet database, once a run has ended, `relallvisible` equals `relpages` in `pg_class` for
  each table it vacuumed.
- After the ready line, a check or a `VACUUM` that fails logs an ERROR naming the table and the
  cause, and the thread goes on: a table whose run failed keeps its mark passed, so a later check
  tries it again. An error the thread does not expect is logged with its traceback, and the
  thread goes on checking; nothing ends it quietly (C9). One that comes during a start's work
  has the next check do that work again, as a lost connection does (C20).
- A counter lower than the one the thread remembers means the statistics were reset, as
  `pg_stat_reset()` does: the thread vacuums that table at that check, logging the reason, and
  remembers the counter as it stood when the run began (C9, W4).
- A thread that loses its connection opens a new one at its next check, and does the work of a
  start again.

The app's log, in IRIS's format, as the lines of the defaults of `2.4.29-3`, through the logger
`app.iw2x.maintenance`, which post-init leaves at INFO where it sets the root logger to WARNING
(W5):

```
… :: INFO :: maintenance :: … :: iris-web-2x: building index iw2x_ucea_user_case
… :: INFO :: maintenance :: … :: iris-web-2x: index iw2x_ucea_user_case built in 41.2 s
… :: WARNING :: maintenance :: … :: iris-web-2x: index iw2x_cases_all was left invalid by an interrupted build; building it again
… :: INFO :: maintenance :: … :: iris-web-2x: vacuuming cases
… :: INFO :: maintenance :: … :: iris-web-2x: cases vacuumed in 212.4 s
… :: INFO :: maintenance :: … :: iris-web-2x: ready: 8 of 8 indexes, 3 built at this start; 4 of 4 tables vacuumed; in 310.5 s
… :: INFO :: maintenance :: … :: iris-web-2x: vacuuming case_tags: 120000 rows changed since its last run
… :: INFO :: maintenance :: … :: iris-web-2x: case_tags vacuumed in 2.1 s
… :: ERROR :: maintenance :: … :: iris-web-2x: vacuuming case_tasks failed (…); a later check tries again
… :: INFO :: maintenance :: … :: iris-web-2x: vacuuming cases: its counters fell back (statistics reset)
```

A build or a vacuum that fails logs an ERROR naming the index or the table and the cause, and
the ready line becomes a WARNING that names what is missing and when it is tried again, such as
`iris-web-2x: not ready: 7 of 8 indexes; 4 of 4 tables vacuumed; the next start tries again` or
`iris-web-2x: not ready: 8 of 8 indexes; 3 of 4 tables vacuumed; a later check tries again`, or
`iris-web-2x: not ready: 8 of 8 indexes; 3 of 4 tables vacuumed; not the app role's own: case_tags`;
when more than one applies, the tail names each, apart (C19).
After a start that ends so, the checks go on: the next one takes a table whose vacuum failed
again, and the line `iris-web-2x: ready:` comes at the check that vacuums the last of the four,
provided all eight indexes are valid; an index that failed to build waits for the next start
(C10). The order's §5 holds from the line `iris-web-2x: ready:` on.

### 4.7 The page (Z6, Z10)

- `overview.js` turns DataTables' server-side processing on and builds the request of §4.1 from
  DataTables' own; the page sizes are 10, 25, 50 and 100, with 25 by default. The columns, their
  renderers, the column control, its stored choice and `IW2X_OVERVIEW_COLUMNS` stay those of
  `2.4.29-3`, but Open since, which shows an empty cell for a case without an open date, as Open
  date does (C21).
- The search box and each filter field send their request 400 ms after the last change, in
  place of DataTables' throttle and IRIS's `keyup` handler; a field's text goes as typed,
  without the regular expression `tableFiltering` makes of it. Tasks gets no field, through
  `tableFiltering`'s own `exclude_columns`. The clear button, and hiding a column, clear a
  filter at once. `datatablesUtils.js` stays stock.
- SearchBuilder goes: `overview.html` loads none of its scripts and stylesheets, and the column
  control sits alone in `#table_buttons`. Export, Copy and row selection stay absent.
- Clicking a title opens the quick view, which fetches its case from the second route and shows
  what 2.4.29 shows.
- An error shows in the table's body as `The cases could not be loaded: <message>`, with the
  information line empty, and never as an `alert()`; the next request runs as usual. The message
  is the envelope's; for an answer without IRIS's envelope, such as nginx's 502 or 504 page, it is
  the status and its reason (`HTTP 502 Bad Gateway`), never the body; with no answer at all, as
  when the connection drops, it is `no answer from the server`. A message goes into the cell as
  text, never as HTML. A request the page drops for a newer one shows nothing (C3).
- Refresh and the switch draw the first page again, with the search, the filters and the order
  kept; Refresh notifies as in 2.4.29.
- The page holds the two numbers of the last answer it showed that carried them, with the
  switch, the search and the filters they were counted for. It sends `counts=false` only while
  those equal the current switch, search and filters (W1, C8), and fills the information line
  from what it holds; Refresh drops what it holds. So a page click or a sort goes without the
  counts, while a draw after a change of the switch, the search or a filter counts, and so does
  the next draw after a counting draw that failed or that a newer draw overtook. As in 2.4.29,
  the numbers hold until then: a case another user creates or closes meanwhile shows in the
  rows but not in the numbers, so the last page may be a row short or long.

## 5. Part B — a new tag added twice at once (Z11)

- `Tags.save()` (`app/models/models.py`) looks the title up as it does; when the tag is absent
  it inserts it with `INSERT … ON CONFLICT (tag_title) DO NOTHING`, commits, and returns the tag
  the database holds, so the request that loses the race gets the winner's tag.
- `add_db_tag` (`app/datamgmt/manage/manage_tags_db.py`) returns what `save()` returns.
- Every path of the order's §2 B goes through these two. Everything else stays: titles unique
  with their letter case, the tags field of alerts, IOCs, assets, events and tasks, `case_tags`.
- Two requests that change the tags of one case at once still race on its rows of `case_tags`,
  as in 2.4.29, whether the tag is new or not; B does not cover them.

## 6. Part C — the summary editor (Z12)

- The editor keeps the text it last loaded or saved, as Ace gives it back after setting it, and
  a local change is a difference from that text. The server's CRC-32 is compared with the
  server's alone (`#fetched_crc`), so `crc32.js` no longer decides anything and stays stock.
- A sync with no local change posts nothing; if the description changed on the server, the
  editor takes it without a conflict.
- A local change and a change on the server: the message of 2.4.29, the local text copied to the
  clipboard as 2.4.29 copies it, then the editor takes `case_description` and its CRC; the
  description on the server stays as it is.
- After either replacement the badge reads `Changes saved` and the last sync time is set, as
  after a save.
- A save announced over the collaboration socket reloads the editor without a check, as in
  2.4.29, since the other editors received the saving editor's changes as they were typed; it
  sets the kept text too, so the next sync posts nothing.

## 7. The swap and the way back (Z13)

- **The database.** The indexes are the only change (§4.6). An earlier image ignores them and
  keeps them current with its writes; its pages do not call the new routes.
- **The browser.** `overview.html` names `overview.js?v=2.4.29-4` and `case.html` names
  `case.summary.js?v=2.4.29-4`; `case.notes.js` keeps `?v=2.4.29-3`, and `crc32.js` its stock
  URL. A browser that used `2.4.29-3` loads the new scripts at once; after a way back, the
  earlier pages name the earlier URLs, served from the browser's cache or that image. The
  stored column choice applies on both.

## 8. The files (Z14)

| Patch | File, under `/iriswebapp` | sha256 before |
|---|---|---|
| `0013-overview-paging-template.patch` | `app/blueprints/overview/templates/overview.html` | after `0009` |
| `0014-overview-paging-script.patch` | `app/static/assets/js/iris/overview.js` | after `0010` |
| `0015-overview-paging-views.patch` | `app/views.py` | `7221ce4a2ca82ffc0f762596c710159575efce52fda4921f10a72efab33a0f36` |
| `0016-tags-insert-model.patch` | `app/models/models.py` | `b513ab6d1d8e772a6ad3e68e4885d30f82022a9a95461cff2b1b69d4e369cde0` |
| `0017-tags-insert-add-db-tag.patch` | `app/datamgmt/manage/manage_tags_db.py` | `768ebac59aeda95cc259b26428993452871a9e1a9fb5b7133d6aab7e624b5eee` |
| `0018-summary-editor-template.patch` | `app/blueprints/case/templates/case.html` | `a7721f259e13a3c26c8805e12ca5dc28049f5337608f1b5ca34f9fdba6317da3` |
| `0019-summary-editor-script.patch` | `app/static/assets/js/iris/case.summary.js` | `d64c32d90e6808d6c38312c27765bc92f96eb2ade9b23da6cf18ee3d8cc032a7` |

`app/views.py` registers the routes of §4.1 and starts the build of §4.6 after post-init. The
values are those of the tag's files; the build checks them on the base. Three files are added,
under `app/iw2x/`: `__init__.py`, `overview.py` (the routes and their queries) and
`maintenance.py` (the table of §4.6, the build of the indexes and the vacuum). The repository
keeps them in `added/`, at their paths under `/iriswebapp`, with their sha256 in
`patches/added.sha256`; the build checks that the base has none of them, installs them mode
`644`, owner `root:root`, and checks them. Seventeen files of IRIS change and three are added.

## 9. Tests (Z15, P1)

Each check prints `ok` or `FAIL`, tagged `[new]`, which holds only with the change, or
`[same]`, which holds on both images. With `--control <image>` the image is both the image
under test and the earlier one, and the run passes when every `[new]` check fails and every
`[same]` check passes. CI pins `2.4.29-3` by its registry digest
(`ghcr.io/janwychowaniak/iris-web-2x@sha256:763a267182a6cd466e9b355aefdd4022d6bacec19fb3133a7dbe87e6e7d846ca`).

### 9.1 Without a browser

`scripts/check-image.py` checks the three added files (none in the base; in the image with
their mode, owner and sha256), allows them and the directory `app/iw2x` in its filesystem
check, and extends the check of versioned script names to `case.summary.js`.

### 9.2 `check-ui.py`

It keeps its images, `--old` and `--control` on `2.4.29-2`. T7 no longer uses SearchBuilder, and
counts the rows from the information line, which both images show; its other checks stay. T12 to
T15 read the start log's lines of the module `configuration` alone, where the defaults are
logged, since the upkeep's lines begin with the same prefix (C25).

After the release, for T15's one failure in CI (W6, W7, C27 to C36): a wait that runs out, or
whose condition raises, fails its check with one line that names what did not come, then what
became of the request it depends on, sent since the action the wait follows (no answer, its status,
a failure, or none sent), where the page is and what it shows, its other requests amiss and its
scripts' errors, or that the page gave no answer about its state; any other action that Playwright
ends, by its time or an error, names what it waited for and each open page's requests amiss,
Socket.IO's counted apart, and so does a run stopped between checks. The end of the app's log, of
nginx's error log and of its access log but the static files served, and the database's sessions
follow on lines of their own. T17,
`[same]`, refuses the Overview's script at each run, so that the Overview's wait runs out, and
checks its line and that the server's side reads. `.github/workflows/ui-repeat.yml` runs the
test again and again by hand on the published image, with `--old` on `2.4.29-2`, until a run
fails or the runs asked for pass. The base `Profile` keeps the list of open profiles only on a run
that has one (C37); in `check-app.py`, whose profiles it builds, the waits through its methods
name what did not come, without the server's side (C38).

### 9.3 `check-app.py <image> --old <image>`

The stack of `check-ui.py` (the stock database and nginx, browser profiles kept on disk), with
`--old` set to `2.4.29-3` in CI. Cases come from IRIS's API, with titles in and outside ASCII, the
tags `alpha`, `beta` and `beta2`, tasks of every status (one case with one task of four done,
one whose tasks are all canceled), cases without a classification, and some cases closed; a
second user sees only some cases; the database gets what the API cannot make: open dates over
five days, a case without an owner and a second access row of one user for one case. A change of
a summary on the server is made in the database, since IRIS's own update through the API is
announced over the collaboration socket, which reloads an editor without a check. A first profile
uses `--old` before the swap and after the way back. The expected orders and sets of cases come
from the database, and the checks of numbers and orders judge the rows the table lists, so that a
check fails for its own rule. Where a check stops the app, the stack first repeats a request
through nginx until it answers 502 within a few seconds, and prints what each answered (C24).

| # | | Check |
|---|---|---|
| A1 | new | The Overview asks the server for one page: 25 rows out of more than 25 cases, and the page sizes 10, 25, 50 and 100 |
| A2 | same | The numbers the information line shows equal the rows the table lists, with and without a search or a filter, and its total stays that of the rows listed without them |
| A3 | new | The newest case comes first; each sortable column sorts the cases listed by its key both ways, ties by case number descending; pages of ten under an order full of ties neither overlap nor skip a case; Tags does not sort; shift-click sorts by one column |
| A4 | same | The search finds words in different columns, a phrase in quotes, and `ÉTÉ` finds `été`; a word that only a hidden column holds finds its case (C11); `.`, `(`, `%`, `_`, `\` and `'` in the search box read literally |
| A5 | new | A filter reads its text literally and folded, `.`, `(`, `%`, `_`, `\` and `'` included; Tags matches a whole tag (`Beta` finds `alpha, beta`, not `beta2`); Tasks has no field; filters and search apply together |
| A6 | new | Six characters typed at once send one request; no SearchBuilder |
| A7 | same | The cells of the same cases render as on `--old`; the column control and its choice work |
| A8 | new | The quick view fetches its case when it opens and shows, for a case no other check changes, what it showed for that case on `--old`, the relative time apart (C12); its route answers 404 for a case the user may not see |
| A9 | same | The second user sees exactly their cases; the case without an owner is absent; the case with two access rows shows once; the switch shows all cases |
| A10 | new | With `user_case_effective_access` locked by the test once the page has loaded, Refresh shows the error in the table after 30 seconds; once the lock is gone, Refresh shows the rows |
| A11 | same | `GET /overview/filter` answers as on `--old`, for the same database |
| A12 | same | Tasks is not searched: `0.25`, the share of a case with one task of four done, finds nothing, on 2.4.29 too (§3) |
| A13 | new | Empty and missing values come first in ascending order and last in descending, ties among them by case number descending, on Classification (cases without one) and on Tasks (cases without tasks, and one whose tasks all have other statuses) |
| A14 | new | With the app stopped, Refresh shows nginx's 502 in the table as `HTTP 502 Bad Gateway`, as text; with the app running again, Refresh shows the rows; with nginx stopped, `no answer from the server`; with both running again, Refresh shows the rows (C26) |
| A15 | new | A page click, a page size and a sort send `counts=false` and keep the numbers; a search, a filter, the switch and Refresh count again; after a counting draw that fails (the app stopped) and after one that a newer draw overtakes, the next page click and the next sort count (W1, C8) |
| A16 | new | Values §4.1 does not allow answer 400 in IRIS's envelope: a page size, an order of Tags, a direction, a start, a filter of Tasks, and a NUL in the search and in a filter; a request after them answers 200 (C18) |
| E1 | new | With a description holding text outside ASCII and mixed line endings, a sync without a change posts nothing and logs no update |
| E2 | new | A change on the server with no local change replaces the editor's text without a conflict |
| E3 | new | A local change and a change on the server: the message, the local text in the clipboard, then the server's description, `Changes saved`, and the next sync posts nothing |
| E4 | same | With ASCII text a sync without a change posts nothing, and typing then saving posts the text |
| B1 | new | Two requests through `add_db_tag` (two case updates), made to interleave, both succeed; the database has one tag, which both cases link |
| B2 | new | The same through `Tags.save()` (two cases created from one template) |
| B3 | same | A new tag added alone links to its case, and stays in an IOC's tags field |
| S1 | new | The first profile, which used `--old`, gets the new Overview and the new summary editor after the swap, with its cache and data kept |
| S2 | same | After the way back it gets those of `--old` again, with its column choice |

Two requests interleave because a session holds `LOCK TABLE tags IN SHARE MODE`, which lets
them look the title up but not insert it, until `pg_locks` shows both waiting; on `2.4.29-3` the
second insert then fails every time.

### 9.4 `check-start.py <image> --old <image>`

The stock database, the app and the worker of an image started together with a broker, the
worker waiting for the app as the upstream compose makes it; the stock 2.4.29 is the base the
Dockerfile names. A worker takes a task when IrisCheck's manual hook, called on a case, ends in
IRIS's task results as a success: every image here has IrisCheck, and the stock 2.4.29 has no
renderer. Each start finds the broker up and no task left queued by an earlier start.

| # | | Check |
|---|---|---|
| I1 | new | Swapped in under a database the stock 2.4.29 has used, the app's log names the eight indexes it builds, the four tables it vacuums and the ready line, and all eight indexes are valid |
| I2 | same | On each start of the image, and of the earlier images before the swap, the app answers and the worker takes a task; the way backs are I3's and I6's |
| I3 | same | Back on the stock 2.4.29, it starts, answers, and its worker takes a task |
| I4 | new | After that way back the eight indexes are still there, valid |
| I5 | new | I1 under a database `--old` has used |
| I6 | same | I3 with `--old` |
| I7 | new | A build kept waiting past 180 seconds by a transaction that holds an old snapshot: the app answers meanwhile and gunicorn keeps its worker, the worker takes a task, the Overview answers, and the ready line comes only once the transaction ends |
| I8 | new | The app stopped while a build waits, with the build's database connection, which outlives its client while it waits, leaves an index invalid; the next start logs it, builds it again, and all eight are valid |
| I9 | new | A start with every index present builds none, vacuums the four tables and logs the ready line |
| I10 | new | At the ready line, after an `ANALYZE`, which writes the marked pages into `pg_class` and marks none, `relallvisible` equals `relpages` for each of the four tables, none without pages |
| I11 | new | Rows added by SQL past the mark of §4.6, 1,100 in each of the four tables, are followed, without a restart and within 120 seconds, by a run the log names for each, after which, read as in I10, `relallvisible` equals `relpages` again |
| I12 | new | A later run, brought by rows added as in I11 and 1,100 more in `case_tasks`, that the test makes wait on a lock and then cancels (`pg_cancel_backend`) is logged as an ERROR, and a later check vacuums the table, which the log names; the same once the test ends the thread's connection (`pg_terminate_backend`) (C9) |
| I13 | new | After `pg_stat_reset()` the next check vacuums the four tables, and the log gives the reason (C9) |
| I14 | new | A start whose vacuum the test cancels the same way ends with the WARNING `not ready`; a later check vacuums the table and logs the ready line, without a restart (C10) |
| I15 | new | A run of `case_tasks` that 1,100 rows bring waits on a lock while 1,100 more are added; once the lock goes and the run has ended, a later check brings one more run of the table, which the log names, without a restart (C17, W4) |
| I16 | new | With `case_tags` owned by another role, a start logs that table's line and ends with the WARNING `not ready` naming it, and no ready line comes at the next check; once the table is the role's own again, the next start logs the ready line (C23, C19) |

### 9.5 `check-scale.py` and `.github/workflows/scale.yml` (P1)

Run by hand (`workflow_dispatch`, never on a push, on the image of the commit, the control, or
both), and locally the same way: `check-scale.py <image> --control <image>` builds the databases
once and runs on both images; either image may be left out. Its checks R1 to R7 are the order's
§5.1 to §5.7, worded in the script's docstring as the README will word them (Z21).

- It builds both databases of the order's §5 from nothing: the stock database image in a
  container with 1 GiB of memory and no swap, its schema made by the post-init of the first
  image given, users 2 to 6 service accounts made through IRIS's API, then the rows by
  `generate_series` in SQL, then `ANALYZE` and no `VACUUM` (O10): the image's start vacuums the
  four tables of §4.6, and the order's §5 is measured from its ready line. Case n of N opens
  ⌊(N − n) · 730 / N⌋ + 1 days before the build. The descriptions and the custom attributes are
  random, so stored at their size: the reference database takes 7.65 GB. The containers share a
  network of their own with no way out.
- A client container in the stock base image, on that network, calls the app's port with the API
  keys of the six users and times each request from its sending to the last byte of its answer,
  three discarded runs, then 20 (C1). For a request of the Overview, a run's page time is the
  client's time less that answer's `count;dur`: the median of the 20 differences is the page's
  time of the order's §5.1 and §5.2, the median of `count;dur` the counts' time of §5.3, and the
  median of the client's times that of §5.4 and §5.5. A request within a case has the client's
  time alone. Each request of the Overview goes as the page sends it (W1): with the counts for
  the first draw and after a change of the switch, the search or a filter, with `counts=false`
  for a draw that changes only the page, its size or the order; a draw without the counts has no
  `count;dur`, so its client's time is its page's time. Each answer of R1 must carry a full page
  and the count the rules of the order's §5 give.
- **Memory** (P1): the app container's cgroup memory, on an app container started for the
  requests of §5.1. Its level is `memory.current` when the app first answers, and `memory.peak`
  is read just before the requests (C16). If `memory.peak` after the requests is higher, the rise
  is that peak less the level; if not, the start or its upkeep set the peak, and the rise is the
  highest `memory.current`
  sampled every 100 ms while the requests run, less the level, and the result says it was
  sampled.
- **Asserted** on the image: R1, with the counts apart, and R6. R6's queries are read in an
  untimed pass with `auto_explain`, from the ready line on: no list of more case ids than a page,
  and no query that returns more rows than a page of cases with three tags and three tasks each.
  The pass fails unless it has read the plans of the requests it sent, and its line says how many
  (C14).
- **Shown** on `--control`: on `2.4.29-3`, whose one request `GET /overview/filter` stands for
  every page, R1 and R6 fail, R1 by time alone (C13). Its requests run in R1's order. One longer
  than 30 seconds on 100,000 cases is cut there and not run on the reference database; there
  each run is cut at 30 seconds too, and a request that ends within them shows its median
  against R1's allowance (C15); the app restarts after a cut. On either image, an answer other
  than 200, or a connection lost otherwise than by the cut, stops the run as broken (C13). Its
  memory is the rise within 120 seconds of `GET /overview/filter` by user 1, the app under a
  limit of 2 GiB, which stops it there; its queries are read until the first that R6 forbids. On
  100,000 cases that request takes 342 seconds, so the method of 20 runs cannot run on it.
- **Recorded**: the times of §5.2 to §5.5; how long the indexes take to build and the tables to
  vacuum on the reference database; a start on it without the indexes; a start after an
  interrupted build; how long a cheap request of another user waits during the slowest request of
  R2 to R5; the state just under the mark (Z22); after a tenth more cases, when the image's next
  vacuum came and how long it took.
- The last result goes into this file and, after the release, into the README.

**Step 2's result**, on this repository's development machine (4 threads, 16 GB):

- `check-scale.py --control 2.4.29-3`: the databases built in 83 s (0.78 GB) and 833 s
  (7.65 GB); R1 and R6 fail. R1: on the reference database the summaries of users 1 and 6 take
  longer than the 80 and 78 ms R1 allows them, and user 6's Overview switched off longer than its
  4.5 s; the Overview of user 1 either way, and user 6's switched on, take longer than 30 seconds
  on 100,000 cases. R6: the memory rose 455 MB within 120 seconds on the reference database and
  171 MB on 100,000 cases, where 206 MB are allowed; IRIS's query of the user's access returned
  100,000 and 1,000,000 rows.
- The queries of §4.5 as planned (Z20), timed in PostgreSQL from a client in the database's
  network, three discarded runs, then the median of 20, on databases built by the same rules
  with the eight indexes of §4.6 and the four tables vacuumed: every page of R1 within 1.3 ms of
  its time on 100,000 cases (2.1 to 15.8 ms on the reference database), the access check of a
  summary 0.3 ms; R2 174 ms, 425 ms switched on; R3, both counts of a draw, 125 to 649 ms, 307
  to 1,547 ms switched on; R4 at most 899 ms (the tag `all`), R5 at most 2.4 s (Open date's
  filter with no match). Built plainly, the eight indexes took 107 s on the reference database,
  and the throttled vacuum of `cases` 411 s.
- Before Z19 the first page by open date took 23 ms on 100,000 cases, a sort of every case;
  before Z20 the count of `word-77` switched on took 723 ms on 100,000 cases, the planner driving
  the count from the access rows. With JIT the heaviest queries took up to 0.4 s longer or 60 ms
  less; PostgreSQL turns it on by a query's estimated cost, which grows with the cases.

**Step 3's result**, on the same machine, the working tree of step 3 built as
`iw2x-maint:2.4.29-4`:

- `check-scale.py <image> --control 2.4.29-3`: the databases built in 89 s (0.78 GB) and 887 s
  (7.65 GB); R1 and R6 hold on the image and fail on the control, as in step 2.
- R1 on the image: the pages took 18.0 to 36.3 ms on the reference database and 18.1 to 37.0 ms
  on 100,000 cases, the closest 12.9 ms under its allowance; the summaries of users 1 and 6 took
  10.7 and 10.2 ms. R6: the memory rose 1 MB on either database, and the pass read 38 and 165
  plans that read cases, for 24 and 90 requests, none that R6 forbids.
- The first start on the reference database, without the indexes: the eight built in 11.5 to
  15.2 s each (0.3 s on `case_tasks`); `cases` vacuumed in 408.9 s, `user_case_effective_access`
  in 23.9 s, `case_tags` in 5.4 s and `case_tasks` in 1.7 s; the ready line after 530.1 s. A start
  after an interrupted build, one index left invalid, was ready 34 s after its container started.
- R2 187 ms, 484 ms switched on; R3's counts 121 to 514 ms, 319 to 1,584 ms switched on; R4 at
  most 545 ms (Tasks ascending), R5 at most 2.6 s (Open date's filter with no match). A cheap
  request of user 2 took 46 ms during the slowest request of R2 to R5, 31 ms alone.
- Z22: with 999 rows changed in each table, no run came in 529 s. By the method, R2 and R3 took
  1 to 82 ms more than on the vacuumed tables; cold, the medians of three samples differed by
  +5, −74 and −1 ms. One row more brought a run of each table within 10, 20, 24 and 26 s, which
  took 8.1, 9.5, 3.9 and 2.7 s.
- A tenth more cases, added in 91 s: `cases` was vacuumed within 4 s, in 35.5 s, and the other
  three within 71 to 75 s.

**Step 4's result**, the last, on GitHub's `ubuntu-24.04` runner: `scale.yml`'s run `49161050243`
on `8f6027e`, whose image has the release's content. It is the README's.

- The databases built in 58 s (0.78 GB) and 412 s (7.65 GB); R1 and R6 hold on the image and fail
  on the control.
- R1 on the image: the pages took 8.9 to 18.3 ms on the reference database and 8.8 to 17.7 ms on
  100,000 cases, the closest 29.4 ms under its allowance; the summaries of users 1 and 6 took 4.7
  and 4.5 ms. R6: the memory rose 1 MB on either database, and the pass read 38 and 164 plans that
  read cases, for 24 and 90 requests, none that R6 forbids.
- The control: the summaries of users 1 and 6 took 206.9 and 207.5 ms, past the 59 ms allowed;
  the Overview was cut after 30 seconds on 100,000 cases, and user 6's on the reference database;
  the memory rose 456 MB within 120 seconds there and 337 MB on 100,000 cases, past the 404 MB
  allowed.
- The first start on the reference database, without the indexes: the eight built in 4.6 to 5.4 s
  each (0.1 s on `case_tasks`); `cases` vacuumed in 277.0 s, `user_case_effective_access` in
  19.8 s, `case_tags` in 2.8 s and `case_tasks` in 1.5 s; the ready line after 335.8 s. A start
  after an interrupted build, which left no index invalid there, was ready 8 s after its container
  started.
- R2 125 ms, 302 ms switched on; R3's counts 80 to 366 ms, 207 to 1,009 ms switched on; R4 at most
  378 ms (the tag `all`), R5 at most 1,535 ms (Open date's filter with no match). A cheap request
  of user 2 took 13 ms during the slowest request of R2 to R5, 12 ms alone.
- Z22: with 999 rows changed in each table, no run came in 257 s. By the method, R2 and R3 took 3
  to 54 ms more than on the vacuumed tables; cold, the medians of three samples differed by +4,
  +12 and +2 ms. One row more brought a run of each table within 36, 42, 46 and 46 s, which took
  4.3, 5.9, 2.4 and 1.8 s.
- A tenth more cases, added in 46 s: `cases` was vacuumed within 38 s, in 24.0 s, and the other
  three within 40 to 44 s.

### 9.6 The checks of today

Every check that CI runs on `main` at `fc2d801` runs again, on its images: the renderer's tests,
the upstream lines, `check-image.py`, `check-iris.sh` with its control on `2.4.29-1`,
`check-ui.py` with `--old` and its control on `2.4.29-2`, T7 replaced, and the archive round
trip. CI adds §9.3 and §9.4 with their controls on `2.4.29-3`, the release runs §9.3 and §9.4
before it publishes, and the timeouts of CI's `image` job and of the release's job grow to fit
them.

## 10. Documentation (Z16)

- **README:** the list of what the image adds gains A, B and C ("seven things" becomes ten);
  "Twelve files of IRIS change" becomes seventeen, three added, and the table gains their rows.
  A section on A: the routes, the order, the search and the filters, the indexes with the SQL
  that removes them, the vacuum and when it runs, the start log's lines, the 30-second limit,
  the dependency on the database's ctype, and the last result of the scale test; sections on B
  and C. The column control no longer sits "under Add filter". The list of checks names the new
  tests and the scale job; the examples name `2.4.29-4`.
- **NOTICE:** "twelve files" becomes seventeen, and the added files are listed, all as this
  repository's own change.
- **Dockerfile:** the header comment names A, B and C; the build installs and checks the added
  files; the `LABEL` description stays.
- **CHANGELOG.md:** the entry of `2.4.29-4`, with placeholders for the date, the digest, the
  image Id and the Python, the base digest, and the notes of §12.
- **VERSION:** `2.4.29-4`.
- **scripts/:** the three comments that name `2.4.29-3`'s `SPEC.md` name the README instead,
  and no new comment names a `SPEC.md`. The renderer's own comment (`render.py`, "SPEC §5.4")
  stays: the renderer is out of scope, and any change of its files makes a new renderer version.

## 11. Steps (Z16)

Each step ends with a `reply-NN.md`; the consumer verifies it and answers.

1. After the go: `check-app.py` and `check-start.py`, run with `--control` on `2.4.29-3` before
   anything of the change exists (every `[new]` check fails, every `[same]` check passes), and
   `check-ui.py` with T7 replaced, run with `--control` on `2.4.29-2`.
2. `check-scale.py` and `scale.yml`: both databases built, and the run with `--control` on
   `2.4.29-3`, where §5.1 and §5.6 fail; with it, the planned queries and indexes timed in
   PostgreSQL on the reference database with the four tables of §4.6 vacuumed as the image will
   leave them, so that §4.6 meets the order's §5 before the code.
3. The change: A4 and A8 as C11 and C12 change them, and I15, A16 and I16 as C17, C18 and C23
   add them, each shown by a variant that breaks its rule alone, A8's, I15's, A16's and I16's on
   the built image; the patches, the added files, `VERSION`, the documentation, and the steps of
   §9 in `ci.yml` and `release.yml`; a local classic build, every CI script run locally on it,
   `check-app.py` and `check-start.py` with `--old` and their controls, `check-ui.py` likewise,
   and `check-scale.py` on the built image, whose result goes into §9.5. The consumer then
   accepts the local build (K2–K7, K11–K14).
4. On the owner's word: the push, CI green on GitHub on that commit, and a run of the scale
   job; the tag message shown to the owner.
5. The tag on the owner's word, the release, the owner's commit of the published values, the
   consumer's acceptance of the published image and the archive (K1–K3, K5, K8–K10), and the
   removal of this file.

## 12. The tag message, to be (Z16)

```
iris-web-2x 2.4.29-4

DFIR-IRIS 2.4.29 (ghcr.io/dfir-iris/iriswebapp_app@sha256:d7d23026bdde593278075821d3abc8649fe28d618d5784cc9875bd7a3d05699b) with:
- the Celery worker's pool children drop the database session and connections inherited
  from their parent: iris-backend 294ed4a1 and the tasks.py change of 9098c754;
- the loggers that exist when IRIS's database migration configures logging at start stay
  enabled, in the application and in the worker: among them Celery's, which log how each
  task ended and the exception a signal handler raised;
- IrisFacadeRenderer 0.2.0 built in: state by badge classes, ENVELOPE.md v1 only,
  an unrecognised value shown as "?" without stopping the other tabs;
- IrisWebHooks 1.0.9+jw.2 (fork) in place of 1.0.9;
- the attribute tab buttons of IRIS's modals open their panes under its Bootstrap 4.6.2,
  whatever the tab's name;
- the Overview's columns, shown or hidden by each user and remembered in the browser, with
  the defaults set by IW2X_OVERVIEW_COLUMNS;
- a note's editor, shown or hidden as the user last left it and remembered in the browser,
  with the default set by IW2X_NOTE_EDITOR;
- the Overview paged by the server: one page of cases at a time, sorted, searched, filtered
  and counted on indexes the image creates at start (iw2x_*) and on tables it keeps
  vacuumed, each request stopped at 30 seconds;
- requests that create the same new tag at the same time all succeed;
- the summary editor tells its own unchanged text from a change for any text, and after a
  conflict shows the description from the server;
- the image version in labels, in /usr/share/doc/iris-web-2x/VERSION and in the start log.
```
