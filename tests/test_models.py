"""Database structure: traceability chain, integrity rules and constraints."""

import pytest
from sqlalchemy.exc import IntegrityError

from tracker.extensions import db
from tracker.keys import next_key
from tracker.models import (
    AcceptanceCriterion,
    Epic,
    Project,
    Requirement,
    Sprint,
    StepResult,
    TestCase,
    TestRun,
    TestStep,
)


def build_chain():
    project = Project(name="Shop")
    epic = Epic(project=project, key="EP-1", title="Checkout", priority="high")
    requirement = Requirement(project=project, epic=epic, key="FR-1", title="Pay by card")
    requirement.acceptance_criteria.append(AcceptanceCriterion(position=1, text="Card accepted"))
    test_case = TestCase(project=project, key="TC-1", title="Valid card")
    test_case.requirements.append(requirement)
    test_case.steps.extend(
        [
            TestStep(position=1, action="Open checkout", expected_result="Form shown"),
            TestStep(position=2, action="Pay", expected_result="Receipt shown"),
        ]
    )
    sprint = Sprint(project=project, name="Sprint 1")
    sprint.requirements.append(requirement)
    run = TestRun(test_case=test_case, sprint=sprint, executed_by="qa")
    db.session.add_all([project, run])
    db.session.flush()
    for step in test_case.steps:
        run.step_results.append(
            StepResult(
                test_step=step,
                step_position=step.position,
                step_action=step.action,
                step_expected_result=step.expected_result,
                result="passed" if step.position == 1 else "failed",
            )
        )
    db.session.commit()
    return project, epic, requirement, test_case, sprint, run


def test_traceability_chain(app):
    _, epic, requirement, test_case, sprint, run = build_chain()
    result = run.step_results[-1]
    # result -> step -> test case -> requirement -> epic
    assert result.test_step.test_case.requirements[0].epic is epic
    assert requirement.test_cases == [test_case]
    assert requirement.sprints == [sprint]
    assert [s.position for s in test_case.steps] == [1, 2]
    assert [r.result for r in run.step_results] == ["passed", "failed"]


def test_step_results_keep_history_when_step_is_deleted(app):
    *_, test_case, _, run = build_chain()
    step = test_case.steps[0]
    db.session.delete(step)
    db.session.commit()
    db.session.expire_all()
    first = db.session.get(TestRun, run.id).step_results[0]
    assert first.test_step_id is None
    assert first.step_action == "Open checkout"


def test_projects_with_children_cannot_be_deleted(app):
    project, *_ = build_chain()
    db.session.delete(project)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_requirement_linked_to_test_cannot_be_deleted(app):
    _, _, requirement, *_ = build_chain()
    db.session.execute(db.delete(AcceptanceCriterion))
    with pytest.raises(IntegrityError):
        db.session.execute(db.delete(Requirement).where(Requirement.id == requirement.id))
    db.session.rollback()


@pytest.mark.parametrize(
    "factory",
    [
        lambda p: Epic(project=p, key="EP-9", title="x", priority="urgent"),
        lambda p: Sprint(project=p, name="s", state="paused"),
    ],
)
def test_check_constraints(app, factory):
    project = Project(name="Checks")
    db.session.add(factory(project))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_sprint_dates_must_be_ordered(app):
    from datetime import date

    db.session.add(
        Sprint(
            project=Project(name="Dates"),
            name="s",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 1),
        )
    )
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_step_positions_can_be_swapped_in_one_transaction(app):
    *_, test_case, _, _ = build_chain()
    first, second = test_case.steps
    first.position, second.position = 2, 1
    db.session.commit()  # deferred unique constraint is checked here
    db.session.expire_all()
    assert [s.action for s in db.session.get(TestCase, test_case.id).steps] == [
        "Pay",
        "Open checkout",
    ]


def test_duplicate_step_positions_are_rejected(app):
    *_, test_case, _, _ = build_chain()
    test_case.steps[1].position = 1
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_next_key_kinds(app):
    project = Project(name="Keys")
    db.session.add(project)
    db.session.commit()
    assert next_key(project.id, "test_case") == "TC-1"
    assert next_key(project.id, "requirement") == "FR-1"
    assert next_key(project.id, "test_case") == "TC-2"
    db.session.commit()
    assert db.session.get(Project, project.id).test_case_seq == 2
