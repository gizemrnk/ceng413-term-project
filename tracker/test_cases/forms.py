from flask_wtf import FlaskForm
from wtforms import BooleanField, SelectField, SelectMultipleField, StringField, TextAreaField
from wtforms.validators import AnyOf, DataRequired, Length, Optional

from tracker.forms import choices, coerce_optional_int
from tracker.test_cases.services import MAX_TITLE, MOVE_DIRECTIONS


class TestCaseForm(FlaskForm):
    __test__ = False  # not a pytest test class

    project_id = SelectField("Project", coerce=int, validators=[DataRequired()])
    title = StringField("Title", validators=[DataRequired(), Length(max=MAX_TITLE)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=10000)])
    preconditions = TextAreaField(
        "Preconditions",
        description="What must be true before the first step, e.g. test data or a logged-in user.",
        validators=[Optional(), Length(max=5000)],
    )
    requirement_ids = SelectMultipleField(
        "Linked requirements",
        coerce=int,
        validators=[DataRequired(message="Link the test case to at least one requirement.")],
    )


class StepForm(FlaskForm):
    action = TextAreaField("Action", validators=[DataRequired(), Length(max=5000)])
    expected_result = TextAreaField("Expected result", validators=[Optional(), Length(max=5000)])


class StepMoveForm(FlaskForm):
    direction = SelectField(
        "Direction",
        choices=choices((value, value.capitalize()) for value in MOVE_DIRECTIONS),
        validators=[AnyOf(MOVE_DIRECTIONS)],
    )


class TestCaseFilterForm(FlaskForm):
    """GET filter form. Read-only, so it carries no CSRF token."""

    __test__ = False

    class Meta:
        csrf = False

    project = SelectField("Project", coerce=coerce_optional_int, validators=[Optional()])
    requirement = SelectField("Requirement", coerce=coerce_optional_int, validators=[Optional()])
    q = StringField("Search", validators=[Optional(), Length(max=100)])
    archived = BooleanField("Show archived", validators=[Optional()])
