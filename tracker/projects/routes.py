"""/projects: list, create, edit, archive and restore projects."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from tracker.errors import ServiceError
from tracker.guards import write_enabled, write_required
from tracker.projects import services
from tracker.projects.forms import ConfirmForm, ProjectForm

bp = Blueprint("projects", __name__, url_prefix="/projects")


@bp.get("")
def index():
    show_archived = request.args.get("archived") == "1"
    projects = services.list_projects(include_archived=show_archived)
    return render_template(
        "projects/index.html",
        projects=projects,
        show_archived=show_archived,
        # Archive/restore buttons need a CSRF token, which needs SECRET_KEY.
        confirm_form=ConfirmForm() if write_enabled() else None,
    )


@bp.route("/new", methods=["GET", "POST"])
@write_required
def create():
    form = ProjectForm()
    if form.validate_on_submit():
        try:
            project = services.create_project(form.name.data, form.description.data)
        except ServiceError as error:
            form.name.errors.append(str(error))
        else:
            flash(f'Project "{project.name}" created.', "success")
            return redirect(url_for("projects.index"))
    return render_template("projects/form.html", form=form, project=None)


@bp.route("/<int:project_id>/edit", methods=["GET", "POST"])
@write_required
def edit(project_id: int):
    project = services.get_project(project_id)
    form = ProjectForm(obj=project)
    if form.validate_on_submit():
        try:
            services.update_project(project_id, form.name.data, form.description.data)
        except ServiceError as error:
            form.name.errors.append(str(error))
        else:
            flash("Project updated.", "success")
            return redirect(url_for("projects.index"))
    return render_template("projects/form.html", form=form, project=project)


@bp.post("/<int:project_id>/archive")
@write_required
def archive(project_id: int):
    if ConfirmForm().validate_on_submit():
        project = services.archive_project(project_id)
        flash(f'Project "{project.name}" archived.', "success")
    return redirect(url_for("projects.index"))


@bp.post("/<int:project_id>/restore")
@write_required
def restore(project_id: int):
    if ConfirmForm().validate_on_submit():
        project = services.restore_project(project_id)
        flash(f'Project "{project.name}" restored.', "success")
    return redirect(url_for("projects.index", archived=1))
