import pytest

from tracker.epics import services
from tracker.epics.services import EpicFilter, priority_rank
from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.models import Epic
from tracker.projects.services import archive_project, restore_project
from tracker.requirements.services import create_requirement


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


def test_priority_rank_orders_most_important_first():
    assert [priority_rank(p) for p in ("critical", "high", "medium", "low")] == [0, 1, 2, 3]
    assert priority_rank("unknown") == 4


def test_list_epics_sorted_by_priority_and_filtered(app, make_project):
    alpha = make_project("Alpha")
    beta = make_project("Beta")
    services.create_epic(alpha.id, "Low one", priority="low")
    services.create_epic(alpha.id, "Critical one", priority="critical")
    services.create_epic(alpha.id, "High one", priority="high")
    services.create_epic(beta.id, "Beta epic", priority="medium")

    def titles(**kwargs):
        return [e.title for e in services.list_epics(EpicFilter(**kwargs))]

    assert titles() == ["Critical one", "High one", "Low one", "Beta epic"]
    assert titles(project_id=beta.id) == ["Beta epic"]
    assert titles(priority="high") == ["High one"]

    archive_project(beta.id)
    assert "Beta epic" not in titles()


def test_update_epic(app, make_epic):
    epic = make_epic(title="Login", priority="low")
    services.update_epic(epic.id, "  Sign in  ", "  New text ", "critical")
    db.session.expire_all()
    updated = services.get_epic(epic.id)
    assert (updated.title, updated.description, updated.priority) == (
        "Sign in",
        "New text",
        "critical",
    )
    assert updated.key == "EP-1"
    with pytest.raises(ServiceError):
        services.update_epic(epic.id, " ", None, "low")
    with pytest.raises(ServiceError):
        services.update_epic(epic.id, "Title", None, "urgent")


def test_set_priority(app, make_epic):
    epic = make_epic(priority="low")
    services.set_priority(epic.id, "high")
    db.session.expire_all()
    assert services.get_epic(epic.id).priority == "high"
    with pytest.raises(ServiceError):
        services.set_priority(epic.id, "urgent")


def test_archive_and_restore_epic(app, make_epic):
    epic = make_epic()
    requirement = create_requirement(epic.project_id, epic.id, "Stays")
    services.archive_epic(epic.id)
    services.archive_epic(epic.id)  # archiving twice is harmless
    db.session.expire_all()
    archived = services.get_epic(epic.id)
    assert archived.is_archived
    # Hidden from forms and default lists, requirements are kept.
    assert services.list_selectable_epics() == []
    assert services.list_epics() == []
    assert [e.id for e in services.list_epics(EpicFilter(include_archived=True))] == [epic.id]
    assert archived.requirements[0].id == requirement.id
    # Archived epics are read-only.
    with pytest.raises(ServiceError, match="Restore"):
        services.update_epic(epic.id, "New", None, "low")
    with pytest.raises(ServiceError):
        services.set_priority(epic.id, "low")

    services.restore_epic(epic.id)
    services.restore_epic(epic.id)  # restoring twice is harmless
    db.session.expire_all()
    assert not services.get_epic(epic.id).is_archived


def test_epics_of_archived_project_are_read_only(app, make_epic):
    epic = make_epic()
    archive_project(epic.project_id)
    with pytest.raises(ServiceError, match="read-only"):
        services.update_epic(epic.id, "Title", None, "low")
    with pytest.raises(ServiceError, match="read-only"):
        services.archive_epic(epic.id)
    restore_project(epic.project_id)
    services.archive_epic(epic.id)
    archive_project(epic.project_id)
    with pytest.raises(ServiceError, match="Restore the project"):
        services.restore_epic(epic.id)


def test_active_requirements_skip_archived(app, make_epic):
    epic = make_epic()
    kept = create_requirement(epic.project_id, epic.id, "Kept")
    hidden = create_requirement(epic.project_id, epic.id, "Hidden")
    hidden.archived_at = db.func.now()
    db.session.commit()
    db.session.expire_all()
    assert [r.id for r in services.active_requirements(services.get_epic(epic.id))] == [kept.id]


