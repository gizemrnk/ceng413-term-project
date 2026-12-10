from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

from tracker.forms import PRIORITY_CHOICES, PrioritySelectField, choices, coerce_optional_int


class RequirementForm(FlaskForm):
    project_id = SelectField("Project", coerce=int, validators=[DataRequired()])
    epic_id = SelectField("Epic", coerce=int, validators=[DataRequired()])
    title = StringField("Title", validators=[DataRequired(), Length(max=200)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=10000)])
    priority = PrioritySelectField()
    # Not named acceptance_criteria: that would be filled from the model's
    # relationship list when the form is built with obj=requirement.
    criteria = TextAreaField(
        "Acceptance criteria",
        description="One criterion per line.",
        validators=[Optional(), Length(max=20000)],
    )


class RequirementFilterForm(FlaskForm):
    """GET filter form. Read-only, so it carries no CSRF token."""

    class Meta:
        csrf = False

    project = SelectField("Project", coerce=coerce_optional_int, validators=[Optional()])
    epic = SelectField("Epic", coerce=coerce_optional_int, validators=[Optional()])
    priority = SelectField(
        "Priority",
        choices=[*choices([("", "All priorities")]), *PRIORITY_CHOICES],
        validators=[Optional()],
    )
    q = StringField("Search", validators=[Optional(), Length(max=100)])
