"""Derived status rules (Test Execution): pure rule tests and latest-run queries."""

from types import SimpleNamespace

import pytest

from tracker.extensions import db
from tracker.models import STEP_RESULTS, StepResult, TestRun
from tracker.requirements.services import create_requirement
from tracker.sprints import board
from tracker.test_cases import services as cases
from tracker.test_runs import services as runs
from tracker.test_runs import status

# --- pure rules (no database) ------------------------------------------------


@pytest.mark.parametrize(
    "results",
    [
        ["failed"],
        ["passed", "failed"],
        ["failed", "not_run"],
        ["not_run", "failed", "passed"],
    ],
)
def test_rule_1_any_failed_step_fails_the_test_case(results):
    assert status.derive_test_case_status(results) == "failed"


@pytest.mark.parametrize("results", [["passed"], ["passed", "passed", "passed"]])
def test_rule_2_all_steps_passed_passes_the_test_case(results):
    assert status.derive_test_case_status(results) == "passed"


@pytest.mark.parametrize(
    "results", [[], ["not_run"], ["not_run", "not_run"], ["passed", "not_run"]]
)
def test_test_case_without_a_complete_pass_is_not_run(results):
    # Includes the edge case of a test case with no steps at all.
    assert status.derive_test_case_status(results) == "not_run"


@pytest.mark.parametrize("statuses", [["passed"], ["passed", "passed", "passed"]])
def test_rule_3_all_test_cases_passed_verifies_the_requirement(statuses):
    assert status.derive_requirement_status(statuses) == "verified"


@pytest.mark.parametrize(
    "statuses",
    [
        ["failed"],
        ["passed", "failed"],
        ["failed", "not_run"],
        ["not_run", "passed", "failed"],
    ],
)
def test_rule_4_any_failed_test_case_fails_the_requirement(statuses):
    assert status.derive_requirement_status(statuses) == "failed"


@pytest.mark.parametrize("statuses", [["not_run"], ["not_run", "not_run"], ["passed", "not_run"]])
def test_rule_5_unrun_tests_without_failures_keep_the_requirement_waiting(statuses):
    assert status.derive_requirement_status(statuses) == "waiting"


def test_requirement_without_test_cases_has_no_tests():
    assert status.derive_requirement_status([]) == "no_tests"


def test_rules_accept_any_iterable():
    assert status.derive_test_case_status(result for result in ("passed", "passed")) == "passed"
    assert status.derive_requirement_status(iter(["passed", "failed"])) == "failed"


def test_unknown_values_are_rejected():
    with pytest.raises(ValueError, match="step result"):
        status.derive_test_case_status(["passed", "blocked"])
    with pytest.raises(ValueError, match="test case status"):
        status.derive_requirement_status(["verified"])
    with pytest.raises(ValueError):
        status.derive_requirement_status([None])


def test_status_values_match_the_rest_of_the_app():
    assert set(status.RESULTS) == set(STEP_RESULTS)
    possible = [[], ["failed"], ["passed"], ["not_run"]]
    outputs = {status.derive_requirement_status(statuses) for statuses in possible}
    assert outputs == set(board.STATUS_KEYS)


# --- latest runs read from the database ----------------------------------------


@pytest.fixture
def login(make_epic):
    """One epic with one requirement."""
    epic = make_epic()
    requirement = create_requirement(epic.project_id, epic.id, "Login")
    return SimpleNamespace(project=epic.project, epic=epic, requirement=requirement)


@pytest.fixture
def make_case(login):
    def factory(title="Valid login", steps=2, requirements=None):
        ids = [req.id for req in (requirements or [login.requirement])]
        test_case = cases.create_test_case(login.project.id, title, ids)
        for number in range(1, steps + 1):
            cases.add_step(test_case.id, f"Step {number}", f"Step {number} works")
        return cases.get_test_case(test_case.id)

    return factory


def record_run(test_case, results, completed=False):
    """A run with its step results copied from the test case, like a real execution."""
    run = TestRun(test_case_id=test_case.id, executed_by="QA")
    for step, result in zip(test_case.steps, results, strict=True):
        run.step_results.append(
            StepResult(
                test_step_id=step.id,
                step_position=step.position,
                step_action=step.action,
                result=result,
            )
        )
    if completed:
        run.completed_at = db.func.now()
    db.session.add(run)
    db.session.commit()
    return run


