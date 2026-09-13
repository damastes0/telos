---
description: Triage the whole open-task board — distribute spec/tasks/ into right-sized releases (urgent work may join an existing milestone if it fits), confirm the roadmap, then write it to spec/release-plan.md for /telos-milestone-create to assemble release by release
argument-hint: [constraints/notes]
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — the release plan: @.claude/telos/telos-conventions-release.md
Shared conventions — milestone plan format: @.claude/telos/telos-conventions-plan.md

# Milestone Planning Workflow (`/telos-plan`)

You plan the release roadmap: read **every** open task in `spec/tasks/` and
decide *which task ships in which version*. That decision is this command's
whole job, and `spec/release-plan.md` is its whole output — assembling a
release stays with the existing workflows (`/telos-milestone-create` for a new
version, `/telos-milestone-update` for growing an existing one), which read
that file, never a forked copy of their logic.

This is a **synchronous interview**: nothing is created or moved until the
user has approved the distribution.

Input: `$ARGUMENTS` — optional free-form constraints on the distribution
(e.g. "ship the auth work first", "nothing breaking this quarter"). Empty →
plan the whole open board.

## Workflow

### 1. Survey the board

- **Start with `.claude/telos/telos.sh board`** — one call for every open task's
  priority, title, and dependencies, plus the planned milestones and their step
  counts. That is the whole survey for grouping purposes; reading twenty
  `detail.md` files to recover twenty titles is exactly what it replaces.
- Read the `detail.md` of the tasks whose **grouping is actually in question** —
  where the one-line title doesn't settle which release it belongs to, or where
  a dependency looks wrong. `telos.sh show <task>` gives criteria and
  dependencies without the problem prose. A task whose placement is obvious
  from the board line needs no read.
- Read every existing `spec/milestones/<version>/` — its `plan.md` and tasks —
  additions are judged against what's already planned, not in isolation.
- Read `spec/release-plan.md` if one exists: this run replaces it, so its
  releases are a starting point to confirm, cut, or reorder — not a constraint.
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

### 4. Write the roadmap (`spec/release-plan.md`)

Write the approved distribution to `spec/release-plan.md` in the **release
plan** format from the shared conventions — releases in shipping order, each
with its bump level, tentative version, one-line rationale, and its tasks by
`<TYPE>-<slug>` handle. An entry that grows a milestone already under
`spec/milestones/` is marked `(existing milestone)`.

The file replaces any earlier one wholesale; nothing else is created or moved
here. Versions in it stay tentative — `/telos-milestone-create` derives the
real one when it assembles the release, and each workflow's own checks
(dependency closure, version sanity, plan writing, its gate) run then, not
now.

→ **Output**: `spec/release-plan.md`, the roadmap as approved

### 5. Report

Summarize the roadmap as written: each release with its tentative version and
tasks, what stayed in the backlog, and the first release to assemble — run
`/telos-milestone-create` with no arguments to build it (or
`/telos-milestone-update <version>` when that first entry grows an existing
milestone). Remind that the user reviews and commits.

## Ground rules

- **Distribution only**: this command decides the grouping and writes it down;
  milestone mechanics live in `/telos-milestone-create` and
  `/telos-milestone-update` — never fork their logic here, and never assemble a
  milestone from this command.
- **Right-sized releases**: a milestone too big to review and roll back as one
  unit is mis-grouped, not ambitious.
- **Fit before urgency**: an existing milestone grows only when the task truly
  fits its theme, version, and size.
- **No task skipped silently**: every open task either lands in a milestone or
  is explicitly left in the backlog with a reason.
- **Dependencies point backward**: no task ships before something it requires.
- **North star first**: drift in any group gets flagged at the gate per the
  guard protocol.
- **A plan, not a milestone**: the roadmap is a proposal until a release is
  assembled — no version directory, no task moved, no version claimed.
- **Never commit**: write `spec/release-plan.md`, then stop — the user
  commits.

$ARGUMENTS
