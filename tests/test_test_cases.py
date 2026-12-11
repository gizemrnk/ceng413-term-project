"""Test Case module (FR-09 to FR-13): test cases, requirement links, copy and ordered steps."""

from types import SimpleNamespace

import pytest

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.models import StepResult, TestCase, TestRun, TestStep
from tracker.projects.services import archive_project, restore_project
from tracker.requirements.services import create_requirement
from tracker.sprints import board
from tracker.test_cases import services
from tracker.test_cases.services import TestCaseFilter


@pytest.fixture
def reqs(make_epic):
    """One epic with two requirements of the same project."""
    epic = make_epic()
    first = create_requirement(epic.project_id, epic.id, "Login")
    second = create_requirement(epic.project_id, epic.id, "Logout")
    return SimpleNamespace(project=epic.project, epic=epic, first=first, second=second)


@pytest.fixture
def make_test_case(reqs):
    def factory(title="Valid login", requirements=None, **kwargs):
        ids = [r.id for r in (requirements or [reqs.first])]
        return services.create_test_case(reqs.project.id, title, ids, **kwargs)

    return factory


def _steps(test_case_id):
    db.session.expire_all()
    test_case = services.get_test_case(test_case_id)
    return [(s.position, s.action) for s in test_case.steps]


def _with_steps(test_case, *actions):
    for action in actions:
        services.add_step(test_case.id, action, f"{action} works")
    return test_case


# --- test cases (FR-09, FR-10) ---------------------------------------------


def test_create_test_case(app, reqs):
    test_case = services.create_test_case(
        reqs.project.id,
        "  Valid login ",
        [reqs.second.id, reqs.first.id, reqs.first.id],
        description=" Happy path ",
        preconditions="  ",
    )
    assert (test_case.key, test_case.title) == ("TC-1", "Valid login")
    assert (test_case.description, test_case.preconditions) == ("Happy path", None)
    assert [r.key for r in test_case.requirements] == ["FR-1", "FR-2"]
    assert [tc.key for tc in reqs.first.test_cases] == ["TC-1"]
    second = services.create_test_case(reqs.project.id, "Wrong password", [reqs.first.id])
    assert second.key == "TC-2"


def test_create_test_case_rules(app, reqs, make_project, make_epic):
    other_epic = make_epic(make_project("Other"), "Elsewhere")
    foreign = create_requirement(other_epic.project_id, other_epic.id, "Foreign")
    with pytest.raises(ServiceError, match="title is required"):
        services.create_test_case(reqs.project.id, "  ", [reqs.first.id])
    with pytest.raises(ServiceError, match="limited to 200"):
        services.create_test_case(reqs.project.id, "x" * 201, [reqs.first.id])
    with pytest.raises(ServiceError, match="at least one requirement"):
        services.create_test_case(reqs.project.id, "No links", [])
    with pytest.raises(ServiceError, match="test case's project"):
        services.create_test_case(reqs.project.id, "Mixed", [reqs.first.id, foreign.id])
    with pytest.raises(ServiceError, match="test case's project"):
        services.create_test_case(reqs.project.id, "Unknown", [987654])
    reqs.second.archived_at = db.func.now()
    db.session.commit()
    with pytest.raises(ServiceError, match="test case's project"):
        services.create_test_case(reqs.project.id, "Archived link", [reqs.second.id])
    archive_project(reqs.project.id)
    with pytest.raises(ServiceError, match="archived project"):
        services.create_test_case(reqs.project.id, "Late", [reqs.first.id])
    with pytest.raises(NotFoundError):
        services.create_test_case(424242, "Nowhere", [reqs.first.id])
    assert db.session.query(TestCase).count() == 0


def test_update_test_case_changes_links(app, reqs, make_test_case):
    test_case = make_test_case()
    services.update_test_case(
        test_case.id, "Renamed", [reqs.second.id], description="New", preconditions="User exists"
    )
    db.session.expire_all()
    test_case = services.get_test_case(test_case.id)
    assert (test_case.title, test_case.key, test_case.preconditions) == (
        "Renamed",
        "TC-1",
        "User exists",
    )
    assert [r.key for r in test_case.requirements] == ["FR-2"]
    assert services.get_test_case(test_case.id).requirements[0].test_cases == [test_case]
    with pytest.raises(ServiceError, match="at least one requirement"):
        services.update_test_case(test_case.id, "Renamed", [])


