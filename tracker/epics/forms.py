from flask_wtf import FlaskForm
from wtforms import BooleanField, HiddenField, SelectField, StringField, TextAreaField
from wtforms.validators import AnyOf, DataRequired, Length, Optional

from tracker.forms import PRIORITY_CHOICES, PrioritySelectField, choices, coerce_optional_int
from tracker.models import PRIORITIES


class EpicForm(FlaskForm):
    project_id = SelectField("Project", coerce=int, validators=[DataRequired()])
    title = StringField("Title", validators=[DataRequired(), Length(max=200)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=5000)])
    priority = PrioritySelectField()
    # "requirement": after creating, continue with the requirement form.
    next = HiddenField(validators=[Optional(), AnyOf(["", "requirement"])])


class EpicPriorityForm(FlaskForm):
    """Quick priority change from the epic list and detail page."""

    priority = SelectField(
        "Priority", choices=PRIORITY_CHOICES, validators=[DataRequired(), AnyOf(PRIORITIES)]
    )


class EpicFilterForm(FlaskForm):
    """GET filter form. Read-only, so it carries no CSRF token."""

    class Meta:
        csrf = False

    project = SelectField("Project", coerce=coerce_optional_int, validators=[Optional()])
    priority = SelectField(
        "Priority",
        choices=[*choices([("", "All priorities")]), *PRIORITY_CHOICES],
        validators=[Optional()],
    )
    archived = BooleanField("Show archived", validators=[Optional()])
