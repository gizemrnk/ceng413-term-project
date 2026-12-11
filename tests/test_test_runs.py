"""Test Execution: start a run, record step results, complete it, history and pages."""

from types import SimpleNamespace

import pytest

from tracker.errors import NotFoundError, ServiceError
from tracker.extensions import db
from tracker.models import TestRun
from tracker.projects.services import archive_project
from tracker.requirements.services import create_requirement
from tracker.sprints import services as sprint_services
from tracker.test_cases import services as cases
from tracker.test_runs import services
from tracker.ui import requirement_status_meta, result_meta


@pytest.fixture
def login(make_epic):
    """One epic with one requirement."""
    epic = make_epic()
    requirement = create_requirement(epic.project_id, epic.id, "Login")
    return SimpleNamespace(project=epic.project, epic=epic, requirement=requirement)


@pytest.fixture
def make_case(login):
    def factory(title="Valid login", steps=2):
        test_case = cases.create_test_case(login.project.id, title, [login.requirement.id])
        for number in range(1, steps + 1):
            cases.add_step(test_case.id, f"Step {number}", f"Step {number} works")
        return cases.get_test_case(test_case.id)

    return factory


@pytest.fixture
def case(make_case):
    return make_case()


def start(test_case, executed_by="QA", **kwargs):
    return services.start_run(test_case.id, executed_by, **kwargs)


def record_all(run, result="passed"):
    for step in list(run.step_results):
        services.record_step_result(run.id, step.id, result)


def requirement_status(requirement):
    return services.requirement_statuses([requirement])[requirement.id]


# --- start (services) ----------------------------------------------------------


def test_start_run_copies_the_steps(case):
    run = start(case, "  Ayse ", notes=" first pass ")
    assert (run.executed_by, run.notes, run.sprint_id, run.completed_at) == (
        "Ayse",
        "first pass",
        None,
        None,
    )
    assert [
        (s.step_position, s.step_action, s.step_expected_result, s.result) for s in run.step_results
    ] == [
        (1, "Step 1", "Step 1 works", "not_run"),
        (2, "Step 2", "Step 2 works", "not_run"),
    ]
    assert [s.test_step_id for s in run.step_results] == [step.id for step in case.steps]


def test_start_run_with_a_sprint(login, case):
    sprint = sprint_services.create_sprint(login.project.id, "Sprint 1")
    assert start(case, sprint_id=sprint.id).sprint_id == sprint.id


def test_start_run_sprint_rules(login, case, make_project):
    elsewhere = sprint_services.create_sprint(make_project("Other").id, "Elsewhere")
    done = sprint_services.create_sprint(login.project.id, "Done")
    sprint_services.change_state(done.id, "active")
    sprint_services.change_state(done.id, "completed")
    with pytest.raises(ServiceError, match="project"):
        start(case, sprint_id=elsewhere.id)
    with pytest.raises(ServiceError, match="project"):
        start(case, sprint_id=424242)
    with pytest.raises(ServiceError, match="Completed sprints"):
        start(case, sprint_id=done.id)
    assert db.session.query(TestRun).count() == 0


def test_start_run_field_rules(make_case):
    case = make_case()
    with pytest.raises(ServiceError, match="required"):
        start(case, "   ")
    with pytest.raises(ServiceError, match="limited"):
        start(case, "x" * 121)
    with pytest.raises(ServiceError, match="limited"):
        start(case, notes="x" * 5001)
    assert db.session.query(TestRun).count() == 0


def test_start_run_needs_steps(make_case):
    empty = make_case("No steps", steps=0)
    assert "at least one step" in services.start_block_reason(empty)
    with pytest.raises(ServiceError, match="at least one step"):
        start(empty)


def test_start_run_refused_for_archived_test_case_and_project(login, make_case):
    archived = make_case("Archived")
    cases.archive_test_case(archived.id)
    with pytest.raises(ServiceError, match="Archived test cases"):
        start(archived)
    other = make_case("Other")
    archive_project(login.project.id)
    with pytest.raises(ServiceError, match="Archived projects"):
        start(other)
    with pytest.raises(NotFoundError):
        services.start_run(424242, "QA")


