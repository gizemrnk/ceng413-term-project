"""/traceability: epic -> requirement -> test case -> step -> result for one project (FR-24)."""

from __future__ import annotations

from flask import Blueprint, render_template, request

from tracker.projects.services import list_projects
from tracker.test_runs import traceability

bp = Blueprint("traceability", __name__, url_prefix="/traceability")


@bp.get("")
def index():
    projects = list_projects()
    # An unknown or missing ?project= falls back to the first active project.
    selected = next((p for p in projects if p.id == request.args.get("project", type=int)), None)
    selected = selected or (projects[0] if projects else None)
    tree = traceability.build_tree(selected.id) if selected else []
    return render_template(
        "traceability/index.html",
        projects=projects,
        project=selected,
        tree=tree,
        counts=traceability.count_by_status(tree),
    )