def test_list_test_cases_filters(app, reqs, make_test_case, make_project, make_epic):
    login = make_test_case("Valid login")
    both = make_test_case("Session 100% ends", requirements=[reqs.first, reqs.second])
    other_epic = make_epic(make_project("Beta"), "Beta epic")
    beta_req = create_requirement(other_epic.project_id, other_epic.id, "Beta req")
    beta = services.create_test_case(other_epic.project_id, "Beta test", [beta_req.id])

    def keys(**kwargs):
        return [
            (tc.project.name, tc.key) for tc in services.list_test_cases(TestCaseFilter(**kwargs))
        ]

    assert keys() == [("Beta", "TC-1"), ("Demo project", "TC-1"), ("Demo project", "TC-2")]
    assert keys(project_id=reqs.project.id) == [("Demo project", "TC-1"), ("Demo project", "TC-2")]
    assert keys(requirement_id=reqs.second.id) == [("Demo project", both.key)]
    assert keys(search="login") == [("Demo project", login.key)]
    assert keys(search="100%") == [("Demo project", both.key)]  # % is matched literally
    assert keys(search="tc-1") == [("Beta", "TC-1"), ("Demo project", "TC-1")]

    services.archive_test_case(login.id)
    assert keys(project_id=reqs.project.id) == [("Demo project", both.key)]
    assert len(keys(project_id=reqs.project.id, include_archived=True)) == 2
    archive_project(other_epic.project_id)
    assert ("Beta", beta.key) not in keys()


def test_linkable_requirements(app, reqs, make_project, make_epic):
    other_epic = make_epic(make_project("Archived"), "Old")
    create_requirement(other_epic.project_id, other_epic.id, "Old req")
    archive_project(other_epic.project_id)
    reqs.second.archived_at = db.func.now()
    db.session.commit()
    assert [r.key for r in services.linkable_requirements()] == ["FR-1"]
    assert services.linkable_requirements(other_epic.project_id) == []


def test_archive_and_restore(app, reqs, make_test_case):
    test_case = _with_steps(make_test_case(), "Open page")
    archived = services.archive_test_case(test_case.id)
    assert archived.is_archived and services.is_read_only(archived)
    assert services.archive_test_case(test_case.id).is_archived  # repeat is harmless
    # Archived test cases are kept as links but no longer count for the requirement.
    db.session.expire_all()
    first = services.get_test_case(test_case.id).requirements[0]
    assert first.test_cases and first.active_test_cases == []
    assert board.planning_status(first) == "no_tests"

    with pytest.raises(ServiceError, match="Restore the test case"):
        services.update_test_case(test_case.id, "Edit", [reqs.first.id])
    with pytest.raises(ServiceError, match="Restore the test case"):
        services.add_step(test_case.id, "More")

    restored = services.restore_test_case(test_case.id)
    assert not restored.is_archived
    assert services.restore_test_case(test_case.id) is restored
    db.session.expire_all()
    assert board.planning_status(services.get_test_case(test_case.id).requirements[0]) == "waiting"


def test_archived_project_makes_test_cases_read_only(app, reqs, make_test_case):
    test_case = _with_steps(make_test_case(), "Open page")
    archive_project(reqs.project.id)
    assert services.is_read_only(services.get_test_case(test_case.id))
    step_id = services.get_test_case(test_case.id).steps[0].id
    for call in (
        lambda: services.update_test_case(test_case.id, "x", [reqs.first.id]),
        lambda: services.archive_test_case(test_case.id),
        lambda: services.copy_test_case(test_case.id),
        lambda: services.update_step(test_case.id, step_id, "x"),
        lambda: services.delete_step(test_case.id, step_id),
        lambda: services.move_step(test_case.id, step_id, "down"),
    ):
        with pytest.raises(ServiceError, match="Archived projects"):
            call()
    with pytest.raises(ServiceError, match="Restore the project"):
        services.restore_test_case(test_case.id)
    restore_project(reqs.project.id)
    assert not services.is_read_only(services.get_test_case(test_case.id))


def test_get_unknown_test_case_and_step(app, make_test_case):
    with pytest.raises(NotFoundError):
        services.get_test_case(4242)
    test_case = make_test_case()
    with pytest.raises(NotFoundError):
        services.get_step(test_case.id, 4242)


# --- copy (FR-13) ------------------------------------------------------------