def test_only_one_run_in_progress_per_test_case(case):
    assert services.open_run(case.id) is None
    run = start(case)
    assert services.open_run(case.id).id == run.id
    with pytest.raises(ServiceError, match="already has a run in progress"):
        start(case)
    record_all(run)
    services.complete_run(run.id)
    assert services.open_run(case.id) is None
    assert start(case).id != run.id


def test_available_sprints_leave_out_completed_and_foreign_ones(login, case, make_project):
    sprint_services.create_sprint(login.project.id, "Open")
    done = sprint_services.create_sprint(login.project.id, "Done")
    sprint_services.change_state(done.id, "active")
    sprint_services.change_state(done.id, "completed")
    sprint_services.create_sprint(make_project("Other").id, "Elsewhere")
    assert [s.name for s in services.available_sprints(case)] == ["Open"]


# --- record and complete (services) --------------------------------------------


def test_record_step_results(case):
    run = start(case)
    first, second = run.step_results
    services.record_step_result(run.id, first.id, "passed", "  Form shown ")
    services.record_step_result(run.id, second.id, "failed", "Error 500")
    db.session.expire_all()
    first, second = services.get_run(run.id).step_results
    assert (first.result, first.actual_result) == ("passed", "Form shown")
    assert (second.result, second.actual_result) == ("failed", "Error 500")

    services.record_step_result(run.id, second.id, "not_run")  # reset
    db.session.expire_all()
    second = services.get_run(run.id).step_results[1]
    assert (second.result, second.actual_result) == ("not_run", None)

    with pytest.raises(ServiceError, match="Unknown result"):
        services.record_step_result(run.id, first.id, "blocked")
    with pytest.raises(ServiceError, match="limited"):
        services.record_step_result(run.id, first.id, "passed", "x" * 5001)


def test_step_result_must_belong_to_the_run(make_case):
    run_a, run_b = start(make_case("A")), start(make_case("B"))
    foreign = run_b.step_results[0].id
    with pytest.raises(NotFoundError):
        services.record_step_result(run_a.id, foreign, "passed")
    with pytest.raises(NotFoundError):
        services.record_step_result(424242, foreign, "passed")
    with pytest.raises(NotFoundError):
        services.get_step_result(run_a.id, 424242)
    with pytest.raises(NotFoundError):
        services.get_run(424242)


def test_status_follows_every_recorded_step_before_completion(login, case):
    assert requirement_status(login.requirement) == "waiting"
    run = start(case)
    first, second = run.step_results
    services.record_step_result(run.id, first.id, "passed")
    assert requirement_status(login.requirement) == "waiting"
    services.record_step_result(run.id, second.id, "passed")
    assert requirement_status(login.requirement) == "verified"
    services.record_step_result(run.id, second.id, "failed")
    assert requirement_status(login.requirement) == "failed"
    assert services.get_run(run.id).completed_at is None


def test_complete_run(case):
    run = start(case)
    first, second = run.step_results
    services.record_step_result(run.id, first.id, "passed")
    with pytest.raises(ServiceError, match="1 still not run"):
        services.complete_run(run.id)
    services.record_step_result(run.id, second.id, "failed")
    done = services.complete_run(run.id)
    assert done.completed_at is not None
    assert services.run_block_reason(done) is not None
    with pytest.raises(ServiceError, match="read-only history"):
        services.record_step_result(run.id, first.id, "failed")
    with pytest.raises(ServiceError, match="read-only history"):
        services.complete_run(run.id)


def test_archived_test_case_freezes_its_open_run(case):
    run = start(case)
    step = run.step_results[0]
    cases.archive_test_case(case.id)
    with pytest.raises(ServiceError, match="Archived test cases"):
        services.record_step_result(run.id, step.id, "passed")
    with pytest.raises(ServiceError, match="Archived test cases"):
        services.complete_run(run.id)
    cases.restore_test_case(case.id)
    services.record_step_result(run.id, step.id, "passed")


def test_archived_project_freezes_its_open_run(login, case):
    run = start(case)
    step = run.step_results[0]
    archive_project(login.project.id)
    with pytest.raises(ServiceError, match="Archived projects"):
        services.record_step_result(run.id, step.id, "passed")


