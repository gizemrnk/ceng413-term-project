# AI usage log

Course rule: for every AI-assisted task record the tool, the task, what a human
reviewed or changed, and real mistakes the AI made. Every AI-generated change
goes through the same CI checks as hand-written code. Newest entries at the
bottom.

## 2026-12-10 · First release (team member 1: Gizem Örnek)

**Tool:** Claude Code (Anthropic), working in the local repository through the
Claude desktop app; VibeHub guidance read through the VibeHub MCP connector.

| Task | AI output | Human review / decisions |
|---|---|---|
| Requirements analysis of the TermProject brief | Summary of roles, feature blocks, status rules, engineering rules | Gizem confirmed scope: first release = foundation, DB, Docker, CI/CD, Projects, Requirements, minimal epic |
| Architecture and implementation plan | Plan: layers, schema, folders, migration safety, CI | Gizem fixed the stack (Flask, not Node), chose Flask-WTF CSRF, AGENTS.md, ignoring `.vibehub/`, no `activity_log` table, Docker test database, and approved the plan; compared against the teacher's sample prompt (6 additions) |
| Implementation | App factory, models + migration 0001, Projects, minimal Epics, Requirements, templates, guards, health probes, Dockerfile, Gunicorn config, CI workflow, tests, documentation | Pending: Gizem reviews every changed file before the first commit |

### Mistakes made by the AI (found and fixed)

1. **Wrong technology stack in the first plan.** The first plan proposed
   Node.js/Fastify/React because the full development prompt had not been read
   yet. Caught by the human; the plan was redone with Flask.
2. **Form field collided with a model relationship.** The requirement form had a
   field named `acceptance_criteria`; building the edit form from the model put
   the relationship list into the text field and the edit page crashed
   (`AttributeError`). Found by the tests; the field was renamed to `criteria`.
3. **Search treated `%` and `_` as wildcards.** Searching for `%` matched every
   requirement. Found by a test; LIKE wildcards are now escaped.
4. **Write guard registered after CSRF.** Without `SECRET_KEY`, a POST raised a
   500 error inside the CSRF check instead of the intended 503 page. Found by a
   test; the guard now runs before CSRF validation.
5. **Gunicorn 27 control socket.** The container logged a permission error
   because Gunicorn tried to create `/.gunicorn` as the non-root user. Found in
   the local container run; the control socket is now disabled.
6. **Incorrect tests.** One test expected a foreign-key error at `commit()` while
   the SQL ran immediately; another expected a `RuntimeError` that Flask-Migrate
   turns into `SystemExit`. Both tests were corrected (the code was right).
7. **Bandit `nosec` comments.** Explanations written after `# nosec` were
   parsed as test IDs. Moved the explanations to their own comment lines.
8. **Invisible sidebar on desktop.** Bootstrap's `offcanvas-lg` makes the
   panel transparent from 992 px up, so the light sidebar text was almost
   unreadable. Found in a browser check of the running container; the dark
   background is now forced at that width.
9. **SQL built with an f-string in `migrations/env.py`.** `SET lock_timeout` was
   formatted into a `text()` statement. The value was a constant, so it was not
   exploitable, but the VibeHub SAST gate (`avoid-sqlalchemy-text`, ERROR)
   blocked the first build. Local Bandit had not flagged it. Replaced all raw SQL
   there with `select(func.pg_advisory_lock(...))` and
   `func.set_config('lock_timeout', ...)` (bound parameters).

10. **Base image without later security updates.** The digest-pinned
    `python:3.12-slim-bookworm` image still had Debian packages with published
    fixes and the bundled `pip`, so the VibeHub image scan blocked the second
    build (16 gating findings, HIGH and MEDIUM). The runtime stage now installs
    Debian security updates and the image contains no `pip`.

### Notes

- `pip-audit` could not reach PyPI locally because of TLS inspection on the
  network; it was run through the operating system certificate store instead
  (README "Run the tests"). CI runs it normally.
- No secrets were shared with the AI; local test databases use passwordless
  connections bound to `127.0.0.1` only.

