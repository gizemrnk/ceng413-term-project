"""Derived test statuses: pure functions without database access.

Nothing here is stored. A test case status comes from the step results of its
latest run; a requirement status comes from the statuses of its active test
cases (PRODUCT.md "Status rules"):

* any step failed                       -> test case "failed"
* all steps passed                      -> test case "passed"
* otherwise (no steps, or some not run) -> test case "not_run"

* no active test case                   -> requirement "no_tests"
* any test case failed                  -> requirement "failed"
* all test cases passed                 -> requirement "verified"
* otherwise (some not run yet)          -> requirement "waiting"

The requirement keys are the sprint board columns (``sprints/board.py``).
"""

from __future__ import annotations

from collections.abc import Iterable

# Step result and test case status values (same as ``models.STEP_RESULTS``).
NOT_RUN = "not_run"
PASSED = "passed"
FAILED = "failed"
RESULTS = (NOT_RUN, PASSED, FAILED)

# Requirement status keys (same as ``board.STATUS_KEYS``).
NO_TESTS = "no_tests"
WAITING = "waiting"
VERIFIED = "verified"


def _checked(values: Iterable[str], what: str) -> list[str]:
    """The values as a list; an unknown value is a programming error, not a status."""
    items = list(values)
    for value in items:
        if value not in RESULTS:
            raise ValueError(f"Unknown {what}: {value!r}")
    return items


def derive_test_case_status(step_results: Iterable[str]) -> str:
    """Status of a test case from the step results of its latest run."""
    results = _checked(step_results, "step result")
    if FAILED in results:
        return FAILED
    if results and all(result == PASSED for result in results):
        return PASSED
    return NOT_RUN


def derive_requirement_status(test_case_statuses: Iterable[str]) -> str:
    """Status of a requirement from the statuses of its active test cases."""
    statuses = _checked(test_case_statuses, "test case status")
    if not statuses:
        return NO_TESTS
    if FAILED in statuses:
        return FAILED
    if all(status == PASSED for status in statuses):
        return VERIFIED
    return WAITING
