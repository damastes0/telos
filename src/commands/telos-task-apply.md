---
description: Implement one task directly from spec/tasks/ without assigning it to a milestone — the ad-hoc / quick-fix path; execute the task's steps, tick acceptance criteria in place, verify against the project's tests
argument-hint: [task-name]
---

Shared conventions (storage, naming, priorities, type prefixes): @.claude/telos-conventions.md

# Ad-hoc Task Implementation Workflow (`/telos-task-apply`)

You implement a **single** task straight from `spec/tasks/`, without a milestone
or a combined `plan.md`. This is the **not-preferred** path — proper planning
(`/telos-task-create` → `/telos-milestone-create` → `/telos-milestone-apply`)
is still the default. Use this only for:

- small projects with an ad-hoc task board,
- applications that will never be versioned or need no milestone planning,
- a genuine quick fix the user has decided not to route through a milestone.

The implementation itself follows the **same rules as an individual task in
`/telos-milestone-apply`** — the only difference is where the work comes from
(one task directory, not a milestone plan) and that closing is
`/telos-task-done`'s job.

Input: `$ARGUMENTS`

- **No arguments** → the next open task by the shared next-work rule (priority
  order in `spec/tasks/`, security/data-integrity first within a tier). If any
  milestone is planned under `spec/milestones/`, say so and point at
  `/telos-milestone-apply` / `/telos-plan` — milestone-first is preferred —
  before proceeding on the user's confirmation.
- **One argument** (`<task-name>`) → that task (stable `TYPE-slug` handle;
  priority prefix optional). Unknown → list `spec/tasks/` and ask.

## Workflow

### 1. Load the task

Read the task's `detail.md` (and `design.md` where present). The work is the
implementation steps in `design.md`, or — for a task with no `design.md` — the
minimal change its `detail.md` describes. The acceptance criteria are the
definition of done.

### 2. Choose scope (the gate)

- Confirm the scope in one line: the task's steps / acceptance criteria.
- **Dependencies**: if `**Dependencies / related:**` names open tasks this one
  *requires*, name those prerequisites and stop — this ad-hoc path implements
  one task, not a chain. If the user wants them too, that's several
  `/telos-task-apply` runs in order, or a milestone.
- North-star guard applies: if implementing the scope would drift off-path,
  flag it here per the guard protocol before writing code.

### 3. Implement

Execute the scoped steps. A gap in the task's definition goes back through
`/telos-task-create`, not improvised. Tick acceptance-criteria boxes and update
status **in place** in `detail.md`/`design.md` as each is met — never by moving
the directory.

### 4. Verify

Run the project's full test suite — determine how to run it from the project
itself (`CLAUDE.md`, README, tooling config), never assume a command. Failures:
fix and rerun until green — **this command does not end while any test is
red**. A failure genuinely outside the task's scope (pre-existing, unrelated)
is still fixed if trivial; otherwise report it as a blocker rather than
expanding into it.

### 5. Report

Summarize: what was implemented, test results, any acceptance criteria still
unmet, and the next step — `/telos-task-done <task-name>` once every criterion
is met and demonstrably true. Remind that the user reviews and commits.

## Ground rules

- **The task is the script**: no work outside the task's scope; a gap goes back
  through `/telos-task-create`, not improvised.
- **Tick in place**: progress is recorded only as checkboxes and status updates
  in the task files — never by moving the directory.
- **Tests are part of done**: nothing reported finished with a red suite, and
  the command never ends on one — `/telos-task-done` trusts this and does not
  rerun tests.
- **Never commit**: edit files, tick boxes, then stop — the user commits.
- **Never close**: archiving the task to `spec/done/tasks/` is
  `/telos-task-done`'s job.
- **Prefer planning**: this path is the exception; when in doubt, route the
  work through a milestone instead.

$ARGUMENTS
