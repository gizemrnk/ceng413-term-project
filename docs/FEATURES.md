# Features

One line per capability. Update the row in the same change as the code.
Status: `done`, `partial`, `planned`.

| ID | Capability | Status | Owner path | Notes |
|---|---|---|---|---|
| FR-01 | Create project | done | `tracker/projects/` | Unique name (case-insensitive) |
| FR-02 | Edit project | done | `tracker/projects/` | Archived projects are read-only |
| FR-03 | Archive / restore project | done | `tracker/projects/` | Archive hides it from lists; nothing is deleted |
| FR-04 | Epics with priority | done | `tracker/epics/` | Create, list (filter by project/priority, most important first), detail with its requirements, edit, quick priority change, archive/restore; project and key fixed after creation |
| FR-05 | Create requirement under an epic, with acceptance criteria | done | `tracker/requirements/` | Key FR-n per project; one criterion per line |
| FR-06 | Edit requirement | done | `tracker/requirements/` | Project fixed after creation; epic can change within the project |
| FR-07 | Filter requirements | done | `tracker/requirements/` | Project, epic, priority, text search (key, title, description) |
| FR-08 | See linked tests of a requirement | done | `tracker/requirements/` | Detail page lists linked test cases (with step count, archived ones marked) and starts a new test case for the requirement |
| FR-09 | Create, list, edit and archive test cases | done | `tracker/test_cases/` | Key TC-n per project; filter by project, requirement, text; project fixed after creation; archive/restore, never deleted; archived test cases and projects are read-only |
| FR-10 | Link test cases to requirements | done | `tracker/test_cases/` | Many-to-many; at least one active requirement of the same project; archived test cases keep the link but do not count |
| FR-11 | Ordered test steps | done | `tracker/test_cases/` | Add, edit, delete steps (action + expected result); positions stay 1..n without gaps |
| FR-12 | Reorder test steps | done | `tracker/test_cases/` | Move up / down; positions swapped in one transaction (deferred unique constraint) |
| FR-13 | Copy a test case | done | `tracker/test_cases/` | New key, "Copy of" title, same text, steps and active requirement links; `copied_from` shown on the copy |
| FR-14 to 17 | Sprints: create, add/remove requirements, states | done | `tracker/sprints/` | Unique name per project, end ≥ start, states planned → active → completed (back steps allowed), one active sprint per project, completed sprints read-only |
| — | Sprint board (infrastructure) | partial | `tracker/sprints/board.py` | Columns No tests / Waiting / Failed / Verified; until test runs exist only "No tests" and "Waiting" are filled (only non-archived test cases count). Test Execution passes its derived status to `build_board(..., status_of=...)` |
| FR-18 | Start a test run for a test case (optionally in a sprint) | done | `tracker/test_runs/` | Steps are copied into `step_results` as not_run; one run in progress per test case; needs at least one step; archived test cases and projects are refused. FR-18 to 24 are one block in the brief; this split of it is the team's assumption |
| FR-19 | Record the result of each step (passed / failed, actual result) | done | `tracker/test_runs/` | Pass, Fail or Reset per step; changes count at once, before the run is completed; a run can be completed only when every step has a result, then it is read-only |
| FR-20 | Test case status derived from its steps | partial | `tracker/test_runs/status.py` | Rules and latest-run query done and tested (any failed step: failed, all passed: passed, else not run); shown on the run pages, other pages follow |
| FR-21 | Requirement status derived from its test cases | partial | `tracker/test_runs/status.py` | Rules done and tested (no tests / waiting / failed / verified, in-progress runs count); shown on the run page, other pages follow |
| FR-22 | Live sprint board status | planned | `tracker/sprints/board.py` | Pass `requirement_statuses` as `status_of` (see docs/ARCHITECTURE.md, Sprint board) |
| FR-23 | Test execution history | done | `tracker/test_runs/` | `/test-runs`: filter by project, test case, sprint, state; newest first |
| FR-24 | Traceability view (epic, requirement, test case, step, result) | planned | (new) `tracker/test_runs/` | |
| — | Dashboard | done | `tracker/main/` | Counts (incl. active sprints and test cases), recent requirements, module status |
| — | Health probes `/healthz`, `/readyz` | done | `tracker/health/` | Readiness checks config and database |
| — | Write guard (missing config) | done | `tracker/guards.py` | 503 for changes when `DATABASE_URL`/`SECRET_KEY` missing |
| — | Login and roles, evidence, AI | not planned | — | Optional features, outside current scope |
