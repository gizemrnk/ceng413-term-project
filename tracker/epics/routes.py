"""Minimal epic creation (supporting route for the Requirement module)."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from tracker.epics import services
from tracker.epics.forms import EpicForm
from tracker.errors import ServiceError
from tracker.forms import choices
from tracker.guards import write_required
from tracker.projects.services import list_projects

bp = Blueprint("epics", __name__, url_prefix="/epics")


@bp.route("/new", methods=["GET", "POST"])
@write_required
def create():
    form = EpicForm()
    form.project_id.choices = choices((p.id, p.name) for p in list_projects())
    if request.method == "GET" and request.args.get("project_id", "").isdigit():
        form.project_id.data = int(request.args["project_id"])
    if form.validate_on_submit():
        try:
            epic = services.create_epic(
                form.project_id.data, form.title.data, form.description.data, form.priority.data
            )
        except ServiceError as error:
            form.title.errors.append(str(error))
        else:
            flash(f"Epic {epic.key} created.", "success")
            # Continue with the requirement form, preselecting the new epic.
            return redirect(
                url_for("requirements.create", project_id=epic.project_id, epic_id=epic.id)
            )
    return render_template("epics/form.html", form=form)
