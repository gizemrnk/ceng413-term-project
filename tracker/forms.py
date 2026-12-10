"""Form helpers shared by several modules."""

from __future__ import annotations

from wtforms import SelectField
from wtforms.fields.choices import SelectChoice

from tracker.models import PRIORITIES


def choices(pairs) -> list[SelectChoice]:
    """Build SelectField choices from (value, label) pairs (WTForms 3.3+ API)."""
    return [SelectChoice(value, label) for value, label in pairs]


PRIORITY_CHOICES = choices((value, value.capitalize()) for value in PRIORITIES)


def coerce_optional_int(value):
    """SelectField coercion that maps an empty choice to None."""
    if value in (None, "", "None"):
        return None
    return int(value)


class PrioritySelectField(SelectField):
    def __init__(self, label="Priority", **kwargs):
        kwargs.setdefault("choices", PRIORITY_CHOICES)
        kwargs.setdefault("default", "medium")
        super().__init__(label, **kwargs)
