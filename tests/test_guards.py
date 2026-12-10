"""Missing SECRET_KEY or DATABASE_URL must block data changes, never weaken CSRF."""

import pytest

from tests.conftest import make_app
from tracker.config import UNCONFIGURED_DATABASE_URI
from tracker.extensions import db
from tracker.models import Project


@pytest.fixture
def unconfigured_secret_client(app):
    """App whose SECRET_KEY is missing, sharing the test database."""
    broken = make_app(
        SECRET_KEY=None, MISSING_SETTINGS=["SECRET_KEY"], WRITE_ENABLED=False, WTF_CSRF_ENABLED=True
    )
    return broken.test_client()


def test_post_is_refused_without_secret_key(unconfigured_secret_client, app):
    response = unconfigured_secret_client.post("/projects/new", data={"name": "Sneaky"})
    assert response.status_code == 503
    assert db.session.query(Project).count() == 0


@pytest.mark.parametrize(
    "path",
    [
        "/projects/new",
        "/requirements/new",
        "/epics/new",
        "/projects/1/edit",
        "/epics/1/edit",
        "/sprints/new",
        "/sprints/1/edit",
    ],
)
def test_form_pages_are_refused_without_secret_key(unconfigured_secret_client, path):
    response = unconfigured_secret_client.get(path)
    assert response.status_code == 503
    assert b"not fully configured" in response.data


def test_read_pages_still_work_without_secret_key(unconfigured_secret_client, make_project):
    make_project("Visible")
    response = unconfigured_secret_client.get("/projects")
    assert response.status_code == 200
    assert b"Visible" in response.data
    assert b"Configuration incomplete" in response.data
    # No edit or archive controls are rendered.
    assert b"New project" not in response.data
    assert b"Archive" not in response.data


def test_unknown_write_routes_are_refused_too(unconfigured_secret_client):
    response = unconfigured_secret_client.delete("/projects")
    assert response.status_code == 503


def test_without_database_url_only_dashboard_and_health_work():
    app = make_app(
        SQLALCHEMY_DATABASE_URI=UNCONFIGURED_DATABASE_URI,
        DATABASE_CONFIGURED=False,
        MISSING_SETTINGS=["DATABASE_URL"],
        WRITE_ENABLED=False,
    )
    client = app.test_client()
    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert b"Database unavailable" in dashboard.data
    assert client.get("/projects").status_code == 503
    assert client.get("/requirements").status_code == 503
    assert client.get("/healthz").status_code == 200
