"""Test fixtures.

Tests need an isolated PostgreSQL database given in TEST_DATABASE_URL. The
schema is dropped and rebuilt from the migrations, so the URL must point to a
throwaway database (see README "Run the tests"). It is never read from
DATABASE_URL, and a URL equal to DATABASE_URL is refused.
"""

from __future__ import annotations

import os

import pytest
from flask_migrate import upgrade
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from tracker import create_app
from tracker.config import normalize_database_url
from tracker.extensions import db

SECRET_FOR_TESTS = "test-secret-key-not-used-in-production"  # pragma: allowlist secret


def _test_database_uri() -> str:
    raw = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not raw:
        pytest.exit("TEST_DATABASE_URL is not set. See README: Run the tests.", returncode=2)
    if raw == os.environ.get("DATABASE_URL", "").strip():
        pytest.exit("TEST_DATABASE_URL must not equal DATABASE_URL.", returncode=2)
    uri = normalize_database_url(raw)
    if "test" not in (make_url(uri).database or ""):
        pytest.exit("The test database name must contain 'test'.", returncode=2)
    return uri


TEST_DATABASE_URI = _test_database_uri()


def reset_schema(uri: str = TEST_DATABASE_URI) -> None:
    """Drop everything in the test database (only ever the test database)."""
    engine = create_engine(uri)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()


def make_app(**overrides):
    config = {
        "TESTING": True,
        "SECRET_KEY": SECRET_FOR_TESTS,
        "SQLALCHEMY_DATABASE_URI": TEST_DATABASE_URI,
        "DATABASE_CONFIGURED": True,
        "MISSING_SETTINGS": [],
        "WRITE_ENABLED": True,
        "WTF_CSRF_ENABLED": False,
        "SESSION_COOKIE_SECURE": False,
    }
    config.update(overrides)
    return create_app(config)


@pytest.fixture(scope="session")
def migrated_database():
    """Fresh schema built by the real migrations, once per test session."""
    reset_schema()
    app = make_app()
    with app.app_context():
        upgrade()
        db.engine.dispose()
    return TEST_DATABASE_URI


@pytest.fixture
def app(migrated_database):
    app = make_app()
    with app.app_context():
        yield app
        db.session.remove()
        # Empty every table between tests; the schema stays.
        tables = ", ".join(t.name for t in db.metadata.sorted_tables)
        with db.engine.begin() as connection:
            connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_project(app):
    from tracker.projects.services import create_project

    def factory(name="Demo project", description=None):
        return create_project(name, description)

    return factory


@pytest.fixture
def make_epic(app, make_project):
    from tracker.epics.services import create_epic

    def factory(project=None, title="Login", priority="high"):
        project = project or make_project()
        return create_epic(project.id, title, None, priority)

    return factory
