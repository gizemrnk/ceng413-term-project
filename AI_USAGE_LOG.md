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
