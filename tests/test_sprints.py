from datetime import date
from types import SimpleNamespace

import pytest

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.models import Sprint
from tracker.projects.services import archive_project
from tracker.requirements.services import create_requirement
from tracker.sprints import board, services
from tracker.sprints.services import SprintFilter


@pytest.fixture
def make_sprint(app, make_project):
    def factory(project=None, name="Sprint 1", **kwargs):
        project = project or make_project()
        return services.create_sprint(project.id, name, **kwargs)

    return factory


@pytest.fixture
def planned_sprint(make_epic, make_sprint):
    """A sprint and two requirements of the same project, not planned yet."""
    epic = make_epic()
    first = create_requirement(epic.project_id, epic.id, "First")
    second = create_requirement(epic.project_id, epic.id, "Second")
    sprint = make_sprint(epic.project)
    return SimpleNamespace(sprint=sprint, epic=epic, first=first, second=second)


# --- board (pure functions) ------------------------------------------------


def _req(key, tests=0):
    return SimpleNamespace(key=key, test_cases=[object()] * tests)


def test_planning_status():
    assert board.planning_status(_req("FR-1")) == "no_tests"
    assert board.planning_status(_req("FR-2", tests=2)) == "waiting"


def test_build_board_groups_in_column_order():
    columns = board.build_board([_req("FR-1"), _req("FR-2", 1), _req("FR-3")])
    assert [c.key for c in columns] == list(board.STATUS_KEYS)
    assert [r.key for r in columns[0].items] == ["FR-1", "FR-3"]
    assert [r.key for r in columns[1].items] == ["FR-2"]


def test_build_board_with_custom_status_and_summary():
    statuses = {"FR-1": "verified", "FR-2": "failed", "FR-3": "verified", "FR-4": "waiting"}
    requirements = [_req(key) for key in statuses]
    columns = board.build_board(requirements, status_of=lambda r: statuses[r.key])
    summary = board.board_summary(columns)
    assert summary["counts"] == {"no_tests": 0, "waiting": 1, "failed": 1, "verified": 2}
    assert summary["total"] == 4
    assert summary["verified_percent"] == 50
    assert board.board_summary(board.build_board([]))["verified_percent"] == 0


def test_build_board_rejects_unknown_status():
    with pytest.raises(ValueError):
        board.build_board([_req("FR-1")], status_of=lambda r: "blocked")


# --- services ----------------------------------------------------------------


def test_create_sprint(app, make_project):
    project = make_project()
    sprint = services.create_sprint(
        project.id, "  Sprint 1 ", " Ship login ", date(2026, 12, 1), date(2026, 12, 14)
    )
    assert (sprint.name, sprint.goal, sprint.state) == ("Sprint 1", "Ship login", "planned")
    assert sprint.end_date == date(2026, 12, 14)


def test_sprint_validation(app, make_project, make_sprint):
    project = make_project()
    make_sprint(project, "Sprint 1")
    with pytest.raises(ServiceError, match="required"):
        services.create_sprint(project.id, "  ")
    with pytest.raises(ServiceError, match="already has"):
        services.create_sprint(project.id, "sprint 1")
    with pytest.raises(ServiceError, match="end date"):
        services.create_sprint(project.id, "Sprint 2", None, date(2026, 12, 10), date(2026, 12, 1))
    with pytest.raises(ServiceError, match="limited"):
        services.create_sprint(project.id, "x" * 121)
    # The same name is fine in another project.
    assert make_sprint(make_project("Other"), "Sprint 1").name == "Sprint 1"
    archive_project(project.id)
    with pytest.raises(ServiceError, match="archived"):
        services.create_sprint(project.id, "Sprint 3")


def test_update_sprint(app, make_project, make_sprint):
    project = make_project()
    sprint = make_sprint(project, "Sprint 1")
    make_sprint(project, "Sprint 2")
    services.update_sprint(sprint.id, "Sprint 1b", "Goal", date(2026, 1, 1), None)
    db.session.expire_all()
    updated = services.get_sprint(sprint.id)
    assert (updated.name, updated.goal) == ("Sprint 1b", "Goal")
    assert updated.start_date == date(2026, 1, 1)
    # Keeping its own name is allowed, taking another sprint's name is not.
    services.update_sprint(sprint.id, "Sprint 1b")
    with pytest.raises(ServiceError, match="already has"):
        services.update_sprint(sprint.id, "SPRINT 2")


def test_state_transitions(app, make_sprint):
    sprint = make_sprint()
    assert [t for t, _ in services.transition_actions(sprint)] == ["active"]
    with pytest.raises(ServiceError, match="cannot be moved"):
        services.change_state(sprint.id, "completed")
    with pytest.raises(ServiceError, match="Unknown"):
        services.change_state(sprint.id, "paused")
    assert services.change_state(sprint.id, "planned").state == "planned"  # no change
    assert services.change_state(sprint.id, "active").state == "active"
    assert services.change_state(sprint.id, "completed").state == "completed"
    assert services.is_read_only(sprint)
    with pytest.raises(ServiceError, match="Completed sprints are read-only"):
        services.update_sprint(sprint.id, "New name")
    assert services.change_state(sprint.id, "active").state == "active"  # reopen
    assert services.change_state(sprint.id, "planned").state == "planned"
    assert services.allowed_transitions("unknown") == ()


