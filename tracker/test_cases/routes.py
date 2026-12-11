"""/test-cases: list, create, edit, link, copy, archive test cases and manage their steps.

FR-09 to FR-13. Routes only read forms, call services and render or redirect.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from tracker.errors import ServiceError
from tracker.forms import choices
from tracker.guards import write_enabled, write_required
from tracker.projects.forms import ConfirmForm
from tracker.projects.services import list_projects
from tracker.test_cases import services
from tracker.test_cases.forms import StepForm, StepMoveForm, TestCaseFilterForm, TestCaseForm
from tracker.test_runs import services as run_services

bp = Blueprint("test_cases", __name__, url_prefix="/test-cases")


def _requirement_label(requirement) -> str:
    return f"{requirement.key} · {requirement.title}"


def _detail(test_case_id: int):
    return redirect(url_for("test_cases.detail", test_case_id=test_case_id))


@bp.get("")
def index():
    projects = list_projects()
    form = TestCaseFilterForm(request.args)
    form.project.choices = choices([("", "All projects")] + [(p.id, p.name) for p in projects])
    selected_project = form.project.data if form.project.data else None
    form.requirement.choices = choices(
        [("", "All requirements")]
        + [(r.id, _requirement_label(r)) for r in services.linkable_requirements(selected_project)]
    )
    filters = services.TestCaseFilter()
    if form.validate():
        filters = services.TestCaseFilter(
            project_id=form.project.data,
            requirement_id=form.requirement.data,
            search=form.q.data or None,
            include_archived=bool(form.archived.data),
        )
    test_cases = services.list_test_cases(filters)
    return render_template(
        "test_cases/index.html",
        form=form,
        test_cases=test_cases,
        statuses=run_services.case_statuses(test_cases),
        has_projects=bool(projects),
        filtered=any([filters.project_id, filters.requirement_id, filters.search]),
        show_archived=filters.include_archived,
    )


@bp.route("/new", methods=["GET", "POST"])
@write_required
def create():
    projects = list_projects()
    requirements = services.linkable_requirements()
    form = TestCaseForm()
    form.project_id.choices = choices((p.id, p.name) for p in projects)
    form.requirement_ids.choices = choices((r.id, _requirement_label(r)) for r in requirements)
    if request.method == "GET":
        # Prefill from "New test case" on a requirement page.
        requirement_id = request.args.get("requirement_id", "")
        project_id = request.args.get("project_id", "")
        if requirement_id.isdigit():
            chosen = next((r for r in requirements if r.id == int(requirement_id)), None)
            if chosen is not None:
                form.requirement_ids.data = [chosen.id]
                form.project_id.data = chosen.project_id
        elif project_id.isdigit():
            form.project_id.data = int(project_id)

    if form.validate_on_submit():
        try:
            test_case = services.create_test_case(
                form.project_id.data,
                form.title.data,
                form.requirement_ids.data,
                form.description.data,
                form.preconditions.data,
            )
        except ServiceError as error:
            form.requirement_ids.errors.append(str(error))
        else:
            flash(f"Test case {test_case.key} created. Add its steps below.", "success")
            return _detail(test_case.id)
    return render_template(
        "test_cases/form.html",
        form=form,
        test_case=None,
        projects=projects,
        requirements=requirements,
    )


@bp.get("/<int:test_case_id>")
def detail(test_case_id: int):
    test_case = services.get_test_case(test_case_id)
    editable = write_enabled() and not services.is_read_only(test_case)
    # Archive, restore and copy also need a CSRF token, so only with write access.
    can_manage = write_enabled() and not test_case.project.is_archived
    # Running a test is a write too; a run already in progress is continued, not restarted.
    can_run = write_enabled() and run_services.start_block_reason(test_case) is None
    return render_template(
        "test_cases/detail.html",
        test_case=test_case,
        editable=editable,
        can_manage=can_manage,
        can_run=can_run,
        open_run=run_services.open_run(test_case.id) if can_run else None,
        status=run_services.case_statuses([test_case])[test_case.id],
        recent_runs=[
            run_services.summarize(run)
            for run in run_services.list_runs(run_services.RunFilter(test_case_id=test_case.id))[:5]
        ],
        step_form=StepForm() if editable else None,
        move_form=StepMoveForm() if editable else None,
        confirm_form=ConfirmForm() if can_manage else None,
    )


@bp.route("/<int:test_case_id>/edit", methods=["GET", "POST"])
@write_required
def edit(test_case_id: int):
    test_case = services.get_test_case(test_case_id)
    if services.is_read_only(test_case):
        flash("Archived test cases and projects are read-only.", "warning")
        return _detail(test_case_id)
    requirements = services.linkable_requirements(test_case.project_id)
    form = TestCaseForm(obj=test_case)
    # The project is fixed after creation, because keys are unique per project.
    del form.project_id
    form.requirement_ids.choices = choices((r.id, _requirement_label(r)) for r in requirements)
    if request.method == "GET":
        form.requirement_ids.data = [r.id for r in test_case.requirements]

    if form.validate_on_submit():
        try:
            services.update_test_case(
                test_case_id,
                form.title.data,
                form.requirement_ids.data,
                form.description.data,
                form.preconditions.data,
            )
        except ServiceError as error:
            form.requirement_ids.errors.append(str(error))
        else:
            flash("Test case updated.", "success")
            return _detail(test_case_id)
    return render_template(
        "test_cases/form.html",
        form=form,
        test_case=test_case,
        projects=[],
        requirements=requirements,
    )


def _confirmed_action(test_case_id: int, action, message: str):
    """Run an archive/restore/copy action posted from a ConfirmForm button."""
    if not ConfirmForm().validate_on_submit():
        return _detail(test_case_id)
    try:
        result = action(test_case_id)
    except ServiceError as error:
        flash(str(error), "warning")
        return _detail(test_case_id)
    flash(message.format(key=result.key), "success")
    return _detail(result.id)


@bp.post("/<int:test_case_id>/archive")
@write_required
def archive(test_case_id: int):
    return _confirmed_action(test_case_id, services.archive_test_case, "{key} archived.")


@bp.post("/<int:test_case_id>/restore")
@write_required
def restore(test_case_id: int):
    return _confirmed_action(test_case_id, services.restore_test_case, "{key} restored.")


@bp.post("/<int:test_case_id>/copy")
@write_required
def copy(test_case_id: int):
    return _confirmed_action(
        test_case_id, services.copy_test_case, "Copy created as {key}. Review its title."
    )


# --- steps -------------------------------------------------------------------


@bp.post("/<int:test_case_id>/steps")
@write_required
def add_step(test_case_id: int):
    services.get_test_case(test_case_id)  # 404 for an unknown test case
    form = StepForm()
    if form.validate_on_submit():
        try:
            step = services.add_step(test_case_id, form.action.data, form.expected_result.data)
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash(f"Step {step.position} added.", "success")
    else:
        flash("Write the step action (up to 5000 characters).", "warning")
    return _detail(test_case_id)


@bp.route("/<int:test_case_id>/steps/<int:step_id>/edit", methods=["GET", "POST"])
@write_required
def edit_step(test_case_id: int, step_id: int):
    step = services.get_step(test_case_id, step_id)
    if services.is_read_only(step.test_case):
        flash("Archived test cases and projects are read-only.", "warning")
        return _detail(test_case_id)
    form = StepForm(obj=step)
    if form.validate_on_submit():
        try:
            services.update_step(test_case_id, step_id, form.action.data, form.expected_result.data)
        except ServiceError as error:
            form.action.errors.append(str(error))
        else:
            flash(f"Step {step.position} updated.", "success")
            return _detail(test_case_id)
    return render_template("test_cases/step_form.html", form=form, step=step)


@bp.post("/<int:test_case_id>/steps/<int:step_id>/delete")
@write_required
def delete_step(test_case_id: int, step_id: int):
    services.get_step(test_case_id, step_id)  # 404 for an unknown step
    if ConfirmForm().validate_on_submit():
        try:
            position = services.delete_step(test_case_id, step_id)
        except ServiceError as error:
            flash(str(error), "warning")
        else:
            flash(f"Step {position} deleted. The remaining steps were renumbered.", "success")
    return _detail(test_case_id)


@bp.post("/<int:test_case_id>/steps/<int:step_id>/move")
@write_required
def move_step(test_case_id: int, step_id: int):
    services.get_step(test_case_id, step_id)  # 404 for an unknown step
    form = StepMoveForm()
    if form.validate_on_submit():
        try:
            services.move_step(test_case_id, step_id, form.direction.data)
        except ServiceError as error:
            flash(str(error), "warning")
    return _detail(test_case_id)
