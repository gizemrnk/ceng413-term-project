"""Traceability tree (FR-24), the test execution dashboard numbers and derived badges."""

from types import SimpleNamespace

import pytest

from tracker.extensions import db
from tracker.requirements.services import create_requirement
from tracker.test_cases import services as cases
from tracker.test_runs import services, traceability


@pytest.fixture
def chain(make_epic):
    """Epic -> requirement -> test case with two steps, never run."""
    epic = make_epic(title="Accounts")
    requirement = create_requirement(epic.project_id, epic.id, "Login")
    test_case = cases.create_test_case(epic.project_id, "Valid login", [requirement.id])
    cases.add_step(test_case.id, "Open the form", "Form is shown")
    cases.add_step(test_case.id, "Submit", "Dashboard opens")
    return SimpleNamespace(project=epic.project, epic=epic, requirement=requirement, case=test_case)


def run_with(chain, results, complete=False):
    """Start a run and record the results. A test case can have only one open run at a time."""
    run = services.start_run(chain.case.id, "QA")
    for step, result in zip(run.step_results, results, strict=True):
        services.record_step_result(run.id, step.id, result)
    if complete:
        services.complete_run(run.id)
    return run


def only_nodes(project_id):
    tree = traceability.build_tree(project_id)
    epic = tree[0]
    requirement = epic.requirements[0]
    return epic, requirement, requirement.cases[0]


def test_tree_before_any_run(chain):
    _, requirement, case = only_nodes(chain.project.id)
    assert requirement.status == "waiting"
    assert case.status == "not_run" and case.run is None
    assert [(s.position, s.result) for s in case.steps] == [(1, "not_run"), (2, "not_run")]


def test_tree_follows_the_latest_run_before_completion(chain):
    run_with(chain, ["passed", "failed"])
    _, requirement, case = only_nodes(chain.project.id)
    assert requirement.status == "failed"
    assert case.status == "failed"
    assert case.run.completed_at is None
    assert [s.result for s in case.steps] == ["passed", "failed"]


def test_tree_verified_after_a_passing_rerun(chain):
    run_with(chain, ["passed", "failed"], complete=True)
    run_with(chain, ["passed", "passed"])  # the re-run counts before it is completed
    _, requirement, case = only_nodes(chain.project.id)
    assert (requirement.status, case.status) == ("verified", "passed")


def test_tree_skips_archived_items_and_counts_statuses(chain):
    empty = create_requirement(chain.project.id, chain.epic.id, "No tests yet")
    hidden = create_requirement(chain.project.id, chain.epic.id, "Hidden")
    hidden.archived_at = db.func.now()
    db.session.commit()
    tree = traceability.build_tree(chain.project.id)
    assert [r.requirement.id for r in tree[0].requirements] == [chain.requirement.id, empty.id]
    assert traceability.count_by_status(tree) == {
        "no_tests": 1,
        "waiting": 1,
        "failed": 0,
        "verified": 0,
    }


def test_traceability_page(client, chain):
    run_with(chain, ["passed", "failed"])
    page = client.get(f"/traceability?project={chain.project.id}")
    assert page.status_code == 200
    for text in (b"Accounts", b"FR-1", b"Valid login", b"Open the form", b"in progress"):
        assert text in page.data
    assert b"Failed" in page.data
    # An unknown project falls back to the first active project.
    assert b"Valid login" in client.get("/traceability?project=9999").data
    assert b"Valid login" in client.get("/traceability").data


def test_traceability_page_without_projects(client):
    assert b"No active project" in client.get("/traceability").data


def test_derived_badges_on_requirement_pages(client, chain):
    assert b"Waiting for tests" in client.get(f"/requirements/{chain.requirement.id}").data
    run_with(chain, ["failed", "not_run"])
    detail = client.get(f"/requirements/{chain.requirement.id}")
    assert b"Failed" in detail.data and b"Linked tests: 1" in detail.data
    assert b"Failed" in client.get("/requirements").data
    assert b"Failed" in client.get(f"/epics/{chain.epic.id}").data


def test_test_case_pages_show_the_latest_result(client, chain):
    assert b"Never run" in client.get(f"/test-cases/{chain.case.id}").data
    run_with(chain, ["passed", "failed"])
    detail = client.get(f"/test-cases/{chain.case.id}")
    assert b"Latest result" in detail.data and b"Failed" in detail.data
    assert b"Run #1 (in progress)" in detail.data
    listing = client.get("/test-cases")
    assert b"Last result" in listing.data and b"Failed" in listing.data


def test_dashboard_execution_numbers(client, chain):
    page = client.get("/")
    assert b"Test execution" in page.data and b"Test runs: 0 (0 in progress)" in page.data
    run_with(chain, ["passed", "passed"], complete=True)
    services.start_run(chain.case.id, "QA")  # a second run, still in progress
    page = client.get("/")
    assert b"Test runs: 2 (1 in progress)" in page.data
    assert b"Run #2" in page.data
