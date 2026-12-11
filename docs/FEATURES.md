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
| FR-18 to 24 | Execution, derived status, live sprint board, history | planned | (new) `tracker/test_runs/` | Tables: `test_runs`, `step_results` |
| — | Dashboard | done | `tracker/main/` | Counts (incl. active sprints and test cases), recent requirements, module status |
| — | Health probes `/healthz`, `/readyz` | done | `tracker/health/` | Readiness checks config and database |
| — | Write guard (missing config) | done | `tracker/guards.py` | 503 for changes when `DATABASE_URL`/`SECRET_KEY` missing |
| — | Login and roles, evidence, AI | not planned | — | Optional features, outside current scope |