def test_only_one_active_sprint_per_project(app, make_project, make_sprint):
    project = make_project()
    first = make_sprint(project, "Sprint 1")
    second = make_sprint(project, "Sprint 2")
    other_project_sprint = make_sprint(make_project("Other"), "Sprint 1")
    services.change_state(first.id, "active")
    with pytest.raises(ServiceError, match="already active"):
        services.change_state(second.id, "active")
    # Another project is independent.
    assert services.change_state(other_project_sprint.id, "active").state == "active"
    services.change_state(first.id, "completed")
    assert services.change_state(second.id, "active").state == "active"


def test_state_change_blocked_in_archived_project(app, make_sprint):
    sprint = make_sprint()
    archive_project(sprint.project_id)
    with pytest.raises(ServiceError, match="read-only"):
        services.change_state(sprint.id, "active")


def test_list_sprints_order_and_filters(app, make_project, make_sprint):
    alpha = make_project("Alpha")
    beta = make_project("Beta")
    done = make_sprint(alpha, "Done", start_date=date(2026, 1, 1))
    later = make_sprint(alpha, "Later", start_date=date(2026, 3, 1))
    running = make_sprint(alpha, "Running", start_date=date(2026, 2, 1))
    make_sprint(beta, "Beta sprint")
    services.change_state(done.id, "active")
    services.change_state(done.id, "completed")
    services.change_state(running.id, "active")

    def names(**kwargs):
        return [s.name for s in services.list_sprints(SprintFilter(**kwargs))]

    assert names() == ["Running", "Later", "Done", "Beta sprint"]
    assert names(project_id=beta.id) == ["Beta sprint"]
    assert names(state="active") == ["Running"]
    archive_project(beta.id)
    assert "Beta sprint" not in names()
    assert later.state == "planned"


def test_add_and_remove_requirements(app, planned_sprint):
    s = planned_sprint
    assert [r.id for r in services.available_requirements(s.sprint)] == [s.first.id, s.second.id]
    assert services.add_requirements(s.sprint.id, [s.first.id]) == 1
    # Already planned requirements are skipped, not duplicated.
    assert services.add_requirements(s.sprint.id, [s.first.id, s.second.id]) == 1
    db.session.expire_all()
    sprint = services.get_sprint(s.sprint.id)
    assert [r.key for r in sprint.requirements] == ["FR-1", "FR-2"]
    assert services.available_requirements(sprint) == []
    assert [sp.id for sp in sprint.requirements[0].sprints] == [sprint.id]

    removed = services.remove_requirement(sprint.id, s.first.id)
    assert removed.key == "FR-1"
    db.session.expire_all()
    sprint = services.get_sprint(s.sprint.id)
    assert [r.key for r in sprint.requirements] == ["FR-2"]
    with pytest.raises(ServiceError, match="not part"):
        services.remove_requirement(sprint.id, s.first.id)


def test_add_requirements_rules(app, planned_sprint, make_project, make_epic):
    s = planned_sprint
    other_epic = make_epic(make_project("Other"), "Elsewhere")
    foreign = create_requirement(other_epic.project_id, other_epic.id, "Foreign")
    with pytest.raises(ServiceError, match="at least one"):
        services.add_requirements(s.sprint.id, [])
    with pytest.raises(ServiceError, match="sprint's project"):
        services.add_requirements(s.sprint.id, [s.first.id, foreign.id])
    with pytest.raises(ServiceError, match="sprint's project"):
        services.add_requirements(s.sprint.id, [987654])
    s.second.archived_at = db.func.now()
    db.session.commit()
    with pytest.raises(ServiceError, match="sprint's project"):
        services.add_requirements(s.sprint.id, [s.second.id])
    db.session.expire_all()
    assert services.get_sprint(s.sprint.id).requirements == []
    assert [r.id for r in services.available_requirements(s.sprint)] == [s.first.id]


def test_completed_sprint_is_frozen(app, planned_sprint):
    s = planned_sprint
    services.add_requirements(s.sprint.id, [s.first.id])
    services.change_state(s.sprint.id, "active")
    services.change_state(s.sprint.id, "completed")
    with pytest.raises(ServiceError, match="Completed"):
        services.add_requirements(s.sprint.id, [s.second.id])
    with pytest.raises(ServiceError, match="Completed"):
        services.remove_requirement(s.sprint.id, s.first.id)


def test_get_unknown_sprint(app):
    with pytest.raises(NotFoundError):
        services.get_sprint(4242)


# --- pages -----------------------------------------------------------------


