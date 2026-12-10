import pytest

from tracker.epics import services
from tracker.errors import ServiceError
from tracker.models import Epic
from tracker.projects.services import archive_project


def test_epic_keys_are_sequential_per_project(app, make_project):
    alpha = make_project("Alpha")
    beta = make_project("Beta")
    assert services.create_epic(alpha.id, "One").key == "EP-1"
    assert services.create_epic(alpha.id, "Two").key == "EP-2"
    assert services.create_epic(beta.id, "Other").key == "EP-1"


def test_epic_validation(app, make_project):
    project = make_project()
    with pytest.raises(ServiceError):
        services.create_epic(project.id, "  ")
    with pytest.raises(ServiceError):
        services.create_epic(project.id, "Title", priority="urgent")
    archive_project(project.id)
    with pytest.raises(ServiceError, match="archived"):
        services.create_epic(project.id, "Title")


def test_selectable_epics_skip_archived_projects(app, make_project):
    alpha = make_project("Alpha")
    beta = make_project("Beta")
    services.create_epic(alpha.id, "A1")
    services.create_epic(beta.id, "B1")
    archive_project(beta.id)
    assert [e.title for e in services.list_selectable_epics()] == ["A1"]
    assert services.list_selectable_epics(beta.id) == []


def test_create_epic_page_redirects_to_requirement_form(client, make_project):
    project = make_project()
    page = client.get(f"/epics/new?project_id={project.id}")
    assert page.status_code == 200
    response = client.post(
        "/epics/new",
        data={"project_id": project.id, "title": "Checkout", "priority": "critical"},
    )
    assert response.status_code == 302
    epic = Epic.query.one()
    assert f"epic_id={epic.id}" in response.headers["Location"]
    assert epic.priority == "critical"


def test_create_epic_page_without_projects(client):
    response = client.get("/epics/new")
    assert b"No active project" in response.data


def test_create_epic_page_shows_service_errors(client, make_project):
    project = make_project()
    archive_project(project.id)
    other = make_project("Active")
    response = client.post(
        "/epics/new", data={"project_id": other.id, "title": "   ", "priority": "low"}
    )
    assert response.status_code == 200
    assert b"is-invalid" in response.data
