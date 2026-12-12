# CENG413 Term Project

Requirements, Sprints and Tests Tracker: a web application where a Manager/PM,
a Business Analyst and a QA Analyst share one picture of a project, with
traceability from **epic → requirement → test case → step → result**.
Published on VibeHub.

- **Live application:** https://220212012.okan-uni.atptech.services
- **VibeHub Market page:** https://vibehub-okan-university.atptech.services/market/736bb14d-94e5-4149-ab94-7e645c0b0f5e

The live application has no login: every visitor can view and change the data,
so use demo data only.

| Read next | What it covers |
|---|---|
| [AGENTS.md](AGENTS.md) | Entry point for team members and their AI tools: rules and where things live |
| [PRODUCT.md](PRODUCT.md) | Product goal, roles, feature blocks and release scope |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Application structure and request flow |
| [docs/DATABASE.md](docs/DATABASE.md) | Tables, relationships and migration rules |
| [docs/FEATURES.md](docs/FEATURES.md) | One line per feature: status and owner path |
| [AI_USAGE_LOG.md](AI_USAGE_LOG.md) | How AI tools were used, reviewed changes and mistakes found |

## Technology

Python 3.12, Flask, SQLAlchemy 2.0, Flask-Migrate (Alembic), Flask-WTF (CSRF),
PostgreSQL 16, Gunicorn, server-rendered HTML with self-hosted Bootstrap 5.3.9
(no CDNs) and a small amount of plain JavaScript.

## Configuration

All configuration comes from environment variables. Nothing secret is stored in
the code, the Dockerfile or the repository. `.env.example` lists every setting.

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | yes | PostgreSQL URL. On VibeHub it is injected by the linked PostgreSQL component. |
| `SECRET_KEY` | yes | Signs sessions and CSRF tokens. On VibeHub: a **secret** environment variable. |
| `PORT` | no (8080) | HTTP port Gunicorn listens on. |
| `LOG_LEVEL` | no (INFO) | Python and Gunicorn log level. |
| `WEB_CONCURRENCY`, `GUNICORN_THREADS` | no (2, 4) | Gunicorn workers and threads per worker. |
| `GUNICORN_GRACEFUL_TIMEOUT` | no (20) | Seconds in-flight requests get after SIGTERM. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_CONNECT_TIMEOUT` | no (5, 5, 5) | Database connection pool. |
| `MIGRATION_MAX_ATTEMPTS`, `MIGRATION_RETRY_DELAY` | no (5, 3) | Start-up migration retries. |
| `SESSION_COOKIE_SECURE` | no (true) | Set `false` only for local plain-HTTP testing. |
| `TEST_DATABASE_URL` | tests only | Isolated test database; its name must contain `test`. |

If `DATABASE_URL` or `SECRET_KEY` is missing, the app still starts: `/healthz`
returns 200, `/readyz` returns 503 and names the missing settings (never values),
and every create/edit action is refused with a 503 page. CSRF protection is never
disabled and there is no fallback secret.

## Local setup (Windows PowerShell)

Prerequisites: Python 3.12 (`py -3.12 --version`), Docker Desktop running, Git.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements-dev.txt
```

Start an isolated local PostgreSQL container (bound to localhost only, no
password, used for development and tests, never for production):

```powershell
docker run -d --name ceng413-tracker-testdb -e POSTGRES_USER=tracker_test -e POSTGRES_DB=tracker_test -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:55432:5432 postgres:16-alpine
docker exec ceng413-tracker-testdb psql -U tracker_test -d tracker_test -c "CREATE DATABASE tracker_dev"
```

## Run locally

```powershell
$env:DATABASE_URL = "postgresql://tracker_test@127.0.0.1:55432/tracker_dev"
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:SESSION_COOKIE_SECURE = "false"
flask --app wsgi db upgrade
flask --app wsgi run --port 8080
```

Open http://127.0.0.1:8080. Check the probes:

```powershell
curl.exe -i http://127.0.0.1:8080/healthz
curl.exe -i http://127.0.0.1:8080/readyz
```