## 2026-12-10 · Second release (team member 2: Egehan Kırmızı, Epics and Sprints)

**Tool:** Claude Code (Anthropic) in the Claude desktop app, working in a local
clone of the repository. The task split document (Turkish), AGENTS.md,
PRODUCT.md and docs/ were given to the AI first.

| Task | AI output | Human review / decisions |
|---|---|---|
| Scope from the task split document | Epic module (FR-04) complete, Sprint module (FR-14 to 17), sprint board infrastructure, screens and tests | Egehan confirmed the scope and checked it against the teacher's TermProject slides |
| Epic module | `tracker/epics/`: list with filters and priority sort, detail page with requirements, edit, quick priority change, archive/restore; "New epic" from the requirement form still continues to the requirement form (`next=requirement`) | Egehan tested every epic flow on the live app (create, list, filter, priority change, edit, requirements on the epic page, archive/restore): all passed |
| Sprint module | `tracker/sprints/`: create/edit/list, state transitions with one active sprint per project, add/remove requirements, read-only completed sprints, sprint board page | Egehan tested every sprint flow on the live app (create, date and duplicate-name errors, add/remove requirements, start, second active sprint refused, complete, reopen): all passed. The rules (one active sprint, completed = read-only) were proposed by the AI and accepted by Egehan; the team is informed |
| Sprint board | Pure functions in `tracker/sprints/board.py` with a `status_of` hook for the Test Execution module | Columns follow the status rules in PRODUCT.md; checked on the live board (requirements shown under "No tests") |
| Tests and docs | `tests/test_epics.py` (extended), `tests/test_sprints.py`, guard paths; FEATURES, PRODUCT, ARCHITECTURE updated | No schema change, no migration. CI green on `656b1c0`; VibeHub build and deploy `20261210.4` with no SAST, secret or SCA findings |

### Mistakes and limits

1. **Line too long, missed by reading.** The code was first written on a
   machine without Python or Git, and formatting was checked by reading only.
   When Python was installed, `ruff check` found one line of 101 characters in
   `tracker/epics/routes.py`; `ruff format` fixed it.
2. **No local PostgreSQL.** Docker cannot run on this machine (virtualization
   is off), so Pytest was not run locally. Ruff, Bandit and detect-secrets
   passed locally, and every Epic and Sprint page was opened in a throwaway
   smoke script against in-memory SQLite (not committed). The full Pytest suite
   and the Docker build run in GitHub Actions on PostgreSQL before the VibeHub
   build.
3. **Changed behaviour of an existing test.** Creating an epic used to always
   continue to the requirement form. Now it opens the new epic page unless the
   form was opened from the requirement pages. The existing test was changed to
   match.

## 2026-12-11 · Third release (team member 3: Omer, Test Cases and Test Steps)

**Tool:** Claude (Anthropic) in the Claude desktop app with access to the local
clone, VibeHub guidance and build tools through the VibeHub MCP connector. The
task split document (Turkish), the teacher's TermProject slides, AGENTS.md,
PRODUCT.md, README.md, AI_USAGE_LOG.md and docs/ were given to the AI first.

