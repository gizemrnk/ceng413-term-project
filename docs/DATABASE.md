# Database design

PostgreSQL 16. The whole schema is created by migration `0001_initial_schema`
(`migrations/versions/`). Models live in `tracker/models/`.

## Traceability

```
projects
 ├── epics ── requirements ── acceptance_criteria
 │               │  ╲
 │               │   sprint_requirements ── sprints ──┐
 │               │                                    │
 │      test_case_requirements                        │
 │               │                                    │
 └── test_cases ─┴── test_steps                       │
          └── test_runs ── step_results ──(test_step) │
                 └──────────── sprint_id ─────────────┘
```

Chain from the brief: epic → requirement → (test_case_requirements) → test case
→ test step → step result.

## Tables

Common columns: `id` (bigint identity), `created_at`, `updated_at`
(timestamptz). `archived_at` (nullable) marks archived rows instead of deleting.

| Table | Key columns | Constraints and notes |
|---|---|---|
| `projects` | `name`, `description`, `epic_seq`, `requirement_seq`, `test_case_seq` | `name` unique (also checked case-insensitively in the service); counters ≥ 0 |
| `epics` | `project_id`, `key` (EP-n), `title`, `description`, `priority` | unique (`project_id`, `key`); priority in low/medium/high/critical |
| `requirements` | `project_id`, `epic_id`, `key` (FR-n), `title`, `description`, `priority` | unique (`project_id`, `key`); the service checks the epic belongs to the same project |
| `acceptance_criteria` | `requirement_id`, `position`, `text` | unique (`requirement_id`, `position`); deleted with its requirement |
| `sprints` | `project_id`, `name`, `goal`, `start_date`, `end_date`, `state` | unique (`project_id`, `name`); state in planned/active/completed; `end_date ≥ start_date` |
| `sprint_requirements` | `sprint_id`, `requirement_id`, `added_at` | composite PK; removed with its sprint |
| `test_cases` | `project_id`, `key` (TC-n), `title`, `description`, `preconditions`, `copied_from_id` | unique (`project_id`, `key`); `copied_from_id` supports "copy test case" |
| `test_case_requirements` | `test_case_id`, `requirement_id`, `created_at` | composite PK (many-to-many) |
| `test_steps` | `test_case_id`, `position`, `action`, `expected_result` | unique (`test_case_id`, `position`) **deferrable**, so steps can be reordered in one transaction; position ≥ 1 |
| `test_runs` | `test_case_id`, `sprint_id` (nullable), `executed_by`, `started_at`, `completed_at`, `notes` | `completed_at ≥ started_at`; `executed_by` is free text until login exists |
| `step_results` | `test_run_id`, `test_step_id` (nullable), `step_position`, `step_action`, `step_expected_result`, `result`, `actual_result` | unique (`test_run_id`, `step_position`); result in not_run/passed/failed |

Status and priority values are `VARCHAR` with `CHECK` constraints instead of
PostgreSQL `ENUM` types, which are harder to change in migrations.

## Delete behaviour

- Default is `RESTRICT`: a project, epic or requirement that still has children
  or links cannot be deleted. The app archives instead.
- `CASCADE` only for pure child rows: acceptance criteria, test steps, step
  results of a run, link rows of a deleted sprint or test case.
- `SET NULL`: `step_results.test_step_id` (history keeps the copied step text),
  `test_runs.sprint_id`, `test_cases.copied_from_id`.

## Derived statuses (not stored)

Test, requirement and sprint statuses are calculated from the latest test run of
each test case when a page is read (rules in PRODUCT.md). Nothing to keep in
sync, and history (`test_runs` + `step_results`) is the single source of truth.

**Latest run** = the `test_runs` row with the highest `id` for the test case,
completed or still in progress (`completed_at IS NULL`). The id is used, not
`started_at`, because runs created in one transaction share a timestamp. A test
case without steps, or without any run, is "not run". Archived test cases do
not count for a requirement; a requirement with no active test case is "no
tests". No schema change was needed for test execution.

## Readable keys

`tracker/keys.py` increments the project's counter (`epic_seq`, …) while the
project row is locked with `SELECT … FOR UPDATE`, so concurrent requests never
get the same key. Keys are never reused.

## History and the missing `activity_log`

The execution history required by FR-18 to 24 is stored in `test_runs` and
`step_results` (who ran which test, when, in which sprint, each step's result).

There is **no general `activity_log` (audit) table** in the first release.
Limitation: edits to projects, epics and requirements are not recorded as a
history; only the current state and `created_at` / `updated_at` exist. If a
later module needs a change history (for example a history screen for
requirements), add an `activity_log` table with a new migration. Changes made
before that migration will have no history.

## Migration rules

- Only migrations change the schema. Generate with
  `flask --app wsgi db migrate -m "..."`, then **review the file by hand**.
- Additive changes only: new tables, new nullable columns, new indexes. To add a
  required column: add it nullable, fill it, then add `NOT NULL` in a later step.
- Never `drop`, `truncate` or reset data, and never edit a migration that is on
  `main`. The initial migration's `downgrade()` deliberately raises an error.
- Start-up runs only `upgrade` (`tracker/boot.py`); `downgrade` is never run
  automatically.
- `migrations/env.py` takes `pg_advisory_lock(4132026001)` before migrating and
  sets `lock_timeout = 15s`; each migration runs in its own transaction, so a
  failing migration is rolled back completely.
- Check: `flask --app wsgi db check` must report no changes (CI runs it), and
  `tests/test_migrations.py` covers fresh install, repeat upgrade, model drift
  and two concurrent upgrades.
