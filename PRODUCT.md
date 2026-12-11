# Product: Requirements, Sprints and Tests Tracker

CENG413 term project (brief: "Your term project: a tracker for requirements,
sprints and tests", 17 November 2026). Published on VibeHub.

## Goal

One shared, live picture of a software project: what must be built
(requirements), when (sprints) and whether it works (tests). Traceability:
**epic → requirement → test case → step → result**. When QA records a result,
the requirement and the sprint show the new status right away.

## Roles

| Role | Does |
|---|---|
| Manager / PM | Creates the project, enters epics with priority, opens sprints and plans requirements into them |
| Business analyst | Writes functional requirements under each epic with acceptance criteria and keeps them up to date |
| QA analyst | Writes test cases linked to requirements with ordered steps, runs tests and records results |

## Required feature blocks (24 features)

The brief gives feature blocks and numbers, not a line-by-line list.

| Block | Features | Brief summary |
|---|---|---|
| Project and epic | FR-01 to 04 | Create, edit, archive; epics with priority |
| Requirements | FR-05 to 08 | Create, edit, filter, see linked tests |
| Test cases | FR-09 to 13 | Link to requirements, ordered steps, copy |
| Sprint | FR-14 to 17 | Create, add and remove requirements, states |
| Execution and live status | FR-18 to 24 | Step results, derived status, sprint board, history |

## Status rules (from the brief)

| If | Then |
|---|---|
| Any step of a test failed | The test failed |
| All steps passed | The test passed |
| All tests of a requirement passed | Requirement: verified |
| Any test of a requirement failed | Requirement: failed |
| Some tests have not run yet | Requirement: waiting for tests |

A requirement without any linked test is shown as "No tests" (team decision).
A test case without steps counts as "not run". The latest run counts even while
it is still in progress, so every recorded step result changes the statuses
right away.

## Release scope

**First release (team member 1):** application foundation, full database
schema with migrations for every block, Docker, CI/CD, Projects (FR-01 to 03),
minimal epic create/select, Requirements with acceptance criteria and filters
(FR-05 to 07, and the linked-tests view of FR-08 ready for test cases).

**Second release (team member 2):** complete Epic module (FR-04: list, detail
with requirements, edit, priority, archive/restore), Sprint module (FR-14 to 17:
create, edit, list, add/remove requirements, states) and the sprint board
infrastructure that the Test Execution module fills with live statuses.

**Third release (team member 3):** Test Case module (FR-09 to 13: create, list,
edit, archive/restore, link to requirements, ordered steps with add, edit,
delete and reorder, copy) and the "Linked test cases" part of the requirement
page (FR-08). A test case is always linked to at least one requirement of its
project.

**Fourth release (team member 4):** Test Execution and Live Status (FR-18 to 24):
test runs with step results, test case and requirement statuses derived from the
latest run, live sprint board, execution history, traceability view and the
execution summary on the dashboard. No schema change.

**Optional, not planned yet:** login and roles, evidence attachments, AI features.

## Engineering requirements (course)

Stateless app with data in the VibeHub database; non-root user and pinned base
image; keys and settings from environment variables; health endpoint and
resource limits; unit tests and a pipeline with security checks; README with run
steps and an AI use log.
