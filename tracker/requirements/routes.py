"""/requirements: list with filters, create, view and edit functional requirements."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from tracker.epics.services import list_selectable_epics
from tracker.errors import ServiceError
from tracker.forms import choices
from tracker.guards import write_required
from tracker.projects.services import list_projects
from tracker.requirements import services
from tracker.requirements.forms import RequirementFilterForm, RequirementForm
from tracker.test_runs.services import requirement_statuses

bp = Blueprint("requirements", __name__, url_prefix="/requirements")


def _epic_choices(epics):
    return choices((e.id, f"{e.key} · {e.title}") for e in epics)


@bp.get("")
def index():
    projects = list_projects()
    form = RequirementFilterForm(request.args)
    form.project.choices = choices([("", "All projects")] + [(p.id, p.name) for p in projects])
    selected_project = form.project.data if form.project.data else None
    epics = list_selectable_epics(selected_project)
    form.epic.choices = choices([("", "All epics")]) + _epic_choices(epics)

    filters = services.RequirementFilter()
    if form.validate():
        filters = services.RequirementFilter(
            project_id=form.project.data,
            epic_id=form.epic.data,
            priority=form.priority.data or None,
            search=form.q.data or None,
        )
    requirements = services.list_requirements(filters)
    return render_template(
        "requirements/index.html",
        form=form,
        requirements=requirements,
        statuses=requirement_statuses(requirements),
        has_projects=bool(projects),
        filtered=any([filters.project_id, filters.epic_id, filters.priority, filters.search]),
    )


@bp.route("/new", methods=["GET", "POST"])
@write_required
def create():
    projects = list_projects()
    epics = list_selectable_epics()
    form = RequirementForm()
    form.project_id.choices = choices((p.id, p.name) for p in projects)
    form.epic_id.choices = _epic_choices(epics)
    if request.method == "GET":
        for name in ("project_id", "epic_id"):
            value = request.args.get(name, "")
            if value.isdigit():
                getattr(form, name).data = int(value)

    if form.validate_on_submit():
        try:
            requirement = services.create_requirement(
                project_id=form.project_id.data,
                epic_id=form.epic_id.data,
                title=form.title.data,
                description=form.description.data,
                priority=form.priority.data,
                criteria=form.criteria.data,
            )
        except ServiceError as error:
            form.epic_id.errors.append(str(error))
        else:
            flash(f"Requirement {requirement.key} created.", "success")
            return redirect(url_for("requirements.detail", requirement_id=requirement.id))
    return render_template(
        "requirements/form.html", form=form, requirement=None, epics=epics, projects=projects
    )


@bp.get("/<int:requirement_id>")
def detail(requirement_id: int):
    requirement = services.get_requirement(requirement_id)
    return render_template(
        "requirements/detail.html",
        requirement=requirement,
        status=requirement_statuses([requirement])[requirement.id],
    )


@bp.route("/<int:requirement_id>/edit", methods=["GET", "POST"])
@write_required
def edit(requirement_id: int):
    requirement = services.get_requirement(requirement_id)
    epics = list_selectable_epics(requirement.project_id)
    form = RequirementForm(obj=requirement)
    # The project is fixed after creation, because keys are unique per project.
    del form.project_id
    form.epic_id.choices = _epic_choices(epics)
    if request.method == "GET":
        form.criteria.data = services.criteria_text(requirement)

    if form.validate_on_submit():
        try:
            services.update_requirement(
                requirement_id,
                epic_id=form.epic_id.data,
                title=form.title.data,
                description=form.description.data,
                priority=form.priority.data,
                criteria=form.criteria.data,
            )
        except ServiceError as error:
            form.epic_id.errors.append(str(error))
        else:
            flash("Requirement updated.", "success")
            return redirect(url_for("requirements.detail", requirement_id=requirement_id))
    return render_template(
        "requirements/form.html", form=form, requirement=requirement, epics=epics, projects=[]
    )
