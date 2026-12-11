# AGENTS.md: start here

Entry point for every team member and every AI coding tool working on this
repository. Read this file first, then the maps below. Keep them in sync with
the code **in the same change** (a feature row, a table, a rule).

## Read order

1. [PRODUCT.md](PRODUCT.md): what we build, roles, scope per release.
2. [docs/FEATURES.md](docs/FEATURES.md): one line per feature, status and owner path.
3. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): layers, request flow, how to add a module.
4. [docs/DATABASE.md](docs/DATABASE.md): tables, relationships, migration rules.
5. [README.md](README.md): setup, configuration, tests, deployment.

## Team and module ownership (sequential development)

| Order | Scope | Code |
|---|---|---|
| 1 | Foundation, database design and all migrations, Docker, CI/CD, Projects, Requirements, minimal epic create/select | everything that exists in the first release |
| 2 | Complete Epic module (FR-04), Sprint (FR-14 to 17), sprint board infrastructure | extend `tracker/epics/`, `tracker/sprints/` |
| 3 | Test Case (FR-09 to 13), linked tests on the requirement page (FR-08) | `tracker/test_cases/` |
| 4 | Test Execution and Live Status (FR-18 to 24), done | `tracker/test_runs/` |

The database already contains every table for all modules. Later modules add
routes, services, forms and templates; they change the schema only with a new
migration.

## Rules (course and platform)

- Stack: Python 3.12, Flask, SQLAlchemy 2.0, Flask-Migrate, PostgreSQL, Gunicorn,
  server-rendered HTML, self-hosted Bootstrap. No CDNs, no SPA frameworks.
- UI text, code, comments and docs in English.
- Configuration only from environment variables. Never commit secrets, `.env*`
  files (except `.env.example`) or `.vibehub/`. Never print secret values in logs,
  pages or chat.
- Stateless app: persistent data only in PostgreSQL, nothing on the container disk.
- `/healthz` and `/readyz` stay registered first and must never require login.
- Schema changes only through reviewed, additive migrations. Never edit a merged
  migration, never drop or reset data. See docs/DATABASE.md.
- Pinned dependencies: edit `requirements*.in`, recompile the hashed lock files.
- Every change keeps CI green: Ruff, Pytest (coverage ≥ 80%), Bandit,
  pip-audit, detect-secrets, Docker build.
- Tests use only the isolated database in `TEST_DATABASE_URL`.
- Commits, pushes, VibeHub builds and deploys need the team's explicit approval.
  Stage reviewed files by name; never `git add .`.
- Log AI-assisted work in [AI_USAGE_LOG.md](AI_USAGE_LOG.md): tool, task,
  what a human reviewed or changed, and real mistakes found.

## Conventions for new modules

- One package per module: `routes.py` (HTTP only), `services.py` (rules and
  queries, raises `ServiceError`), `forms.py` (Flask-WTF), templates in
  `tracker/templates/<module>/`.
- Views that show or submit forms use `@write_required` (tracker/guards.py).
- Readable keys come from `tracker.keys.next_key(project_id, kind)`.
- Reuse the macros in `tracker/templates/partials/_macros.html`
  (`priority_badge`, `status_badge`, `field`, `empty_state`).
- Turn the sidebar entry on by setting its `endpoint` in `tracker/ui.py`.
- Statuses (test, requirement, sprint) are **derived** from the latest test runs
  when read, not stored. The rules are pure, unit-tested functions in
  `tracker/test_runs/status.py`; pages get statuses from
  `tracker.test_runs.services.requirement_statuses` / `case_statuses` instead of
  recomputing them.

## Future login (optional feature, not in this release)

Use the VibeHub login proxy (`vibehub-app-auth`), not a hand-written OAuth flow.
Enable it only when `VK_AUTH_URL` and `VK_AUTH_PATH` are set, so the app keeps
working without it; key users on the proxy's `user_key`. Health probes stay
outside authentication.
