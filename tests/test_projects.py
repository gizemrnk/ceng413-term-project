import pytest

from tests.conftest import make_app
from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.models import Project
from tracker.projects import services


def test_create_project_trims_input(app):
    project = services.create_project("  Alpha  ", "  First project  ")
    assert project.name == "Alpha"
    assert project.description == "First project"
    assert project.is_archived is False


def test_project_names_are_unique_ignoring_case(app):
    services.create_project("Alpha")
    with pytest.raises(ServiceError, match="already exists"):
        services.create_project("alpha")


def test_project_name_is_required(app):
    with pytest.raises(ServiceError):
        services.create_project("   ")


def test_update_project(app):
    project = services.create_project("Alpha")
    services.update_project(project.id, "Beta", "")
    assert db.session.get(Project, project.id).name == "Beta"
    assert db.session.get(Project, project.id).description is None


def test_update_rejects_duplicate_and_empty_names(app):
    services.create_project("Alpha")
    beta = services.create_project("Beta")
    with pytest.raises(ServiceError):
        services.update_project(beta.id, "ALPHA")
    with pytest.raises(ServiceError):
        services.update_project(beta.id, "")
    # Keeping its own name is fine.
    services.update_project(beta.id, "Beta", "changed")


def test_archive_and_restore(app):
    project = services.create_project("Alpha")
    services.archive_project(project.id)
    assert services.get_project(project.id).is_archived
    assert services.list_projects() == []
    assert [p.name for p in services.list_projects(include_archived=True)] == ["Alpha"]
    with pytest.raises(ServiceError, match="read-only"):
        services.update_project(project.id, "New name")
    services.restore_project(project.id)
    assert not services.get_project(project.id).is_archived


def test_get_unknown_project(app):
    with pytest.raises(NotFoundError):
        services.get_project(999)


def test_project_pages(client):
    assert client.get("/projects").status_code == 200
    assert b"No projects" in client.get("/projects").data

    response = client.post("/projects/new", data={"name": "Web shop", "description": "Demo"})
    assert response.status_code == 302
    listing = client.get("/projects")
    assert b"Web shop" in listing.data

    project = db.session.query(Project).one()
    assert client.get(f"/projects/{project.id}/edit").status_code == 200
    response = client.post(f"/projects/{project.id}/edit", data={"name": "Web store"})
    assert response.status_code == 302
    db.session.expire_all()
    assert db.session.get(Project, project.id).name == "Web store"

    assert client.post(f"/projects/{project.id}/archive").status_code == 302
    assert b"archived." in client.get("/projects").data  # flash message
    assert b"Web store" not in client.get("/projects").data
    archived = client.get("/projects?archived=1")
    assert b"Web store" in archived.data and b"Restore" in archived.data
    assert client.post(f"/projects/{project.id}/restore").status_code == 302
    db.session.expire_all()
    assert not db.session.get(Project, project.id).is_archived


def test_project_form_shows_errors(client, make_project):
    make_project("Taken")
    response = client.post("/projects/new", data={"name": "taken"})
    assert response.status_code == 200
    assert b"already exists" in response.data
    response = client.post("/projects/new", data={"name": ""})
    assert response.status_code == 200
    assert b"is-invalid" in response.data


def test_edit_archived_project_shows_error(client, make_project):
    project = make_project("Old")
    services.archive_project(project.id)
    response = client.post(f"/projects/{project.id}/edit", data={"name": "New"})
    assert b"read-only" in response.data


def test_unknown_project_is_404(client):
    assert client.get("/projects/999/edit").status_code == 404


def test_csrf_token_is_required_when_enabled(migrated_database):
    app = make_app(WTF_CSRF_ENABLED=True)
    client = app.test_client()
    response = client.post("/projects/new", data={"name": "No token"})
    assert response.status_code == 400
    with app.app_context():
        assert db.session.query(Project).count() == 0


def test_csrf_token_flow_succeeds(migrated_database):
    app = make_app(WTF_CSRF_ENABLED=True)
    client = app.test_client()
    page = client.get("/projects/new").get_data(as_text=True)
    marker = 'name="csrf_token" type="hidden" value="'
    token = page.split(marker, 1)[1].split('"', 1)[0]
    response = client.post("/projects/new", data={"name": "With token", "csrf_token": token})
    assert response.status_code == 302
    with app.app_context():
        project = db.session.query(Project).filter_by(name="With token").one()
        db.session.delete(project)
        db.session.commit()
