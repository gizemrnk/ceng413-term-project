# Architecture

## Overview

One stateless Flask service (`app-220212012-web` on VibeHub), server-rendered
with Jinja2 templates and Bootstrap served from `tracker/static/vendor/`.
PostgreSQL (VibeHub component, `DATABASE_URL`) holds all data. Gunicorn runs
the app in the container.

```
Browser ──HTTP──> Gunicorn (gthread) ──> Flask app (tracker/)
                                            │ routes → services → models
                                            └─> PostgreSQL (DATABASE_URL)
```

## Layers

| Layer | Where | Responsibility |
|---|---|---|
| Routes | `tracker/<module>/routes.py` | HTTP only: read the form, call a service, render or redirect |
| Services | `tracker/<module>/services.py` | Business rules and queries; raise `ServiceError` with a user-safe message |
| Forms | `tracker/<module>/forms.py` | Flask-WTF forms (CSRF, field validation) |
| Models | `tracker/models/` | SQLAlchemy 2.0 tables and relationships |
| Templates | `tracker/templates/` | `base.html` layout, `partials/` (sidebar, macros), one folder per module |

Routes never query the database directly, so rules are tested once in the
services and reused by later modules.

## Request flow and guards

1. `health` blueprint is registered first; `/healthz` and `/readyz` are exempt
   from CSRF and from the write guard (and must stay outside future login).
2. `tracker/guards.py` (before CSRF): if `DATABASE_URL` is missing only the
   dashboard and probes answer; if `DATABASE_URL` or `SECRET_KEY` is missing,
   every POST/PUT/PATCH/DELETE and every form page returns 503. CSRF is never
   disabled and no fallback secret exists.
3. Flask-WTF `CSRFProtect` checks every form submission.
4. Error handlers (`tracker/errors.py`): 404, 400 (CSRF), 503 (database
   unreachable), 500. Messages never contain connection details.

## Start-up and shutdown

- `python -m tracker.boot` (Docker `CMD`): runs `flask db upgrade` with retries,
  then `exec`s Gunicorn so Gunicorn receives SIGTERM directly. Without
  `DATABASE_URL` it skips migrations and starts anyway (readiness reports 503).
- Migrations hold a PostgreSQL advisory lock (`migrations/env.py`), so replicas
  starting together apply them once.
- `gunicorn.conf.py`: binds `0.0.0.0:$PORT` (8080), 2 workers × 4 threads by
  default, `graceful_timeout = 20` seconds after SIGTERM, logs to stdout.
- The DB pool uses `pool_pre_ping`, so connections are re-established after a
  database restart.

## Configuration

`tracker/config.py` builds the Flask config from environment variables only
(see README "Configuration"). `MISSING_SETTINGS`, `DATABASE_CONFIGURED` and
`WRITE_ENABLED` drive the guards and the warning banner.

## UI

- `base.html`: responsive shell; sidebar is an off-canvas menu below 992 px.
- `partials/_sidebar.html` reads `NAV_ITEMS` from `tracker/ui.py`; modules
  without an endpoint show as "Soon".
- `partials/_macros.html`: `icon`, `priority_badge`, `status_badge`,
  `result_badge` (passed / failed / not run), `requirement_status_badge`
  (no tests / waiting / failed / verified), `field`, `empty_state`. Reuse them
  for a consistent look.
- `static/js/app.js`: archive confirmation, epic filtering by project on the
  requirement form and the sprint board refresh (`data-auto-refresh`). Every
  page also works without JavaScript.

## Sprint board

`tracker/sprints/board.py` holds pure functions (no database access):
`build_board(requirements, status_of)` groups a sprint's requirements into the
columns `no_tests`, `waiting`, `failed`, `verified`, and `board_summary()` counts
them. The default `status_of` (`planning_status`) only knows whether non-archived
tests are linked (`Requirement.active_test_cases`). `sprints.board_view` passes
the derived status from the Test Execution module
(`test_runs.services.requirement_statuses`) as `status_of` on every request, so
the board is always live. The board page reloads itself every 15 seconds while
the tab is visible (`data-auto-refresh` in `static/js/app.js`).

## Test execution and live status

`tracker/test_runs/` (FR-18 to 24):

- `status.py`: the two pure rules `derive_test_case_status` and
  `derive_requirement_status` (PRODUCT.md "Status rules"); no database access.
- `services.py`: starting runs, recording step results, completing runs, history
  and the read side `latest_runs`, `case_statuses`, `requirement_statuses`.
- `traceability.py` / `trace_routes.py`: the read-only tree epic → requirement →
  test case → step → latest result (`/traceability`).

Statuses are never stored. The **latest run** of a test case is the run with the
highest id, completed or in progress, so a step result counts the moment it is
saved. Starting a re-test therefore sets the test case to "not run" and the
requirement back to "waiting for tests" until the new results are in. A test case
has at most one run in progress; completed runs are read-only history. The
status queries load all latest runs of a page in one query (no query per row).
The requirement, epic, sprint, test case and dashboard pages and the sprint board
all call `requirement_statuses` / `case_statuses`, so they always agree.

## Test cases and steps

`tracker/test_cases/services.py` holds the rules (FR-09 to 13). Steps are
always numbered 1..n: deleting a step renumbers the rest, and moving a step
swaps the positions of two steps in one transaction, which works because the
`(test_case_id, position)` unique constraint is checked at commit time
(`DEFERRABLE INITIALLY DEFERRED`). Test cases are archived, never deleted, since
test runs point at them. `Requirement.active_test_cases` leaves archived test
cases out; the requirement pages and the sprint board count only those. The
Test Execution module copies the step text into `step_results` at run time, so
editing or deleting a step later does not change recorded results.

## Adding a module (checklist)

1. Create `tracker/<module>/` with `routes.py`, `services.py`, `forms.py`, `__init__.py`.
2. Register the blueprint in `tracker/__init__.py` (after the health blueprint).
3. Add templates under `tracker/templates/<module>/` extending `base.html`.
4. Enable the sidebar item in `tracker/ui.py`.
5. Schema change? New migration (docs/DATABASE.md).
6. Tests in `tests/`, update docs/FEATURES.md and AI_USAGE_LOG.md.

## Repository layout

```
tracker/            application package (models, modules, templates, static)
migrations/         Alembic environment and versioned migrations
tests/              pytest suite (needs TEST_DATABASE_URL)
docs/               architecture, database and feature maps
.github/workflows/  CI pipeline
Dockerfile, .dockerignore, gunicorn.conf.py, wsgi.py
requirements*.in / requirements*.txt (hash-pinned lock files)
```
