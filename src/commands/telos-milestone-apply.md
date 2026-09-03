---
description: Implement a planned milestone — pick the milestone (or one task in it), then execute plan.md step by step, ticking steps in place; independent steps run as parallel subagents, and the run pauses for review when the diff grows large
argument-hint: [version] [task-name]
---

Shared conventions (storage, naming, priorities, type prefixes): @.claude/telos-conventions.md

# Milestone Implementation Workflow (`/telos-milestone-apply`)

You implement work already planned by `/telos-milestone-create`. The milestone's
`plan.md` is the script: execute its steps, tick the `- [ ]` boxes in place as
each finishes, and leave the directory where it is — closing and archiving is
`/telos-milestone-done`'s job, never yours.

Input: `$ARGUMENTS`

- **No arguments** → the next milestone per the shared next-work rule: the
  lowest-version directory under `spec/milestones/`. None planned → say so and
  point at `/telos-milestone-create`.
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

### 3. Implement — step by step

The plan's order is the order. Per step:

1. Say which step (and task handle) is starting.
2. Implement it — in-line, or in a subagent per the **step execution with
   agents** rules in the shared conventions: independent steps in different
   tracks/files run as parallel agents; a step with large exploration and a
   small diff is delegated; small steps, same-file steps, and dependent chains
   stay in-line or in one agent so each step sees the previous one's code.
   A step marked "blocked by" waits for the step it names.
3. Run the tests that step names, tick its `- [ ]` box in `plan.md` **in
   place**, and tick the acceptance criteria its task's `detail.md` now
   satisfies. A task is complete when all its steps are ticked — the directory
   never moves.

**Stop for review** per the **review checkpoints** rules in the shared
conventions — roughly every ~5 files / ~300 lines / 3 steps, at a finished
track, or after anything touching auth, security, migrations, or deletions.
Report the files changed and steps ticked, name the next step, and wait. With
parallel agents, the checkpoint is after the batch joins, not mid-flight.

If the review says the work is heading the wrong way, stop and route the fix
through `/telos-task-update` on the task in question: it re-evaluates the
design, rewrites that task's implementation plan, and re-merges the affected
`plan.md` steps (ticked steps stay frozen). Resume from the rewritten plan —
never re-plan here.

### 4. Verify

Run the project's full test suite once the scoped steps are done — determine how to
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

- **The plan is the script**: steps are executed in plan order, one at a time;
  no work outside the scoped steps. A gap goes back through
  `/telos-task-update` (which re-merges the plan) or
  `/telos-milestone-update`, never improvised mid-run.
- **Stop before the user drowns**: review checkpoints are honored — a long run
  of unreviewed change is paused and handed over, not pushed through because
  the plan had more steps.
- **Agents serve the plan**: subagents are used where they help (parallel
  independent steps, noisy exploration) and skipped where they don't; each
  gets its task's spec and its step verbatim and invents no scope.
- **Tick in place**: progress is recorded only as checkboxes in `plan.md` and
  status updates in the task files — never by moving directories.
- **Tests are part of done**: no step reported finished with a red suite, and
  the command never ends on one — `/telos-milestone-done` trusts this and does
  not rerun tests.
- **Never commit**: edit files, tick boxes, then stop — the user commits.
- **Never close**: archiving the milestone is `/telos-milestone-done`'s job.

$ARGUMENTS
