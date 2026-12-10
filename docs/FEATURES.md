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
| FR-08 | See linked tests of a requirement | partial | `tracker/requirements/` | Detail page lists linked test cases; links are created by the Test Case module |
| FR-09 to 13 | Test cases: link, ordered steps, copy | planned | (new) `tracker/test_cases/` | Tables: `test_cases`, `test_case_requirements`, `test_steps` |
| FR-14 to 17 | Sprints: create, add/remove requirements, states | done | `tracker/sprints/` | Unique name per project, end ≥ start, states planned → active → completed (back steps allowed), one active sprint per project, completed sprints read-only |
| — | Sprint board (infrastructure) | partial | `tracker/sprints/board.py` | Columns No tests / Waiting / Failed / Verified; until test runs exist only "No tests" and "Waiting" are filled. Test Execution passes its derived status to `build_board(..., status_of=...)` |
| FR-18 to 24 | Execution, derived status, live sprint board, history | planned | (new) `tracker/test_runs/` | Tables: `test_runs`, `step_results` |
| — | Dashboard | done | `tracker/main/` | Counts (incl. active sprints), recent requirements, module status |
| — | Health probes `/healthz`, `/readyz` | done | `tracker/health/` | Readiness checks config and database |
| — | Write guard (missing config) | done | `tracker/guards.py` | 503 for changes when `DATABASE_URL`/`SECRET_KEY` missing |
| — | Login and roles, evidence, AI | not planned | — | Optional features, outside current scope |