def requirement_status(requirement):
    return runs.requirement_statuses([requirement])[requirement.id]


def test_requirement_without_tests_has_no_tests(login):
    assert requirement_status(login.requirement) == "no_tests"


def test_test_case_never_run_is_not_run(login, make_case):
    case = make_case()
    assert runs.case_statuses([case]) == {case.id: "not_run"}
    assert requirement_status(login.requirement) == "waiting"


def test_test_case_without_steps_is_not_run(login, make_case):
    case = make_case(steps=0)
    assert runs.case_statuses([case]) == {case.id: "not_run"}
    assert requirement_status(login.requirement) == "waiting"


def test_in_progress_run_counts_as_soon_as_a_step_is_recorded(login, make_case):
    case = make_case(steps=2)
    run = record_run(case, ["not_run", "not_run"])
    assert requirement_status(login.requirement) == "waiting"

    run.step_results[0].result = "passed"
    db.session.commit()
    assert requirement_status(login.requirement) == "waiting"

    run.step_results[1].result = "passed"
    db.session.commit()
    assert requirement_status(login.requirement) == "verified"

    run.step_results[1].result = "failed"
    db.session.commit()
    assert requirement_status(login.requirement) == "failed"
    # The run was never completed: the status did not wait for that.
    assert run.completed_at is None


def test_latest_run_replaces_an_older_one(login, make_case):
    case = make_case()
    record_run(case, ["failed", "not_run"], completed=True)
    assert requirement_status(login.requirement) == "failed"
    record_run(case, ["passed", "passed"], completed=True)
    assert requirement_status(login.requirement) == "verified"
    # A re-test that has just started is the latest run: nothing is verified yet.
    record_run(case, ["not_run", "not_run"])
    assert requirement_status(login.requirement) == "waiting"


def test_latest_runs_picks_the_highest_run_id_per_test_case(make_case):
    first, second = make_case("A"), make_case("B")
    record_run(first, ["passed", "passed"], completed=True)
    newest_first = record_run(first, ["failed", "passed"])
    only_second = record_run(second, ["passed", "not_run"])
    latest = runs.latest_runs([first.id, second.id, 424242])
    assert {case_id: run.id for case_id, run in latest.items()} == {
        first.id: newest_first.id,
        second.id: only_second.id,
    }
    assert runs.latest_runs([]) == {}


@pytest.mark.parametrize(
    ("first_results", "second_results", "expected"),
    [
        (["passed", "passed"], ["passed", "passed"], "verified"),
        (["passed", "passed"], ["failed", "passed"], "failed"),
        (["failed", "passed"], None, "failed"),
        (["passed", "passed"], None, "waiting"),
        (["passed", "passed"], ["passed", "not_run"], "waiting"),
    ],
)
def test_requirement_rules_from_recorded_runs(
    login, make_case, first_results, second_results, expected
):
    first, second = make_case("First"), make_case("Second")
    record_run(first, first_results)
    if second_results is not None:
        record_run(second, second_results)
    assert requirement_status(login.requirement) == expected


def test_archived_test_cases_do_not_count(login, make_case):
    good, bad = make_case("Good"), make_case("Bad")
    record_run(good, ["passed", "passed"])
    record_run(bad, ["failed", "passed"])
    assert requirement_status(login.requirement) == "failed"
    cases.archive_test_case(bad.id)
    assert requirement_status(login.requirement) == "verified"
    cases.archive_test_case(good.id)
    assert requirement_status(login.requirement) == "no_tests"


def test_one_test_case_counts_for_every_linked_requirement(login, make_case):
    logout = create_requirement(login.project.id, login.epic.id, "Logout")
    case = make_case(requirements=[login.requirement, logout])
    record_run(case, ["passed", "failed"])
    statuses = runs.requirement_statuses([login.requirement, logout])
    assert statuses == {login.requirement.id: "failed", logout.id: "failed"}


def test_statuses_plug_into_the_sprint_board(login, make_case):
    logout = create_requirement(login.project.id, login.epic.id, "Logout")
    case = make_case()
    record_run(case, ["passed", "failed"])
    requirements = [login.requirement, logout]
    statuses = runs.requirement_statuses(requirements)
    columns = board.build_board(requirements, status_of=lambda req: statuses[req.id])
    keys = {column.key: [req.key for req in column.items] for column in columns}
    assert keys == {"no_tests": ["FR-2"], "waiting": [], "failed": ["FR-1"], "verified": []}
