"""/epics: list, create, view, edit, archive/restore epics and change priority (FR-04)."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from tracker.epics import services
from tracker.epics.forms import EpicFilterForm, EpicForm, EpicPriorityForm
from tracker.errors import ServiceError
from tracker.forms import choices
from tracker.guards import write_enabled, write_required
from tracker.projects.forms import ConfirmForm
from tracker.projects.services import list_projects
from tracker.test_runs.services import requirement_statuses

bp = Blueprint("epics", __name__, url_prefix="/epics")


def _back_to(epic):
    """Return to the list when the action was started there, else to the epic page."""
    if request.form.get("back") == "list":
        return redirect(url_for("epics.index", project=epic.project_id))
    return redirect(url_for("epics.detail", epic_id=epic.id))


@bp.get("")
def index():
    projects = list_projects()
    form = EpicFilterForm(request.args)
    form.project.choices = choices([("", "All projects")] + [(p.id, p.name) for p in projects])
    filters = services.EpicFilter()
    if form.validate():
        filters = services.EpicFilter(
            project_id=form.project.data,
            priority=form.priority.data or None,
            include_archived=bool(form.archived.data),
        )
    editable = write_enabled()
    return render_template(
        "epics/index.html",
        form=form,
        epics=services.list_epics(filters),
        has_projects=bool(projects),
        filtered=any([filters.project_id, filters.priority]),
        show_archived=filters.include_archived,
        # Buttons that post need a CSRF token, which needs SECRET_KEY.
        confirm_form=ConfirmForm() if editable else None,
        priority_form=EpicPriorityForm() if editable else None,
    )


@bp.route("/new", methods=["GET", "POST"])
@write_required
def create():
    form = EpicForm()
    form.project_id.choices = choices((p.id, p.name) for p in list_projects())
    if request.method == "GET":
        if request.args.get("project_id", "").isdigit():
            form.project_id.data = int(request.args["project_id"])
        form.next.data = "requirement" if request.args.get("next") == "requirement" else ""
    if form.validate_on_submit():
        try:
            epic = services.create_epic(
                form.project_id.data, form.title.data, form.description.data, form.priority.data
            )
        except ServiceError as error:
            form.title.errors.append(str(error))
        else:
            flash(f"Epic {epic.key} created.", "success")
            if form.next.data == "requirement":
                # Started from the requirement form: continue there with the new epic.
                return redirect(
                    url_for("requirements.create", project_id=epic.project_id, epic_id=epic.id)
                )
            return redirect(url_for("epics.detail", epic_id=epic.id))
    return render_template("epics/form.html", form=form, epic=None)


@bp.get("/<int:epic_id>")
def detail(epic_id: int):
    epic = services.get_epic(epic_id)
    editable = write_enabled() and not epic.project.is_archived
    requirements = services.active_requirements(epic)
    return render_template(
        "epics/detail.html",
        epic=epic,
        requirements=requirements,
        statuses=requirement_statuses(requirements),
        editable=editable,
        confirm_form=ConfirmForm() if editable else None,
        priority_form=EpicPriorityForm(priority=epic.priority) if editable else None,
    )


@bp.route("/<int:epic_id>/edit", methods=["GET", "POST"])
@write_required
def edit(epic_id: int):
    epic = services.get_epic(epic_id)
    form = EpicForm(obj=epic)
    # The project is fixed after creation, because keys are unique per project.
    del form.project_id
    if form.validate_on_submit():
        try:
            services.update_epic(
                epic_id, form.title.data, form.description.data, form.priority.data
            )
        except ServiceError as error:
            form.title.errors.append(str(error))
        else:
            flash(f"Epic {epic.key} updated.", "success")
            return redirect(url_for("epics.detail", epic_id=epic_id))
    return render_template("epics/form.html", form=form, epic=epic)


@bp.post("/<int:epic_id>/priority")
@write_required
def change_priority(epic_id: int):
    epic = services.get_epic(epic_id)
    form = EpicPriorityForm()
    if form.validate_on_submit():
        try:
            services.set_priority(epic_id, form.priority.data)
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash(f"Priority of {epic.key} set to {form.priority.data}.", "success")
    else:
        flash("Choose a valid priority.", "warning")
    return _back_to(epic)


@bp.post("/<int:epic_id>/archive")
@write_required
def archive(epic_id: int):
    epic = services.get_epic(epic_id)
    if ConfirmForm().validate_on_submit():
        try:
            services.archive_epic(epic_id)
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash(f"Epic {epic.key} archived.", "success")
    return _back_to(epic)


@bp.post("/<int:epic_id>/restore")
@write_required
def restore(epic_id: int):
    epic = services.get_epic(epic_id)
    if ConfirmForm().validate_on_submit():
        try:
            services.restore_epic(epic_id)
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash(f"Epic {epic.key} restored.", "success")
    return _back_to(epic)
