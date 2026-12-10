"""Container start-up: apply pending migrations, then replace this process with Gunicorn.

Run as ``python -m tracker.boot`` (the Dockerfile CMD).

* DATABASE_URL missing: migrations are skipped and the app still starts, so
  /readyz can report the problem (503) instead of the pod crash-looping.
* Database unreachable: migrations are retried; if they still fail the process
  exits with an error and the platform restarts the container.
* Several replicas starting together are safe: migrations/env.py holds a
  PostgreSQL advisory lock while upgrading.
"""

from __future__ import annotations

import logging
import os
import sys
import time

log = logging.getLogger("tracker.boot")

GUNICORN_ARGS = ["gunicorn", "--config", "gunicorn.conf.py", "wsgi:app"]


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def run_migrations(app, upgrade, attempts: int, delay: float, sleep=time.sleep) -> bool:
    """Apply migrations with retries. Returns True on success."""
    if not app.config.get("DATABASE_CONFIGURED"):
        log.warning("DATABASE_URL is not set: skipping migrations.")
        return True
    for attempt in range(1, attempts + 1):
        try:
            with app.app_context():
                upgrade()
            log.info("Database schema is up to date.")
            return True
        except Exception as error:  # noqa: BLE001 - any failure is retried and logged
            # Log the error type only: messages can contain connection details.
            log.warning(
                "Migration attempt %d/%d failed (%s).", attempt, attempts, type(error).__name__
            )
            if attempt < attempts:
                sleep(delay)
    return False


def main() -> None:
    from flask_migrate import upgrade

    from tracker import create_app

    app = create_app()
    ok = run_migrations(
        app,
        upgrade,
        attempts=_int_env("MIGRATION_MAX_ATTEMPTS", 5),
        delay=_int_env("MIGRATION_RETRY_DELAY", 3),
    )
    if not ok:
        log.error("Migrations failed; exiting so the platform restarts the container.")
        sys.exit(1)
    # Replace this process with Gunicorn so it receives SIGTERM directly.
    # Fixed argument list and no shell, so no user input reaches the command.
    os.execvp(GUNICORN_ARGS[0], GUNICORN_ARGS)  # nosec B606


if __name__ == "__main__":  # pragma: no cover
    main()
