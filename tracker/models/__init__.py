"""All database models. Import from here so every table is registered for migrations.

Traceability chain: Epic -> Requirement -> TestCase -> TestStep -> StepResult.
"""

from tracker.models.base import PRIORITIES, SPRINT_STATES, STEP_RESULTS
from tracker.models.epic import Epic
from tracker.models.project import Project
from tracker.models.requirement import AcceptanceCriterion, Requirement
from tracker.models.sprint import Sprint, sprint_requirements
from tracker.models.test_case import TestCase, TestStep, test_case_requirements
from tracker.models.test_run import StepResult, TestRun

__all__ = [
    "PRIORITIES",
    "SPRINT_STATES",
    "STEP_RESULTS",
    "AcceptanceCriterion",
    "Epic",
    "Project",
    "Requirement",
    "Sprint",
    "StepResult",
    "TestCase",
    "TestRun",
    "TestStep",
    "sprint_requirements",
    "test_case_requirements",
]