def test_copy_test_case(app, reqs, make_test_case):
    source = _with_steps(
        make_test_case(
            requirements=[reqs.first, reqs.second], description="Desc", preconditions="Pre"
        ),
        "Open page",
        "Log in",
    )
    copy = services.copy_test_case(source.id)
    assert copy.id != source.id
    assert (copy.key, copy.title, copy.copied_from_id) == ("TC-2", "Copy of Valid login", source.id)
    assert (copy.description, copy.preconditions) == ("Desc", "Pre")
    assert [r.key for r in copy.requirements] == ["FR-1", "FR-2"]
    assert _steps(copy.id) == [(1, "Open page"), (2, "Log in")]
    # The copy's steps are new rows; editing them leaves the source unchanged.
    copy = services.get_test_case(copy.id)
    services.update_step(copy.id, copy.steps[0].id, "Changed")
    assert _steps(source.id) == [(1, "Open page"), (2, "Log in")]
    assert services.get_test_case(copy.id).copied_from.key == "TC-1"


def test_copy_rules(app, reqs, make_test_case):
    assert services.copy_title("x" * 200) == ("Copy of " + "x" * 200)[:200]
    source = make_test_case(requirements=[reqs.first, reqs.second])
    services.archive_test_case(source.id)
    # An archived test case can be copied; the copy is active.
    copy = services.copy_test_case(source.id)
    assert not copy.is_archived and copy.steps == []
    # Requirements archived since are not linked again.
    reqs.second.archived_at = db.func.now()
    db.session.commit()
    assert [r.key for r in services.copy_test_case(source.id).requirements] == ["FR-1"]
    reqs.first.archived_at = db.func.now()
    db.session.commit()
    with pytest.raises(ServiceError, match="no active requirement"):
        services.copy_test_case(source.id)


# --- steps (FR-11, FR-12) ----------------------------------------------------


def test_add_and_update_steps(app, make_test_case):
    test_case = make_test_case()
    first = services.add_step(test_case.id, "  Open the login page ", "  Form is shown ")
    second = services.add_step(test_case.id, "Submit", "")
    assert (first.position, first.action, first.expected_result) == (
        1,
        "Open the login page",
        "Form is shown",
    )
    assert (second.position, second.expected_result) == (2, None)
    services.update_step(test_case.id, second.id, "Submit the form", "Dashboard opens")
    assert _steps(test_case.id) == [(1, "Open the login page"), (2, "Submit the form")]
    with pytest.raises(ServiceError, match="action is required"):
        services.add_step(test_case.id, "   ")
    with pytest.raises(ServiceError, match="action is required"):
        services.update_step(test_case.id, second.id, "")


def test_step_limit(app, make_test_case, monkeypatch):
    monkeypatch.setattr(services, "MAX_STEPS", 2)
    test_case = _with_steps(make_test_case(), "One", "Two")
    with pytest.raises(ServiceError, match="at most 2 steps"):
        services.add_step(test_case.id, "Three")


def test_delete_step_renumbers(app, make_test_case):
    test_case = _with_steps(make_test_case(), "One", "Two", "Three")
    middle = services.get_test_case(test_case.id).steps[1]
    assert services.delete_step(test_case.id, middle.id) == 2
    assert _steps(test_case.id) == [(1, "One"), (2, "Three")]
    with pytest.raises(NotFoundError):
        services.delete_step(test_case.id, middle.id)


def test_move_step(app, make_test_case):
    test_case = _with_steps(make_test_case(), "One", "Two", "Three")
    one, two, three = services.get_test_case(test_case.id).steps
    services.move_step(test_case.id, three.id, "up")
    assert _steps(test_case.id) == [(1, "One"), (2, "Three"), (3, "Two")]
    services.move_step(test_case.id, one.id, "down")
    assert _steps(test_case.id) == [(1, "Three"), (2, "One"), (3, "Two")]
    # At the edges nothing changes.
    services.move_step(test_case.id, three.id, "up")
    services.move_step(test_case.id, two.id, "down")
    assert _steps(test_case.id) == [(1, "Three"), (2, "One"), (3, "Two")]
    with pytest.raises(ServiceError, match="Unknown direction"):
        services.move_step(test_case.id, one.id, "sideways")
    assert db.session.query(TestStep).count() == 3