| Task | AI output | Human review / decisions |
|---|---|---|
| Scope and plan | Plan for FR-09 to 13 and the FR-08 requirement view, checked against slide 5 ("Test cases: link to requirements, ordered steps, copy") | Omer approved the plan before any code was written, including the rule that every test case is linked to at least one requirement of its project |
| Test Case module | `tracker/test_cases/`: list with filters, create, edit, archive/restore, requirement links, copy, steps (add, edit, delete, move up/down) | No schema change, no migration: the tables from the first release were used as designed. Omer committed the change as `2b79bdc` and tested every flow on the live app (release `20261211.1`): new test case from FR-1, add/edit/delete/move steps (numbers stay 1..n after a delete), copy ("Copied from TC-1"), the error when no requirement is linked, archive and restore, and the linked requirement shown under "Waiting for tests" on the sprint board: all passed |
| Integration | Sidebar entry, dashboard count, "Linked test cases" on the requirement page with "New test case", `Requirement.active_test_cases` so archived test cases do not count on requirement pages and the sprint board | Small change in `tracker/sprints/board.py` (owned by team member 2): `planning_status` now ignores archived test cases; existing sprint tests unchanged and passing |
| Tests and docs | `tests/test_test_cases.py` (25 tests), FEATURES (FR-08 to 13 done), PRODUCT, AGENTS, ARCHITECTURE | Locally on PostgreSQL 16: 143 tests passed, coverage 98.6%; Ruff, `db check`, Bandit, pip-audit and detect-secrets clean. CI green on `2b79bdc` (checks and Docker build); VibeHub build and deploy `20261211.1` with no SAST, secret or SCA findings and no gating image findings (only base-image packages without a published fix) |

### Mistakes and limits

1. **Session order warning when linking requirements.** The first version linked
   requirements to a new test case before adding it to the session, so
   SQLAlchemy warned during autoflush ("not in session") when the copy loop read
   the source steps. Found by running the tests with warnings as errors; the new
   test case is now added to the session first.
2. **Unknown step returned 200 instead of 404.** `NotFoundError` is a subclass of
   `ServiceError`, so the delete route caught it and showed a message. Found by a
   test; the step and move routes now look the step up first and answer 404.
3. **Risky first draft of "move step".** It swapped two items inside the steps
   relationship list; with the `delete-orphan` cascade that can delete a step.
   Found in review before the code ran; the final version swaps only the two
   position values in one transaction.
4. **No Docker locally.** The AI environment has no Docker daemon, so the image
   was not built locally (the Dockerfile is unchanged). The Docker build and
   smoke test run in GitHub Actions and in the VibeHub build.

## 2026-12-12 · Fourth release (team member 4: Mustafa Buğra Yılmaz, Test Execution and Live Status)

**Tool:** Claude (Anthropic) in the Claude desktop app, editing the local clone
through a filesystem connector; VibeHub guidance through the VibeHub MCP
connector. The brief, AGENTS.md, PRODUCT.md, README.md and docs/ were read first.
The AI could not run Python, PostgreSQL or Docker itself: every check below was
run by Buğra on his machine and the output was given back to the AI.

| Task | AI output | Human review / decisions |
|---|---|---|
| Scope and plan | Plan for FR-18 to 24 with exact file names, in three phases | Buğra confirmed the edge cases: a test case without steps is "not run"; a requirement without active test cases stays "No tests" (existing column and team decision kept, tests of members 2 and 3 not changed); the latest run includes runs still in progress, so a step result counts at once |
| Phase 1: rules | `tracker/test_runs/status.py` (two pure rules), the latest-run read side, `tests/test_status_rules.py` (37 tests) | Buğra ran Ruff, Pytest (180 passed, 98.63% coverage), Bandit and detect-secrets |
| Phase 2: execution | Start a run (steps copied into `step_results`), record Pass / Fail / Reset per step, complete a run, history with filters, run pages, "Run test" button, sidebar entry; `tests/test_test_runs.py` | Rules proposed by the AI and accepted by Buğra: one run in progress per test case, a run can be completed only when every step has a result, completed runs are read-only. Buğra tested it in the browser: a failed step turned the requirement to "Failed" before the run was completed |
| Phase 3: live status | Sprint board uses the derived status on every request and refreshes every 15 seconds; derived badges on requirement, epic, sprint and test case pages; `/traceability` (epic, requirement, test case, step, latest result); dashboard summary; `tests/test_traceability.py` and `tests/test_integration_demo_flow.py` (demo flow through the real pages) | Pending at the time of writing: full local checks and VibeHub build. Verified later (final review, 2026-12-12): commit `8715762` was built and deployed on VibeHub as release `20261211.2`, it is the running version, and VibeHub reports no fixable vulnerabilities for it; the full suite passed locally on the isolated test database (215 tests, 98.83% coverage). No schema change and no migration in this release |
| Docs | FEATURES (FR-18 to 24 split into rows, all done), ARCHITECTURE, DATABASE (latest-run rule), PRODUCT, AGENTS | Buğra reviewed the wording |