def test_summarize(case):
    run = start(case)
    first, _second = run.step_results
    services.record_step_result(run.id, first.id, "failed")
    summary = services.summarize(services.get_run(run.id))
    assert (summary.outcome, summary.recorded, summary.total) == ("failed", 1, 2)


# --- history (services) ----------------------------------------------------------


def test_list_runs_filters_and_order(login, make_case, make_project, make_epic):
    first, second = make_case("First"), make_case("Second")
    sprint = sprint_services.create_sprint(login.project.id, "Sprint 1")
    run1 = start(first)
    record_all(run1)
    services.complete_run(run1.id)
    run2 = start(first, sprint_id=sprint.id)
    run3 = start(second)
    other_epic = make_epic(make_project("Other"), "Elsewhere")
    other_req = create_requirement(other_epic.project_id, other_epic.id, "Foreign")
    other_case = cases.create_test_case(other_epic.project_id, "Foreign test", [other_req.id])
    cases.add_step(other_case.id, "Do it")
    run4 = start(cases.get_test_case(other_case.id))

    def ids(**kwargs):
        return [run.id for run in services.list_runs(services.RunFilter(**kwargs))]

    assert ids() == [run4.id, run3.id, run2.id, run1.id]
    assert ids(project_id=login.project.id) == [run3.id, run2.id, run1.id]
    assert ids(test_case_id=first.id) == [run2.id, run1.id]
    assert ids(sprint_id=sprint.id) == [run2.id]
    assert ids(state="open") == [run4.id, run3.id, run2.id]
    assert ids(state="completed") == [run1.id]
    archive_project(other_epic.project_id)
    assert run4.id not in ids()


def test_badge_helpers():
    assert result_meta("failed") == ("Failed", "danger")
    assert result_meta("passed") == ("Passed", "success")
    assert result_meta("odd") == ("odd", "secondary")
    assert result_meta(None) == ("", "secondary")
    assert requirement_status_meta("waiting") == ("Waiting for tests", "warning")
    assert requirement_status_meta("verified") == ("Verified", "success")
    assert requirement_status_meta("odd") == ("odd", "secondary")


# --- pages -----------------------------------------------------------------------


def test_start_page_creates_a_run(client, case):
    url = f"/test-runs/start?test_case_id={case.id}"
    page = client.get(url)
    assert page.status_code == 200
    assert b"Executed by" in page.data and b"2 step(s)" in page.data

    response = client.post(url, data={"executed_by": "QA Lead", "sprint_id": "", "notes": "Smoke"})
    assert response.status_code == 302
    run = db.session.query(TestRun).one()
    assert response.headers["Location"].endswith(f"/test-runs/{run.id}")
    assert (run.executed_by, run.notes) == ("QA Lead", "Smoke")


def test_start_page_errors_and_redirects(client, make_case):
    case = make_case()
    url = f"/test-runs/start?test_case_id={case.id}"
    response = client.post(url, data={"executed_by": ""})
    assert response.status_code == 200 and b"is-invalid" in response.data
    assert db.session.query(TestRun).count() == 0

    assert client.get("/test-runs/start").status_code == 404
    assert client.get("/test-runs/start?test_case_id=424242").status_code == 404

    empty = make_case("Empty", steps=0)
    response = client.get(f"/test-runs/start?test_case_id={empty.id}", follow_redirects=True)
    assert b"at least one step" in response.data

    run = start(case)
    response = client.get(url, follow_redirects=True)
    assert b"already has a run in progress" in response.data
    assert f"Run #{run.id}".encode() in response.data