def test_sprint_list_and_create_pages(client, make_project):
    assert b"No sprints yet" in client.get("/sprints").data
    assert b"No active project" in client.get("/sprints/new").data
    project = make_project()
    form = client.get(f"/sprints/new?project_id={project.id}")
    assert form.status_code == 200
    response = client.post(
        "/sprints/new",
        data={
            "project_id": project.id,
            "name": "Sprint 1",
            "goal": "Login works",
            "start_date": "2026-12-01",
            "end_date": "2026-12-14",
        },
    )
    assert response.status_code == 302
    sprint = db.session.query(Sprint).one()
    assert response.headers["Location"].endswith(f"/sprints/{sprint.id}")
    assert sprint.start_date == date(2026, 12, 1)

    listing = client.get("/sprints")
    assert b"Sprint 1" in listing.data and b"Planned" in listing.data
    assert b"No matching sprints" in client.get("/sprints?state=active").data
    assert client.get("/sprints?project=abc").status_code == 200


def test_sprint_create_page_shows_errors(client, make_project):
    project = make_project()
    response = client.post(
        "/sprints/new",
        data={
            "project_id": project.id,
            "name": "Sprint 1",
            "start_date": "2026-12-10",
            "end_date": "2026-12-01",
        },
    )
    assert response.status_code == 200
    assert b"end date cannot be before" in response.data
    # Empty dates are allowed.
    response = client.post("/sprints/new", data={"project_id": project.id, "name": "Open"})
    assert response.status_code == 302


def test_sprint_detail_edit_and_state_pages(client, planned_sprint):
    s = planned_sprint
    page = client.get(f"/sprints/{s.sprint.id}")
    assert page.status_code == 200
    assert b"Start sprint" in page.data
    assert b"FR-1 \xc2\xb7 First" in page.data  # offered in "Add requirements"

    edit = client.get(f"/sprints/{s.sprint.id}/edit")
    assert edit.status_code == 200
    response = client.post(f"/sprints/{s.sprint.id}/edit", data={"name": "Renamed", "goal": ""})
    assert response.status_code == 302
    db.session.expire_all()
    assert services.get_sprint(s.sprint.id).name == "Renamed"

    client.post(f"/sprints/{s.sprint.id}/state", data={"state": "active"})
    client.post(f"/sprints/{s.sprint.id}/state", data={"state": "completed"})
    db.session.expire_all()
    assert services.get_sprint(s.sprint.id).state == "completed"
    page = client.get(f"/sprints/{s.sprint.id}")
    assert b"Reopen sprint" in page.data
    assert b"Add to sprint" not in page.data

    response = client.post(f"/sprints/{s.sprint.id}/edit", data={"name": "Again"})
    assert b"Reopen the sprint first" in response.data
    response = client.post(
        f"/sprints/{s.sprint.id}/state", data={"state": "planned"}, follow_redirects=True
    )
    assert b"cannot be moved" in response.data
    response = client.post(
        f"/sprints/{s.sprint.id}/state", data={"state": "paused"}, follow_redirects=True
    )
    assert b"valid sprint state" in response.data
    assert client.get("/sprints/999").status_code == 404


def test_add_and_remove_requirement_pages(client, planned_sprint):
    s = planned_sprint
    sprint_id = s.sprint.id
    response = client.post(
        f"/sprints/{sprint_id}/requirements",
        data={"requirement_ids": [s.first.id, s.second.id]},
        follow_redirects=True,
    )
    assert b"2 requirement(s) added" in response.data
    assert b"Every active requirement of this project is already in the sprint" in response.data

    response = client.post(f"/sprints/{sprint_id}/requirements", data={}, follow_redirects=True)
    assert b"Choose at least one requirement" in response.data

    response = client.post(
        f"/sprints/{sprint_id}/requirements/{s.first.id}/remove", follow_redirects=True
    )
    assert b"FR-1 removed from the sprint" in response.data
    response = client.post(
        f"/sprints/{sprint_id}/requirements/{s.first.id}/remove", follow_redirects=True
    )
    assert b"not part of the sprint" in response.data

    # The requirement page shows the sprint it is planned into.
    assert b"Not planned into a sprint yet" in client.get(f"/requirements/{s.first.id}").data
    assert b"Sprint 1" in client.get(f"/requirements/{s.second.id}").data


def test_add_requirements_page_in_completed_sprint(client, planned_sprint):
    s = planned_sprint
    services.change_state(s.sprint.id, "active")
    services.change_state(s.sprint.id, "completed")
    response = client.post(
        f"/sprints/{s.sprint.id}/requirements",
        data={"requirement_ids": [s.first.id]},
        follow_redirects=True,
    )
    assert b"Completed sprints are read-only" in response.data


def test_sprint_board_page(client, planned_sprint):
    s = planned_sprint
    empty = client.get(f"/sprints/{s.sprint.id}/board")
    assert empty.status_code == 200
    assert b"No requirements in this sprint" in empty.data
    services.add_requirements(s.sprint.id, [s.first.id, s.second.id])
    page = client.get(f"/sprints/{s.sprint.id}/board")
    assert b"Waiting for tests" in page.data and b"Verified" in page.data
    assert b"FR-1" in page.data and b"FR-2" in page.data
    assert b"0% verified" in page.data


def test_dashboard_counts_active_sprints(client, make_sprint):
    sprint = make_sprint()
    services.change_state(sprint.id, "active")
    page = client.get("/")
    assert b"Active sprints" in page.data
    assert b"Sprints and sprint board" in page.data