def test_get_unknown_epic(app):
    with pytest.raises(NotFoundError):
        services.get_epic(999)


# --- pages -----------------------------------------------------------------


def test_create_epic_page_continues_to_requirement_form(client, make_project):
    project = make_project()
    page = client.get(f"/epics/new?project_id={project.id}&next=requirement")
    assert page.status_code == 200
    assert b'value="requirement"' in page.data
    response = client.post(
        "/epics/new",
        data={
            "project_id": project.id,
            "title": "Checkout",
            "priority": "critical",
            "next": "requirement",
        },
    )
    assert response.status_code == 302
    epic = Epic.query.one()
    assert "/requirements/new" in response.headers["Location"]
    assert f"epic_id={epic.id}" in response.headers["Location"]
    assert epic.priority == "critical"


def test_create_epic_page_opens_epic_detail(client, make_project):
    project = make_project()
    response = client.post(
        "/epics/new", data={"project_id": project.id, "title": "Search", "priority": "low"}
    )
    epic = Epic.query.one()
    assert response.headers["Location"].endswith(f"/epics/{epic.id}")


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


def test_epic_list_page(client, make_project, make_epic):
    assert b"No epics yet" in client.get("/epics").data
    project = make_project("Shop")
    make_epic(project, "Payments", "critical")
    page = client.get("/epics")
    assert page.status_code == 200
    assert b"Payments" in page.data and b"EP-1" in page.data
    assert b"No matching epics" in client.get(f"/epics?project={project.id}&priority=low").data
    # Invalid filter values are ignored instead of failing.
    assert client.get("/epics?project=abc").status_code == 200


def test_epic_detail_page_lists_requirements(client, make_epic):
    epic = make_epic(title="Accounts")
    create_requirement(epic.project_id, epic.id, "Reset password")
    page = client.get(f"/epics/{epic.id}")
    assert page.status_code == 200
    assert b"Accounts" in page.data
    assert b"Reset password" in page.data
    assert b"Archive epic" in page.data
    assert client.get("/epics/999").status_code == 404


def test_epic_edit_page(client, make_epic):
    epic = make_epic(title="Old")
    page = client.get(f"/epics/{epic.id}/edit")
    assert page.status_code == 200 and b"Old" in page.data
    response = client.post(
        f"/epics/{epic.id}/edit", data={"title": "New", "description": "d", "priority": "low"}
    )
    assert response.status_code == 302
    db.session.expire_all()
    assert services.get_epic(epic.id).title == "New"

    services.archive_epic(epic.id)
    response = client.post(f"/epics/{epic.id}/edit", data={"title": "X", "priority": "low"})
    assert response.status_code == 200
    assert b"Restore the epic first" in response.data


def test_epic_priority_archive_restore_pages(client, make_epic):
    epic = make_epic(priority="low")
    response = client.post(f"/epics/{epic.id}/priority", data={"priority": "critical"})
    assert response.headers["Location"].endswith(f"/epics/{epic.id}")
    response = client.post(
        f"/epics/{epic.id}/priority", data={"priority": "urgent", "back": "list"}
    )
    assert "/epics?project=" in response.headers["Location"]
    db.session.expire_all()
    assert services.get_epic(epic.id).priority == "critical"

    client.post(f"/epics/{epic.id}/archive", data={"back": "list"})
    db.session.expire_all()
    assert services.get_epic(epic.id).is_archived
    assert b"Restore" in client.get("/epics?archived=1").data
    # Priority cannot change while archived: an error message, no change.
    client.post(f"/epics/{epic.id}/priority", data={"priority": "low"})
    db.session.expire_all()
    assert services.get_epic(epic.id).priority == "critical"

    client.post(f"/epics/{epic.id}/restore")
    db.session.expire_all()
    assert not services.get_epic(epic.id).is_archived


def test_epic_actions_in_archived_project_flash_errors(client, make_epic):
    epic = make_epic()
    services.archive_epic(epic.id)
    archive_project(epic.project_id)
    response = client.post(f"/epics/{epic.id}/restore", follow_redirects=True)
    assert b"Restore the project" in response.data
    response = client.post(f"/epics/{epic.id}/archive", follow_redirects=True)
    assert b"read-only" in response.data
