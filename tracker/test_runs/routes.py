"""/test-runs: start a run, record step results, complete it and browse the history.

Routes only read forms, call services and render or redirect.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from tracker.errors import NotFoundError, ServiceError
from tracker.forms import choices
from tracker.guards import write_enabled, write_required
from tracker.projects.forms import ConfirmForm
from tracker.projects.services import list_projects
from tracker.sprints.services import SprintFilter, list_sprints
from tracker.test_cases import services as case_services
from tracker.test_runs import services
from tracker.test_runs.forms import RunFilterForm, StartRunForm, StepResultForm
from tracker.ui import result_meta

bp = Blueprint("test_runs", __name__, url_prefix="/test-runs")


def _detail(run_id: int, anchor: str | None = None):
    return redirect(url_for("test_runs.detail", run_id=run_id, _anchor=anchor))


@bp.get("")
def index():
    projects = list_projects()
    form = RunFilterForm(request.args)
    form.project.choices = choices([("", "All projects")] + [(p.id, p.name) for p in projects])
    selected_project = form.project.data if form.project.data else None
    test_cases = case_services.list_test_cases(
        case_services.TestCaseFilter(project_id=selected_project, include_archived=True)
    )
    form.test_case.choices = choices(
        [("", "All test cases")] + [(tc.id, f"{tc.key} · {tc.title}") for tc in test_cases]
    )
    sprints = list_sprints(SprintFilter(project_id=selected_project))
    form.sprint.choices = choices(
        [("", "All sprints")] + [(s.id, f"{s.project.name} · {s.name}") for s in sprints]
    )
    filters = services.RunFilter()
    if form.validate():
        filters = services.RunFilter(
            project_id=form.project.data,
            test_case_id=form.test_case.data,
            sprint_id=form.sprint.data,
            state=form.state.data or None,
        )
    runs = services.list_runs(filters)
    return render_template(
        "test_runs/index.html",
        form=form,
        summaries=[services.summarize(run) for run in runs],
        filtered=any([filters.project_id, filters.test_case_id, filters.sprint_id, filters.state]),
    )


@bp.route("/start", methods=["GET", "POST"])
@write_required
def start():
    test_case_id = request.args.get("test_case_id", type=int)
    if test_case_id is None:
        raise NotFoundError("Test case not found.")
    test_case = case_services.get_test_case(test_case_id)
    reason = services.start_block_reason(test_case)
    if reason:
        flash(reason, "warning")
        return redirect(url_for("test_cases.detail", test_case_id=test_case.id))
    running = services.open_run(test_case.id)
    if running is not None:
        flash("This test case already has a run in progress. Continue it here.", "info")
        return _detail(running.id)

    form = StartRunForm()
    sprints = services.available_sprints(test_case)
    form.sprint_id.choices = choices(
        [("", "No sprint")] + [(s.id, f"{s.name} · {s.state}") for s in sprints]
    )
    if form.validate_on_submit():
        try:
            run = services.start_run(
                test_case.id, form.executed_by.data, form.sprint_id.data, form.notes.data
            )
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash(f"Run started for {test_case.key}. Record a result for each step.", "success")
            return _detail(run.id)
    return render_template("test_runs/start.html", form=form, test_case=test_case)


@bp.get("/<int:run_id>")
def detail(run_id: int):
    run = services.get_run(run_id)
    read_only_reason = services.run_block_reason(run)
    editable = write_enabled() and read_only_reason is None
    requirements = [r for r in run.test_case.requirements if not r.is_archived]
    return render_template(
        "test_runs/detail.html",
        run=run,
        summary=services.summarize(run),
        editable=editable,
        read_only_reason=read_only_reason,
        step_form=StepResultForm() if editable else None,
        confirm_form=ConfirmForm() if editable else None,
        requirements=requirements,
        statuses=services.requirement_statuses(requirements),
    )


@bp.post("/<int:run_id>/steps/<int:step_result_id>")
@write_required
def record(run_id: int, step_result_id: int):
    services.get_step_result(run_id, step_result_id)  # 404 for an unknown step result
    form = StepResultForm()
    if form.validate_on_submit():
        try:
            step = services.record_step_result(
                run_id, step_result_id, form.result.data, form.actual_result.data
            )
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            label = result_meta(step.result)[0]
            flash(f"Step {step.step_position} recorded as {label}.", "success")
    else:
        flash("Choose Pass, Fail or Reset (actual result up to 5000 characters).", "warning")
    return _detail(run_id, f"step-{step_result_id}")


@bp.post("/<int:run_id>/complete")
@write_required
def complete(run_id: int):
    services.get_run(run_id)  # 404 for an unknown run
    if ConfirmForm().validate_on_submit():
        try:
            services.complete_run(run_id)
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash("Run completed. It is now read-only history.", "success")
    return _detail(run_id)
