"""Sprint board: group the requirements of a sprint into status columns.

Pure functions without database access, so they are easy to unit test.

The column a requirement lands in comes from a ``status_of`` function. Until
the Test Execution module exists, ``planning_status`` is used: it only knows
whether a requirement has linked test cases. The Test Execution module
(FR-18 to FR-24) should pass its derived requirement status instead, using the
same keys as ``BOARD_COLUMNS`` (rules in PRODUCT.md "Status rules"):

* ``no_tests``: no linked test case (team decision)
* ``waiting``: some tests have not run yet
* ``failed``: any test of the requirement failed
* ``verified``: all tests of the requirement passed
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

# (key, label, tone for the status_badge macro)
BOARD_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("no_tests", "No tests", "secondary"),
    ("waiting", "Waiting for tests", "warning"),
    ("failed", "Failed", "danger"),
    ("verified", "Verified", "success"),
)
STATUS_KEYS = tuple(key for key, _, _ in BOARD_COLUMNS)


@dataclass
class BoardColumn:
    key: str
    label: str
    tone: str
    items: list = field(default_factory=list)


def planning_status(requirement) -> str:
    """Status known before any test has run: "no_tests" or "waiting".

    Archived test cases do not count (``active_test_cases`` on the model).
    """
    tests = getattr(requirement, "active_test_cases", requirement.test_cases)
    return "waiting" if tests else "no_tests"


def build_board(
    requirements: Iterable, status_of: Callable[[object], str] = planning_status
) -> list[BoardColumn]:
    """One column per status, in BOARD_COLUMNS order; input order kept inside a column."""
    columns = {key: BoardColumn(key, label, tone) for key, label, tone in BOARD_COLUMNS}
    for requirement in requirements:
        status = status_of(requirement)
        if status not in columns:
            raise ValueError(f"Unknown board status: {status!r}")
        columns[status].items.append(requirement)
    return list(columns.values())


def board_summary(columns: list[BoardColumn]) -> dict:
    """Counts per column, the total and the verified share in percent (0 when empty)."""
    counts = {column.key: len(column.items) for column in columns}
    total = sum(counts.values())
    verified = counts.get("verified", 0)
    return {
        "counts": counts,
        "total": total,
        "verified_percent": round(100 * verified / total) if total else 0,
    }