def test_run_page_records_results_and_shows_the_live_requirement_status(client, login, case):
    run = start(case, "QA")
    first, second = run.step_results
    first_id, second_id = first.id, second.id
    detail = f"/test-runs/{run.id}"

    page = client.get(detail)
    assert page.status_code == 200
    for text in (b"Step 1", b"Step 2 works", b"Pass", b"Complete run", b"FR-1"):
        assert text in page.data
    assert b"Waiting for tests" in page.data

    response = client.post(
        f"{detail}/steps/{first_id}",
        data={"result": "passed", "actual_result": "Form shown"},
        follow_redirects=True,
    )
    assert b"Step 1 recorded as Passed" in response.data
    response = client.post(
        f"{detail}/steps/{second_id}", data={"result": "failed", "actual_result": "Error 500"}
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"{detail}#step-{second_id}")

    page = client.get(detail)
    assert b"Failed" in page.data and b"Waiting for tests" not in page.data
    assert b"Error 500" in page.data
    db.session.expire_all()
    assert requirement_status(login.requirement) == "failed"

    response = client.post(f"{detail}/steps/{first_id}", data={"result": "blocked"})
    assert response.status_code == 302
    assert b"Choose Pass, Fail or Reset" in client.get(detail).data
    assert client.post(f"{detail}/steps/424242", data={"result": "passed"}).status_code == 404
    assert client.post("/test-runs/424242/steps/1", data={"result": "passed"}).status_code == 404


def test_run_page_complete_and_read_only(client, case):
    run = start(case)
    first, second = run.step_results
    first_id, second_id = first.id, second.id
    detail = f"/test-runs/{run.id}"
    client.post(f"{detail}/steps/{first_id}", data={"result": "passed", "actual_result": "Shown"})

    response = client.post(f"{detail}/complete", follow_redirects=True)
    assert b"1 still not run" in response.data
    client.post(f"{detail}/steps/{second_id}", data={"result": "passed"})
    response = client.post(f"{detail}/complete", follow_redirects=True)
    assert b"Run completed" in response.data

    page = client.get(detail)
    assert b"read-only" in page.data and b"Shown" in page.data
    assert b'value="passed"' not in page.data and b"Complete run" not in page.data
    response = client.post(
        f"{detail}/steps/{first_id}", data={"result": "failed"}, follow_redirects=True
    )
    assert b"read-only history" in response.data
    assert client.get("/test-runs/424242").status_code == 404
    assert client.post("/test-runs/424242/complete").status_code == 404


def test_history_page(client, case):
    assert b"No test runs yet" in client.get("/test-runs").data
    run = start(case, "Dilek")
    page = client.get("/test-runs")
    assert f"Run #{run.id}".encode() in page.data
    assert b"TC-1" in page.data and b"Dilek" in page.data and b"In progress" in page.data
    assert f"Run #{run.id}".encode() in client.get(f"/test-runs?test_case={case.id}").data
    assert b"No matching test runs" in client.get("/test-runs?state=completed").data
    assert client.get("/test-runs?project=abc").status_code == 200
    assert client.get(f"/test-runs?project={case.project_id}&sprint=1").status_code == 200


def test_service_errors_are_shown_as_messages(client, make_case, monkeypatch):
    running, idle = make_case("Running"), make_case("Idle")
    run = start(running)
    step_id = run.step_results[0].id

    def refuse(*_args, **_kwargs):
        raise ServiceError("Refused by a rule.")

    for name in ("start_run", "record_step_result", "complete_run"):
        monkeypatch.setattr(services, name, refuse)
    page = client.post(f"/test-runs/start?test_case_id={idle.id}", data={"executed_by": "QA"})
    assert page.status_code == 200 and b"Refused" in page.data
    base = f"/test-runs/{run.id}"
    response = client.post(
        f"{base}/steps/{step_id}", data={"result": "passed"}, follow_redirects=True
    )
    assert b"Refused" in response.data
    assert b"Refused" in client.post(f"{base}/complete", follow_redirects=True).data


def test_test_case_page_offers_run_or_continue(client, case, make_case):
    page = client.get(f"/test-cases/{case.id}")
    assert b"Run test" in page.data
    assert f"/test-runs/start?test_case_id={case.id}".encode() in page.data
    assert f"/test-runs?test_case={case.id}".encode() in page.data
    run = start(case)
    page = client.get(f"/test-cases/{case.id}")
    assert b"Continue run" in page.data and f"/test-runs/{run.id}".encode() in page.data
    empty = make_case("Empty", steps=0)
    assert b"Run test" not in client.get(f"/test-cases/{empty.id}").data


def test_sidebar_links_to_test_runs(client):
    page = client.get("/")
    assert b'href="/test-runs"' in page.data