Gunicorn (as in production) can be tested with the Docker image:

```powershell
docker build -t ceng413-tracker:local .
```

## Run the tests

Tests drop and rebuild the schema of the database in `TEST_DATABASE_URL`, so it
must be the throwaway test database, never the deployed one. The suite refuses
to run if the URL equals `DATABASE_URL` or the database name lacks `test`.

```powershell
$env:TEST_DATABASE_URL = "postgresql://tracker_test@127.0.0.1:55432/tracker_test"
ruff check .
ruff format --check .
pytest --cov
bandit -c pyproject.toml -r tracker migrations wsgi.py gunicorn.conf.py
pip-audit -r requirements.txt --require-hashes --strict
git ls-files -z | xargs -0 detect-secrets-hook --baseline .secrets.baseline
```

The last command needs Git Bash (or run `detect-secrets-hook --baseline .secrets.baseline <files>`).
If `pip-audit` fails with a TLS certificate error on a network that inspects
HTTPS traffic, run it through the operating system's certificate store:

```powershell
python -c "from pip._vendor import truststore; truststore.inject_into_ssl(); import sys; from pip_audit._cli import audit; sys.argv=['pip-audit','-r','requirements.txt','--require-hashes','--strict']; audit()"
```

The same checks run in GitHub Actions on every push and pull request
(`.github/workflows/ci.yml`), plus a Docker build and smoke test. Coverage below
80% fails the build.

## Dependencies

Direct dependencies are listed in `requirements.in` / `requirements-dev.in`.
The lock files `requirements.txt` / `requirements-dev.txt` pin every package
with hashes. To add or upgrade a package, edit the `.in` file and recompile
both lock files in the same change:

```powershell
pip-compile --generate-hashes --allow-unsafe --strip-extras -o requirements.txt requirements.in
pip-compile --generate-hashes --allow-unsafe --strip-extras -o requirements-dev.txt requirements-dev.in
```

## Database migrations

The schema is managed only by migrations in `migrations/versions/`. After
changing a model:

```powershell
flask --app wsgi db migrate -m "describe the change"
```

Review the generated file by hand, then run `flask --app wsgi db upgrade` and
`flask --app wsgi db check`. Rules (details in [docs/DATABASE.md](docs/DATABASE.md)):
additive changes only, no `drop`/`truncate`/data reset, and migrations are
never edited after they are merged.

In the container, `python -m tracker.boot` applies pending migrations at
start-up under a PostgreSQL advisory lock, then starts Gunicorn.

## Deploy to VibeHub

The service `app-220212012-web` (project `220212012`) builds the `main` branch
of this repository with the root `Dockerfile` and listens on port 8080.

1. One-time setup in VibeHub: PostgreSQL component linked to the service (provides
   `DATABASE_URL`), and a secret environment variable `SECRET_KEY`.
2. Run all checks above and merge to `main` after review. Each commit and push
   needs the team's explicit approval.
3. Trigger the build in VibeHub (or with the VibeHub MCP tools), wait for it to
   finish and read the build logs. Every `FINDING:` line from the security
   scanners must be fixed (or explicitly deferred) before deploying.
4. Deploy after approval, then check `/healthz` and `/readyz` on the service URL.

The service is published at https://220212012.okan-uni.atptech.services
(public web route `/*`, no login). Its Market page is
https://vibehub-okan-university.atptech.services/market/736bb14d-94e5-4149-ab94-7e645c0b0f5e.

Container details: multi-stage image on a digest-pinned `python:3.12-slim-bookworm`,
non-root user `65532`, `EXPOSE 8080`, Docker `HEALTHCHECK` on `/healthz`,
Gunicorn with a 20-second graceful shutdown on SIGTERM. CPU/memory limits are
set in the VibeHub service settings; Gunicorn defaults (2 workers × 4 threads)
are sized for small limits and can be tuned with the variables above.

## AI use

AI assistants are allowed in this course. Every AI-assisted change is reviewed
by a team member and passes the same CI checks. See [AI_USAGE_LOG.md](AI_USAGE_LOG.md).