### Mistakes made by the AI (found and fixed)

1. **Wrong database port in the first test instructions.** The first
   `TEST_DATABASE_URL` used port 5432 (the CI port); the README's local test
   container uses 55432. Buğra's command printed nothing useful; fixed after
   re-reading the README.
2. **First plan removed the "No tests" column.** The plan treated "no linked
   test" like "waiting for tests". Buğra rejected it, because the column and the
   decision are in PRODUCT.md and members 2 and 3 have tests for it. The rules
   now return `no_tests` for zero active test cases.
3. **Wrong file count.** The AI said 17 files (11 new, 6 changed) for the phase 2
   commit; `git diff --cached --stat` showed 16 (10 new, 6 changed).
4. **Two defects caught by self-review before the first run.** Three lines were
   longer than 100 characters (Ruff E501), and `record_step_result` assigned the
   result before it validated `actual_result`, so an invalid text could leave a
   half-changed object. Validation now happens before any assignment.
5. **Test helper left runs open.** In `tests/test_traceability.py` two tests
   started a second run while the first was still in progress, which the one-open-run
   rule correctly refuses. Found by Pytest (2 failed, 212 passed); the helper now
   completes the first run. The application code was right.
6. **Commit message trailers.** The AI added `Co-Authored-By` and session lines
   to the suggested commit. Buğra asked whether they were needed; no VibeHub, CI or
   course rule requires them, so they were removed. This log is where AI use is
   recorded.
7. **Git pager.** `git diff --cached --stat` opened a pager and blocked the
   terminal; the AI then switched to `git --no-pager` in later commands.

## 2026-12-12 · Final technical review, Market listing and documentation (team member 1: Gizem Örnek)

**Tool:** Claude Code (Anthropic) in the Claude desktop app, working in the local
clone; VibeHub through the VibeHub MCP connector (read-only checks and the Market
listing only).

| Task | AI output | Human review / decisions |
|---|---|---|
| Final technical review | Read-only review of all four releases at `8715762` against the course requirements: code, Docker, configuration, health checks, CI, status rules, demo flow, documentation and this log. Local checks on the isolated test database: Ruff, Pytest (215 passed, 98.83% coverage), Bandit, pip-audit and detect-secrets clean. On VibeHub: `main`, the last successful build and the deployed release (`20261211.2`) are the same commit; pod ready with 0 restarts; `/healthz` and `/readyz` 200 | Gizem gave the requirement list, asked for a report before any fix, and decided which follow-ups to do. The GitHub Actions result for `8715762` was not visible to the AI (private repository) |
| Market listing | Turkish and English title, tagline, description and tags written from the code and the VibeHub settings, saved as a draft | Gizem reviewed the draft in the Composer and published it herself |
| Documentation | README: live application and Market page links. This log: verified results for the fourth release and this entry | Shown to Gizem as a diff before any commit; committed only with her approval. Gizem's detailed source code review of the first release is still pending (see the first entry); it is planned for the presentation preparation |

### Mistakes made by the AI (found and fixed)

1. **Dockerfile line continuations lost.** On 2026-12-10 the AI's edit script
   wrote the two new `RUN` commands of commit `08090ca` as single long lines,
   because the backslash line continuations were lost. Docker reads them the
   same way and the image was built and tested as committed; Gizem decided to
   leave the formatting for the code review.
2. **Release notes rejected.** On the first deploy (2026-12-10) the AI sent
   release notes in a shape VibeHub did not accept ("invalid request body"); the
   deploy was then made without release notes.
3. **Tests started without checking the database.** In the final review the AI
   ran Pytest before checking that Docker Desktop, and with it the isolated test
   database, was running; the run ended with 170 connection errors. After
   starting Docker Desktop and the test database container, all 215 tests
   passed. The code was not the cause.
