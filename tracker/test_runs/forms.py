from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, TextAreaField
from wtforms.validators import AnyOf, DataRequired, Length, Optional

from tracker.forms import choices, coerce_optional_int
from tracker.test_runs.services import MAX_EXECUTOR, MAX_TEXT
from tracker.test_runs.status import RESULTS


class StartRunForm(FlaskForm):
    executed_by = StringField("Executed by", validators=[DataRequired(), Length(max=MAX_EXECUTOR)])
    sprint_id = SelectField(
        "Sprint",
        coerce=coerce_optional_int,
        description="Optional. Links the run to a sprint of this project.",
        validators=[Optional()],
    )
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=MAX_TEXT)])


class StepResultForm(FlaskForm):
    result = SelectField(
        "Result",
        choices=choices((value, value) for value in RESULTS),
        validators=[AnyOf(RESULTS)],
    )
    actual_result = TextAreaField("Actual result", validators=[Optional(), Length(max=MAX_TEXT)])


class RunFilterForm(FlaskForm):
    """GET filter form. Read-only, so it carries no CSRF token."""

    class Meta:
        csrf = False

    project = SelectField("Project", coerce=coerce_optional_int, validators=[Optional()])
    test_case = SelectField("Test case", coerce=coerce_optional_int, validators=[Optional()])
    sprint = SelectField("Sprint", coerce=coerce_optional_int, validators=[Optional()])
    state = SelectField(
        "State",
        choices=choices([("", "All states"), ("open", "In progress"), ("completed", "Completed")]),
        validators=[Optional()],
    )
