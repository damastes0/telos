---
description: Implement a planned milestone — pick the milestone (or one task in it), then execute plan.md, ticking steps in place; independent tasks run as parallel agents, dependent tracks under a supervisor agent
argument-hint: [version] [task-name]
---

Shared conventions (storage, naming, priorities, type prefixes): @.claude/telos-conventions.md

# Milestone Implementation Workflow (`/telos-apply`)

You implement work already planned by `/telos-milestone`. The milestone's
`plan.md` is the script: execute its steps, tick the `- [ ]` boxes in place as
each finishes, and leave the directory where it is — closing and archiving is
`/telos-milestone-done`'s job, never yours.

Input: `$ARGUMENTS`

- **No arguments** → the next milestone per the shared next-work rule: the
  lowest-version directory under `spec/milestones/`. None planned → say so and
  point at `/telos-milestone`.
- **One argument** (`<version>`) → that milestone. Unknown version → list what
  exists under `spec/milestones/` and ask.
- **Two arguments** (`<version> <task-name>`) → implement just that task
  (stable `TYPE-slug` handle; priority prefix optional) within that milestone.
  Task not in the milestone → show the milestone's tasks and ask.

## Workflow

### 1. Load the milestone

Read `plan.md` and every task's `detail.md` (and `design.md` where present).
Note which steps are already ticked — only unticked, unblocked steps are work.
Nothing unticked left → say the milestone looks complete and suggest
`/telos-milestone-done`.

### 2. Choose scope (the gate)

- **Task given** → scope is that task's plan steps, plus any unticked steps it
  is marked "blocked by" — name those prerequisites before starting; if the
  user wants the task without them, stop and explain the block.
- **Whole milestone, one task or a small plan** → confirm the scope in one line
  and proceed.
- **Whole milestone, multiple tasks / large plan** → present the tasks (one
  line each, with track and remaining-step count) and ask which to implement,
  offering **all** as an option. The user's pick is the scope.

North-star guard applies: if executing the scope would drift off-path, flag it
here per the guard protocol before writing code.

### 3. Implement

Follow `plan.md`'s tracks — they already encode the dependencies:

- **One task or one track in scope** → implement it yourself, step by step, in
  plan order.
- **Multiple independent tracks/tasks (no cross-dependencies)** → launch one
  agent per track/task, in parallel. Each agent gets: the plan steps it owns,
  the task's `detail.md`/`design.md` paths, the repo rules pointer
  (`CLAUDE.md` + `.claude/rules/`), and the instruction to tick its plan steps
  in place and run the tests for what it touched.
- **A group of interdependent tasks (one track, several tasks)** → one
  **supervisor agent** for the track, instructed to work the steps in order
  and delegate each individual task to its own sub-agent, integrating results
  between steps.

Cross-track "blocked by" markers are the only ordering constraints between
agents — don't start a step whose blocker is unticked.

Every agent (and you) obeys the repo rules: security and performance standards
are non-negotiable, behavior changes ship with tests where the project's
instructions say they live, and
plan checkboxes are ticked in `plan.md` as steps finish — the plan stays the
progress board.

### 4. Verify

Run the project's full test suite after all agents finish — determine how to
run it from the project itself (`CLAUDE.md`, README, tooling config), never
assume a command — green is part of done. Failures: fix and rerun until the suite is green — **this
command does not end while any test is red**. A failure genuinely outside the
scoped plan steps (pre-existing, unrelated) is still fixed if trivial;
otherwise report it explicitly as a blocker rather than expanding into it —
but never tick a step or report the scope done over a red suite.

### 5. Report

Summarize: which steps/tasks were implemented (and by which agent, when
parallel), test results, what remains unticked in the milestone, and the next
step — the next unticked plan step, or `/telos-milestone-done` if everything
is ticked. Remind that the user reviews and commits.

## Ground rules

- **The plan is the script**: no work outside the scoped plan steps; a gap in
  the plan goes back through `/telos-task` / `/telos-milestone-update`, not
  improvised.
- **Tick in place**: progress is recorded only as checkboxes in `plan.md` and
  status updates in the task files — never by moving directories.
- **Tests are part of done**: no step reported finished with a red suite, and
  the command never ends on one — `/telos-milestone-done` trusts this and does
  not rerun tests.
- **Never commit**: edit files, tick boxes, then stop — the user commits.
- **Never close**: archiving the milestone is `/telos-milestone-done`'s job.

$ARGUMENTS
