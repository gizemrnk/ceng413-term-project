"""Integration test of the demo flow, through the real pages.

The data (project, epic, requirement, test case with steps, active sprint) is set up with
the services. Then the run lifecycle goes through HTTP: a failing step turns the requirement
red on the sprint board at once, and a passing re-run turns it green.
"""

from types import SimpleNamespace

import pytest

from tracker.extensions import db
from tracker.models import TestRun
from tracker.requirements.services import create_requirement
from tracker.sprints import services as sprint_services
from tracker.test_cases import services as cases


@pytest.fixture
def demo(make_epic):
    epic = make_epic(title="Accounts")
    requirement = create_requirement(epic.project_id, epic.id, "Login")
    test_case = cases.create_test_case(epic.project_id, "Valid login", [requirement.id])
    cases.add_step(test_case.id, "Open the form", "Form is shown")
    cases.add_step(test_case.id, "Submit valid data", "Dashboard opens")
    sprint = sprint_services.create_sprint(epic.project_id, "Sprint 1")
    sprint_services.add_requirements(sprint.id, [requirement.id])
    sprint_services.change_state(sprint.id, "active")
    return SimpleNamespace(
        project=epic.project, requirement=requirement, test_case=test_case, sprint=sprint
    )


def board_column(client, sprint_id, label):
    """The HTML of one board column, to check which column a requirement is in."""
    html = client.get(f"/sprints/{sprint_id}/board").get_data(as_text=True)
    return html.split(f'aria-label="{label}"')[1].split("</section>")[0]


def start_run(client, test_case_id):
    url = f"/test-runs/start?test_case_id={test_case_id}"
    assert client.post(url, data={"executed_by": "QA"}).status_code == 302
    return db.session.query(TestRun).order_by(TestRun.id.desc()).first()


def record(client, run, results):
    for step, result in zip(run.step_results, results, strict=True):
        response = client.post(f"/test-runs/{run.id}/steps/{step.id}", data={"result": result})
        assert response.status_code == 302


def test_demo_flow(client, demo):
    sprint_id = demo.sprint.id
    # Linked test, nothing run yet: waiting for tests.
    assert "FR-1" in board_column(client, sprint_id, "Waiting for tests")

    # Step 1 passes, step 2 fails. The board changes before the run is completed.
    run = start_run(client, demo.test_case.id)
    record(client, run, ["passed", "failed"])
    assert "FR-1" in board_column(client, sprint_id, "Failed")
    assert "FR-1" not in board_column(client, sprint_id, "Waiting for tests")
    assert b"Failed" in client.get(f"/requirements/{demo.requirement.id}").data

    assert client.post(f"/test-runs/{run.id}/complete").status_code == 302
    assert "FR-1" in board_column(client, sprint_id, "Failed")

    # Fixed and re-run: everything passes, the requirement is verified.
    second = start_run(client, demo.test_case.id)
    record(client, second, ["passed", "passed"])
    assert client.post(f"/test-runs/{second.id}/complete").status_code == 302
    assert "FR-1" in board_column(client, sprint_id, "Verified")
    assert b"100% verified" in client.get(f"/sprints/{sprint_id}/board").data
    assert b"Valid login" in client.get(f"/traceability?project={demo.project.id}").data
    assert b"Test runs: 2 (0 in progress)" in client.get("/").data
