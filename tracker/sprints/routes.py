"""/sprints: list, create, edit, states, plan requirements and the sprint board (FR-14 to 17)."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from tracker.errors import ServiceError
from tracker.forms import choices
from tracker.guards import write_enabled, write_required
from tracker.projects.forms import ConfirmForm
from tracker.projects.services import list_projects
from tracker.sprints import board, services
from tracker.sprints.forms import (
    AddRequirementsForm,
    SprintFilterForm,
    SprintForm,
    SprintStateForm,
)
from tracker.test_runs.services import requirement_statuses

bp = Blueprint("sprints", __name__, url_prefix="/sprints")

STATE_TONES = {"planned": "secondary", "active": "warning", "completed": "success"}


@bp.app_template_global()
def sprint_state_tone(state: str) -> str:
    return STATE_TONES.get(state, "secondary")


def _requirement_label(requirement) -> str:
    return f"{requirement.key} · {requirement.title}"


@bp.get("")
def index():
    projects = list_projects()
    form = SprintFilterForm(request.args)
    form.project.choices = choices([("", "All projects")] + [(p.id, p.name) for p in projects])
    filters = services.SprintFilter()
    if form.validate():
        filters = services.SprintFilter(project_id=form.project.data, state=form.state.data or None)
    return render_template(
        "sprints/index.html",
        form=form,
        sprints=services.list_sprints(filters),
        has_projects=bool(projects),
        filtered=any([filters.project_id, filters.state]),
    )


@bp.route("/new", methods=["GET", "POST"])
@write_required
def create():
    form = SprintForm()
    form.project_id.choices = choices((p.id, p.name) for p in list_projects())
    if request.method == "GET" and request.args.get("project_id", "").isdigit():
        form.project_id.data = int(request.args["project_id"])
    if form.validate_on_submit():
        try:
            sprint = services.create_sprint(
                form.project_id.data,
                form.name.data,
                form.goal.data,
                form.start_date.data,
                form.end_date.data,
            )
        except ServiceError as error:
            form.name.errors.append(str(error))
        else:
            flash(f'Sprint "{sprint.name}" created.', "success")
            return redirect(url_for("sprints.detail", sprint_id=sprint.id))
    return render_template("sprints/form.html", form=form, sprint=None)


@bp.get("/<int:sprint_id>")
def detail(sprint_id: int):
    sprint = services.get_sprint(sprint_id)
    editable = write_enabled() and not services.is_read_only(sprint)
    add_form = None
    if editable:
        add_form = AddRequirementsForm()
        add_form.requirement_ids.choices = choices(
            (r.id, _requirement_label(r)) for r in services.available_requirements(sprint)
        )
    can_change_state = write_enabled() and not sprint.project.is_archived
    return render_template(
        "sprints/detail.html",
        sprint=sprint,
        statuses=requirement_statuses(sprint.requirements),
        editable=editable,
        add_form=add_form,
        confirm_form=ConfirmForm() if editable else None,
        state_form=SprintStateForm() if can_change_state else None,
        actions=services.transition_actions(sprint) if can_change_state else [],
    )


@bp.route("/<int:sprint_id>/edit", methods=["GET", "POST"])
@write_required
def edit(sprint_id: int):
    sprint = services.get_sprint(sprint_id)
    form = SprintForm(obj=sprint)
    # The project is fixed: requirements in the sprint belong to it.
    del form.project_id
    if form.validate_on_submit():
        try:
            services.update_sprint(
                sprint_id, form.name.data, form.goal.data, form.start_date.data, form.end_date.data
            )
        except ServiceError as error:
            form.name.errors.append(str(error))
        else:
            flash("Sprint updated.", "success")
            return redirect(url_for("sprints.detail", sprint_id=sprint_id))
    return render_template("sprints/form.html", form=form, sprint=sprint)


@bp.post("/<int:sprint_id>/state")
@write_required
def change_state(sprint_id: int):
    form = SprintStateForm()
    if form.validate_on_submit():
        try:
            sprint = services.change_state(sprint_id, form.state.data)
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash(f'Sprint "{sprint.name}" is now {sprint.state}.', "success")
    else:
        flash("Choose a valid sprint state.", "warning")
    return redirect(url_for("sprints.detail", sprint_id=sprint_id))


@bp.post("/<int:sprint_id>/requirements")
@write_required
def add_requirements(sprint_id: int):
    sprint = services.get_sprint(sprint_id)
    form = AddRequirementsForm()
    form.requirement_ids.choices = choices(
        (r.id, _requirement_label(r)) for r in services.available_requirements(sprint)
    )
    if form.validate_on_submit():
        try:
            added = services.add_requirements(sprint_id, form.requirement_ids.data)
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash(f"{added} requirement(s) added to the sprint.", "success")
    else:
        flash("Choose at least one requirement of this project.", "warning")
    return redirect(url_for("sprints.detail", sprint_id=sprint_id))


@bp.post("/<int:sprint_id>/requirements/<int:requirement_id>/remove")
@write_required
def remove_requirement(sprint_id: int, requirement_id: int):
    if ConfirmForm().validate_on_submit():
        try:
            requirement = services.remove_requirement(sprint_id, requirement_id)
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash(f"{requirement.key} removed from the sprint.", "success")
    return redirect(url_for("sprints.detail", sprint_id=sprint_id))


@bp.get("/<int:sprint_id>/board")
def board_view(sprint_id: int):
    sprint = services.get_sprint(sprint_id)
    # Statuses are derived from the latest test runs on every request: the board is always live.
    statuses = requirement_statuses(sprint.requirements)
    columns = board.build_board(sprint.requirements, status_of=lambda r: statuses[r.id])
    return render_template(
        "sprints/board.html",
        sprint=sprint,
        columns=columns,
        summary=board.board_summary(columns),
    )