def test_deleting_a_step_keeps_recorded_results(app, make_test_case):
    """History from the Test Execution module survives step changes."""
    test_case = _with_steps(make_test_case(), "One", "Two")
    step = services.get_test_case(test_case.id).steps[0]
    run = TestRun(test_case_id=test_case.id, executed_by="QA")
    run.step_results.append(
        StepResult(test_step_id=step.id, step_position=1, step_action="One", result="passed")
    )
    db.session.add(run)
    db.session.commit()
    services.delete_step(test_case.id, step.id)
    db.session.expire_all()
    result = db.session.query(StepResult).one()
    assert (result.test_step_id, result.step_action, result.result) == (None, "One", "passed")
    assert _steps(test_case.id) == [(1, "Two")]


# --- pages -------------------------------------------------------------------


def test_list_and_create_pages(client, reqs):
    assert b"No test cases yet" in client.get("/test-cases").data
    form = client.get(f"/test-cases/new?requirement_id={reqs.second.id}")
    assert form.status_code == 200
    assert b'value="2" id="req-2" checked' in form.data
    assert client.get(f"/test-cases/new?project_id={reqs.project.id}").status_code == 200

    response = client.post(
        "/test-cases/new",
        data={
            "project_id": reqs.project.id,
            "title": "Valid login",
            "description": "",
            "preconditions": "User exists",
            "requirement_ids": [reqs.first.id, reqs.second.id],
        },
    )
    assert response.status_code == 302
    test_case = db.session.query(TestCase).one()
    assert response.headers["Location"].endswith(f"/test-cases/{test_case.id}")
    assert len(test_case.requirements) == 2

    listing = client.get("/test-cases")
    assert b"Valid login" in listing.data and b"FR-1" in listing.data
    assert b"Valid login" in client.get(f"/test-cases?requirement={reqs.second.id}").data
    assert b"No matching test cases" in client.get("/test-cases?q=nothing").data
    assert client.get("/test-cases?project=abc").status_code == 200
    assert client.get(f"/test-cases?project={reqs.project.id}&archived=1").status_code == 200


def test_create_page_errors(client, reqs, make_project):
    response = client.post(
        "/test-cases/new", data={"project_id": reqs.project.id, "title": "No links"}
    )
    assert response.status_code == 200
    assert b"at least one requirement" in response.data
    other = make_project("Other")
    response = client.post(
        "/test-cases/new",
        data={"project_id": other.id, "title": "Wrong project", "requirement_ids": [reqs.first.id]},
    )
    assert response.status_code == 200
    assert b"test case&#39;s project" in response.data
    assert db.session.query(TestCase).count() == 0


def test_create_page_without_projects(client):
    assert b"No active project" in client.get("/test-cases/new").data


def test_detail_and_edit_pages(client, reqs, make_test_case):
    test_case = _with_steps(make_test_case(preconditions="User exists"), "Open page")
    page = client.get(f"/test-cases/{test_case.id}")
    assert page.status_code == 200
    for text in (b"User exists", b"Open page", b"Open page works", b"Add step 2", b"Copy"):
        assert text in page.data
    assert client.get("/test-cases/4242").status_code == 404

    edit = client.get(f"/test-cases/{test_case.id}/edit")
    assert edit.status_code == 200 and b'id="req-1" checked' in edit.data
    response = client.post(
        f"/test-cases/{test_case.id}/edit",
        data={"title": "Renamed", "requirement_ids": [reqs.second.id]},
    )
    assert response.status_code == 302
    db.session.expire_all()
    test_case = services.get_test_case(test_case.id)
    assert test_case.title == "Renamed"
    assert [r.key for r in test_case.requirements] == ["FR-2"]

    response = client.post(f"/test-cases/{test_case.id}/edit", data={"title": "No links"})
    assert response.status_code == 200 and b"at least one requirement" in response.data


def test_archive_restore_and_copy_pages(client, make_test_case):
    test_case = _with_steps(make_test_case(), "Open page")
    response = client.post(f"/test-cases/{test_case.id}/archive", follow_redirects=True)
    assert b"TC-1 archived." in response.data
    assert b"Restore" in response.data and b"Add step" not in response.data
    edit = client.get(f"/test-cases/{test_case.id}/edit", follow_redirects=True)
    assert b"read-only" in edit.data
    step_id = services.get_test_case(test_case.id).steps[0].id
    step_edit = client.get(
        f"/test-cases/{test_case.id}/steps/{step_id}/edit", follow_redirects=True
    )
    assert b"read-only" in step_edit.data
    response = client.post(
        f"/test-cases/{test_case.id}/steps", data={"action": "More"}, follow_redirects=True
    )
    assert b"Restore the test case" in response.data

    response = client.post(f"/test-cases/{test_case.id}/restore", follow_redirects=True)
    assert b"TC-1 restored." in response.data

    response = client.post(f"/test-cases/{test_case.id}/copy")
    assert response.status_code == 302
    copy = db.session.query(TestCase).filter_by(key="TC-2").one()
    assert response.headers["Location"].endswith(f"/test-cases/{copy.id}")
    page = client.get(f"/test-cases/{copy.id}")
    assert b"Copied from" in page.data and b"Copy of Valid login" in page.data


