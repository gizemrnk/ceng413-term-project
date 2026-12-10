from flask_wtf import FlaskForm
from wtforms import DateField, SelectField, SelectMultipleField, StringField, TextAreaField
from wtforms.validators import AnyOf, DataRequired, Length, Optional

from tracker.forms import choices, coerce_optional_int
from tracker.models import SPRINT_STATES

STATE_CHOICES = choices((value, value.capitalize()) for value in SPRINT_STATES)


class SprintForm(FlaskForm):
    project_id = SelectField("Project", coerce=int, validators=[DataRequired()])
    name = StringField("Name", validators=[DataRequired(), Length(max=120)])
    goal = TextAreaField("Goal", validators=[Optional(), Length(max=5000)])
    start_date = DateField("Start date", validators=[Optional()])
    end_date = DateField("End date", validators=[Optional()])


class SprintStateForm(FlaskForm):
    state = SelectField("State", choices=STATE_CHOICES, validators=[AnyOf(SPRINT_STATES)])


class AddRequirementsForm(FlaskForm):
    requirement_ids = SelectMultipleField("Requirements", coerce=int, validators=[DataRequired()])


class SprintFilterForm(FlaskForm):
    """GET filter form. Read-only, so it carries no CSRF token."""

    class Meta:
        csrf = False

    project = SelectField("Project", coerce=coerce_optional_int, validators=[Optional()])
    state = SelectField(
        "State",
        choices=[*choices([("", "All states")]), *STATE_CHOICES],
        validators=[Optional()],
    )
