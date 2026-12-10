import pytest

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.models import Requirement
from tracker.projects.services import archive_project
from tracker.requirements import services
from tracker.requirements.services import RequirementFilter, parse_criteria


def test_parse_criteria_one_per_line():
    text = "- Given a user\n\n  * when they log in  \n• then the dashboard opens\n"
    assert parse_criteria(text) == [
        "Given a user",
        "when they log in",
        "then the dashboard opens",
    ]
    assert parse_criteria(None) == []


def test_parse_criteria_limit():
    with pytest.raises(ServiceError):
        parse_criteria("\n".join(f"c{i}" for i in range(51)))


def test_create_requirement_with_criteria(app, make_epic):
    epic = make_epic()
    requirement = services.create_requirement(
        epic.project_id, epic.id, " Login form ", "desc", "high", "first\nsecond"
    )
    assert requirement.key == "FR-1"
    assert requirement.title == "Login form"
    assert [(c.position, c.text) for c in requirement.acceptance_criteria] == [
        (1, "first"),
        (2, "second"),
    ]
    assert services.criteria_text(requirement) == "first\nsecond"


def test_requirement_epic_must_belong_to_project(app, make_project, make_epic):
    other_project = make_project("Other")
    epic = make_epic()
    with pytest.raises(ServiceError, match="belongs"):
        services.create_requirement(other_project.id, epic.id, "Title")


def test_requirement_validation(app, make_epic):
    epic = make_epic()
    with pytest.raises(ServiceError):
        services.create_requirement(epic.project_id, epic.id, "  ")
    with pytest.raises(ServiceError):
        services.create_requirement(epic.project_id, epic.id, "Title", priority="urgent")
    epic.archived_at = db.func.now()
    db.session.commit()
    with pytest.raises(ServiceError, match="archived epic"):
        services.create_requirement(epic.project_id, epic.id, "Title")


def test_requirements_blocked_in_archived_project(app, make_epic):
    epic = make_epic()
    archive_project(epic.project_id)
    with pytest.raises(ServiceError, match="read-only"):
        services.create_requirement(epic.project_id, epic.id, "Title")


def test_update_replaces_criteria(app, make_epic):
    epic = make_epic()
    requirement = services.create_requirement(epic.project_id, epic.id, "Title", criteria="a\nb\nc")
    services.update_requirement(requirement.id, epic.id, "New title", "", "low", "c\na")
    db.session.expire_all()
    updated = services.get_requirement(requirement.id)
    assert updated.title == "New title"
    assert updated.priority == "low"
    assert updated.description is None
    assert [c.text for c in updated.acceptance_criteria] == ["c", "a"]


def test_get_unknown_requirement(app):
    with pytest.raises(NotFoundError):
        services.get_requirement(12345)


def test_filters(app, make_project, make_epic):
    alpha = make_project("Alpha")
    beta = make_project("Beta")
    login = make_epic(alpha, "Login")
    cart = make_epic(alpha, "Cart")
    other = make_epic(beta, "Other")
    services.create_requirement(alpha.id, login.id, "Password reset", priority="high")
    services.create_requirement(alpha.id, cart.id, "Add to cart", priority="low")
    services.create_requirement(beta.id, other.id, "Something else", "about passwords")

    def titles(**kwargs):
        return [r.title for r in services.list_requirements(RequirementFilter(**kwargs))]

    assert len(titles()) == 3
    assert titles(project_id=alpha.id) == ["Password reset", "Add to cart"]
    assert titles(epic_id=cart.id) == ["Add to cart"]
    assert titles(priority="high") == ["Password reset"]
    assert titles(search="password") == ["Password reset", "Something else"]
    assert titles(search="FR-2") == ["Add to cart"]
    assert titles(search="%") == []  # wildcard characters are not special

    archive_project(beta.id)
    assert "Something else" not in titles()
    assert "Something else" in titles(include_archived_projects=True)


def test_requirement_pages(client, make_epic):
    epic = make_epic()
    assert b"No requirements yet" in client.get("/requirements").data
    form = client.get(f"/requirements/new?project_id={epic.project_id}&epic_id={epic.id}")
    assert form.status_code == 200
    assert b"selected" in form.data

    response = client.post(
        "/requirements/new",
        data={
            "project_id": epic.project_id,
            "epic_id": epic.id,
            "title": "User can log in",
            "priority": "high",
            "criteria": "Valid password logs in\nWrong password shows an error",
        },
    )
    assert response.status_code == 302
    requirement = db.session.query(Requirement).one()

    detail = client.get(f"/requirements/{requirement.id}")
    assert detail.status_code == 200
    assert b"Wrong password shows an error" in detail.data
    assert b"No test cases are linked yet" in detail.data

    listing = client.get("/requirements")
    assert b"User can log in" in listing.data and b"No tests" in listing.data

    edit = client.get(f"/requirements/{requirement.id}/edit")
    assert b"Valid password logs in" in edit.data
    response = client.post(
        f"/requirements/{requirement.id}/edit",
        data={"epic_id": epic.id, "title": "User logs in", "priority": "medium"},
    )
    assert response.status_code == 302
    db.session.expire_all()
    assert services.get_requirement(requirement.id).acceptance_criteria == []


def test_requirement_filter_page(client, make_epic):
    epic = make_epic()
    services.create_requirement(epic.project_id, epic.id, "Visible", priority="high")
    page = client.get(f"/requirements?project={epic.project_id}&priority=high&q=Vis")
    assert b"Visible" in page.data
    page = client.get("/requirements?priority=low")
    assert b"No matching requirements" in page.data
    # Invalid filter values are ignored instead of failing.
    assert client.get("/requirements?project=abc").status_code == 200


def test_requirement_form_errors(client, make_project, make_epic):
    epic = make_epic()
    other = make_project("Other")
    response = client.post(
        "/requirements/new",
        data={"project_id": other.id, "epic_id": epic.id, "title": "X", "priority": "low"},
    )
    assert response.status_code == 200
    assert b"belongs to the selected project" in response.data


def test_requirement_form_without_projects(client):
    assert b"No active project" in client.get("/requirements/new").data


def test_unknown_requirement_is_404(client):
    assert client.get("/requirements/999").status_code == 404
    assert b"Not found" in client.get("/requirements/999").data
