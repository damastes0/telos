---
description: Triage the whole open-task board — distribute spec/tasks/ into right-sized milestones (urgent work may join an existing one if it fits), confirm the roadmap, then assemble each milestone via the existing workflows
argument-hint: [constraints/notes]
---

Shared conventions (storage, naming, priorities, type prefixes): @.claude/telos-conventions.md

# Milestone Planning Workflow (`/telos-plan`)

You plan the release roadmap: read **every** open task in `spec/tasks/` and
decide *which task ships in which version*. That decision is this command's
whole job — assembling the milestones reuses the existing workflows
(`/telos-milestone-create` for new versions, `/telos-milestone-update` for growing an
existing one), never a forked copy of their logic.

This is a **synchronous interview**: nothing is created or moved until the
user has approved the distribution.

Input: `$ARGUMENTS` — optional free-form constraints on the distribution
(e.g. "ship the auth work first", "nothing breaking this quarter"). Empty →
plan the whole open board.

## Workflow

### 1. Survey the board

- List every task directory in `spec/tasks/` and read each `detail.md` (and
  `design.md` where present).
- Read every existing `spec/milestones/<version>/` — its `plan.md` and tasks —
  additions are judged against what's already planned, not in isolation.
- Empty board → say so and point at `/telos-task-create`; nothing to plan.

→ **Output**: full picture — open tasks and current milestones

### 2. Group into candidate milestones

Work by priority (P1 → P2 → P3), security/data-integrity first within a tier:

- **Urgent work first**: a task that must ship asap may join the existing
  lowest-version milestone — **only if it fits**: coherent with that
  milestone's theme and plan, within the bump level its version encodes, and
  without pushing it past reasonable size. If it doesn't fit, it leads the
  first *new* milestone instead — urgency alone never justifies a bad fit.
- **Everything else goes to new milestones**, grouped by cohesion: tasks that
  share a dependency track, seam, or theme ship together. The
  **dependency-closure rules** from the shared conventions apply within each
  group, and a task never lands in an earlier milestone than a task it
  requires — dependencies point backward, never forward.
- **Right-sized, not huge**: every release is an update risk to running
  applications — each milestone must stay small enough to review, test, and
  roll back as **one unit**. Heuristics: one theme per milestone; roughly one
  dependency track or a handful of tasks; breaking (major) changes isolated in
  their own milestone with nothing riding along; prefer several small releases
  over one big one. When in doubt, split.
- **Leftovers are fine**: low-priority tasks with no natural group stay in
  `spec/tasks/` — an explicitly unassigned backlog beats a padded milestone.

→ **Output**: draft distribution — ordered milestone groups plus a backlog

### 3. Propose the roadmap (the gate)

Present in one message, in shipping order:

- Each milestone: existing (grown) or new, its tentative bump level
  (patch/minor/major per `/telos-milestone-create` step 3 — exact versions are
  derived at assembly), its tasks one line each, and the grouping rationale.
- Tasks left in the backlog, each with its one-line reason.
- Anything notable: dependencies blocked on unfinished design work (they need
  `/telos-task-create` first), or north-star drift in any group (guard protocol).

**Nothing is created or moved until the user agrees.** If they regroup, cut,
or add, redo step 2 for the change and confirm again.

→ **Output**: user-approved roadmap

### 4. Execute the approved roadmap

In roadmap order — earlier versions must exist before later ones stack on the
baseline:

- Growth of an existing milestone → run the `/telos-milestone-update` workflow
  for that version and task set.
- Each new milestone → run the `/telos-milestone-create` workflow for its task set.

The roadmap approval settles *scope*; each workflow's own checks (dependency
closure, version sanity, version derivation, plan writing, its gate) still
run — anything they surface stops and asks per their rules rather than being
waved through.

→ **Output**: milestones assembled, each with its `plan.md`

### 5. Report

Summarize the roadmap as created: each milestone with its final version and
tasks, what stayed in the backlog, and the first step to start on per the
next-work rule. Remind that the user reviews and commits.

## Ground rules

- **Distribution only**: this command decides the grouping; milestone
  mechanics live in `/telos-milestone-create` and `/telos-milestone-update` — never
  fork their logic here.
- **Right-sized releases**: a milestone too big to review and roll back as one
  unit is mis-grouped, not ambitious.
- **Fit before urgency**: an existing milestone grows only when the task truly
  fits its theme, version, and size.
- **No task skipped silently**: every open task either lands in a milestone or
  is explicitly left in the backlog with a reason.
- **Dependencies point backward**: no task ships before something it requires.
- **North star first**: drift in any group gets flagged at the gate per the
  guard protocol.
- **Never commit**: create and move files via the delegated workflows, then
  stop — the user commits.

$ARGUMENTS
