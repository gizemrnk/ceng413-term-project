"""Migration safety: fresh install, idempotency, no model drift, concurrent start-up."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from flask_migrate import upgrade
from sqlalchemy import create_engine, text

from tests.conftest import TEST_DATABASE_URI, make_app, reset_schema
from tracker.extensions import db

ROOT = Path(__file__).resolve().parent.parent


def _alembic_versions(uri):
    engine = create_engine(uri)
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT version_num FROM alembic_version")).all()
    engine.dispose()
    return [row[0] for row in rows]


def test_models_match_migrations(migrated_database):
    app = make_app()
    with app.app_context():
        with db.engine.connect() as connection:
            context = MigrationContext.configure(connection, opts={"compare_type": True})
            assert compare_metadata(context, db.metadata) == []
        db.engine.dispose()


def test_upgrade_twice_is_a_no_op(migrated_database):
    app = make_app()
    with app.app_context():
        upgrade()
        upgrade()
        db.engine.dispose()
    assert _alembic_versions(migrated_database) == ["0001"]


def test_concurrent_upgrades_apply_schema_once(migrated_database):
    """Two processes (like two replicas) run `flask db upgrade` at the same time."""
    reset_schema()
    env = {
        **os.environ,
        "DATABASE_URL": TEST_DATABASE_URI,
        "SECRET_KEY": "x",  # pragma: allowlist secret
    }
    command = [sys.executable, "-m", "flask", "--app", "wsgi", "db", "upgrade"]
    processes = [
        subprocess.Popen(  # noqa: S603 - fixed command, test only
            command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        for _ in range(2)
    ]
    outputs = [p.communicate(timeout=120)[0].decode(errors="replace") for p in processes]
    assert [p.returncode for p in processes] == [0, 0], outputs
    # Exactly one process ran the migration; the other found it already applied.
    assert sum("Running upgrade" in output for output in outputs) == 1, outputs
    assert _alembic_versions(TEST_DATABASE_URI) == ["0001"]


def test_downgrade_of_initial_schema_is_refused(migrated_database):
    from flask_migrate import downgrade

    app = make_app()
    with app.app_context():
        # Flask-Migrate logs the RuntimeError from the migration and exits.
        with pytest.raises(SystemExit):
            downgrade(revision="base")
        db.engine.dispose()
    assert _alembic_versions(migrated_database) == ["0001"]