def test_actions_in_archived_project_show_warning(client, reqs, make_test_case):
    test_case = make_test_case()
    archive_project(reqs.project.id)
    page = client.get(f"/test-cases/{test_case.id}")
    assert b"Archive</button>" not in page.data and b"Edit</a>" not in page.data
    response = client.post(f"/test-cases/{test_case.id}/copy", follow_redirects=True)
    assert b"Archived projects are read-only." in response.data


def test_step_pages(client, make_test_case):
    test_case = make_test_case()
    url = f"/test-cases/{test_case.id}/steps"
    response = client.post(
        url, data={"action": "Open page", "expected_result": "Form shown"}, follow_redirects=True
    )
    assert b"Step 1 added." in response.data
    response = client.post(url, data={"action": ""}, follow_redirects=True)
    assert b"Write the step action" in response.data
    client.post(url, data={"action": "Submit"})
    first, second = services.get_test_case(test_case.id).steps

    edit_url = f"{url}/{second.id}/edit"
    assert b"Edit step 2" in client.get(edit_url).data
    response = client.post(edit_url, data={"action": "Submit form", "expected_result": "OK"})
    assert response.status_code == 302
    response = client.post(edit_url, data={"action": ""})
    assert response.status_code == 200 and b"is-invalid" in response.data

    client.post(f"{url}/{second.id}/move", data={"direction": "up"})
    assert _steps(test_case.id) == [(1, "Submit form"), (2, "Open page")]
    client.post(f"{url}/{second.id}/move", data={"direction": "nowhere"})
    assert _steps(test_case.id) == [(1, "Submit form"), (2, "Open page")]

    response = client.post(f"{url}/{first.id}/delete", follow_redirects=True)
    assert b"Step 2 deleted." in response.data
    assert _steps(test_case.id) == [(1, "Submit form")]
    response = client.post(f"{url}/{first.id}/delete", follow_redirects=True)
    assert response.status_code == 404
    assert client.post("/test-cases/4242/steps", data={"action": "x"}).status_code == 404
    assert client.get(f"{url}/4242/edit").status_code == 404


def test_step_form_service_errors(client, make_test_case, monkeypatch):
    test_case = _with_steps(make_test_case(), "One")
    step = services.get_test_case(test_case.id).steps[0]

    def refuse(*_args, **_kwargs):
        raise ServiceError("Refused by a rule.")

    for name in ("add_step", "update_step", "delete_step", "move_step"):
        monkeypatch.setattr(services, name, refuse)
    base = f"/test-cases/{test_case.id}/steps"
    assert b"Refused" in client.post(base, data={"action": "x"}, follow_redirects=True).data
    assert b"Refused" in client.post(f"{base}/{step.id}/edit", data={"action": "x"}).data
    assert b"Refused" in client.post(f"{base}/{step.id}/delete", follow_redirects=True).data
    response = client.post(
        f"{base}/{step.id}/move", data={"direction": "up"}, follow_redirects=True
    )
    assert b"Refused" in response.data


def test_requirement_page_shows_linked_test_cases(client, reqs, make_test_case):
    page = client.get(f"/requirements/{reqs.first.id}")
    assert b"No test cases are linked yet" in page.data
    assert f"/test-cases/new?requirement_id={reqs.first.id}".encode() in page.data
    test_case = _with_steps(make_test_case(), "Open page")
    page = client.get(f"/requirements/{reqs.first.id}")
    assert f"/test-cases/{test_case.id}".encode() in page.data
    assert b"1 step(s)" in page.data and b"Linked tests: 1" in page.data
    services.archive_test_case(test_case.id)
    page = client.get(f"/requirements/{reqs.first.id}")
    assert b"Archived" in page.data and b"Linked tests: 1" not in page.data


def test_sidebar_and_dashboard(client, make_test_case):
    make_test_case()
    page = client.get("/")
    assert b'href="/test-cases"' in page.data
    assert b"Test cases and steps" in page.data
