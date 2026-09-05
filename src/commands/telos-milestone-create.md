---
description: Assemble the next product version from named tasks — resolve dependencies, derive the semver bump, confirm scope, create spec/milestones/<version>/ with the tasks and one combined plan.md merged from their implementation plans, opening with the project's recorded check baseline
argument-hint: <task-name> [task-name ...]
---

Shared conventions (storage, naming, priorities, type prefixes): @.claude/telos-conventions.md

# Milestone Assembly Workflow (`/telos-milestone-create`)

You turn a set of already-defined tasks into the **next product version**: a
versioned milestone directory containing the tasks and a single combined
implementation plan. Tasks are defined first (via `/telos-task-create`); this command
only packages and plans them.

This is a **synchronous interview**: nothing is created or moved until the user
has approved both the task list and the version.

Input: `$ARGUMENTS` — one or more task names (`TYPE-slug` or the full
`P<prio>-<TYPE>-<slug>` directory name), whitespace-separated. **At least one
task is required** — if empty, list the open tasks in `spec/tasks/` and ask
which ones the next version should ship.

## Workflow

### 1. Resolve the tasks

- Match each argument against the directories in `spec/tasks/` (accept the
  stable `TYPE-slug` handle; the priority prefix may be omitted or stale).
- Unknown name → don't guess silently: show the closest matches from
  `spec/tasks/` (and note if it already sits in `spec/done/` or an existing
  `spec/milestones/` directory) and ask.
- Read every matched task's `detail.md` (and `design.md` where present).

→ **Output**: the user-requested task set, fully read

### 2. Dependency closure

Close the requested set per the **dependency-closure rules** in the shared
conventions: required open tasks pulled in transitively, *requires*
distinguished from *related*, a stop on unfinished dependencies (they need
`/telos-task-create` first), and every auto-added task reported with its one-line
reason.

→ **Output**: the complete task list for the version

### 3. Derive the version (semver)

- Baseline: milestones may be defined ahead for future releases, so check
  **both** sources and take the **highest** version found — never one as a
  fallback for the other:
  - every version directory under `spec/milestones/` (planned, possibly ahead
    of anything released) and the completed version directories under
    `spec/done/`;
  - the git version tags (`git tag`).
  If neither yields a version, propose a starting version and ask.
- **Misconfiguration check** — while scanning, verify the sources agree per
  the **version-sanity rules** in the shared conventions; on any collision,
  stop and ask, offering the remedies listed there.
- The new milestone stacks on top of that version — it must be **strictly
  higher** than every existing milestone directory and tag, so two planned
  milestones can never share or reorder versions.
- Bump by the *most significant* change in the task set:
  - Only fixes (`BUG-`, `SEC-`, `PERF-`) and invisible work (`REF-`, `TEST-`,
    `DOC-`) → **patch**.
  - Any new capability (`FEAT-`) that keeps existing users/apps working
    unchanged → **minor**.
  - Anything that breaks downstream users — removed/renamed public API or
    config, changed template/handler contracts, migrations that require manual
    action in stamped apps → **major**.
- State the derivation explicitly: the version it builds on (and which source
  set it — a planned milestone directory or a tag), the task(s) that set the
  bump level,
  and the resulting version. Type prefixes are a hint, not proof — a `REF-`
  that changes a public seam is still breaking; say so when you see it.
- **Propose the version to the user** — it is a proposal until the step-4
  gate approves it, never a silent decision.

→ **Output**: proposed version with one-paragraph justification

### 4. Confirm shape (the gate)

Present for approval in one message:

- The version and why.
- The full task list — requested vs. auto-added dependencies, each with its
  one-line title.
- Anything notable: a P1 elsewhere on the board that should preempt this, or
  north-star drift in the combined scope (guard protocol).

**Nothing is created until the user agrees.** If they cut or add tasks, redo
steps 2–3 for the new set (dependencies and version can both change) and
confirm again.

→ **Output**: user-approved version + task list

### 5. Record the baseline

Establish where the project actually stands, before anything moves — so the
commit you record still describes the tree you measured. Identify the project's
checks from its own instructions or tooling config (never assume a command),
run them, and note the result. One the project marks expensive or
local-run-only is recorded as *not run* rather than guessed at.

Step 7 carries the result into `plan.md` as the **recorded baseline** block
defined in the shared conventions: which checks, at which commit, green or red,
with a one-line cause for anything already failing. If one is red, say so in
the report at step 8 and offer to file it as its own task — a milestone never
inherits an unrelated repair as a hidden prerequisite.

This is the block `/telos-milestone-apply` reads to answer "is this failure
mine?" without stashing the work and re-running a suite to find out.

→ **Output**: the project's check results, ready for the plan

### 6. Create the milestone

1. Create `spec/milestones/<version>/`.
2. `git mv` every task directory from `spec/tasks/` into it (names unchanged —
   the directory name stays the task's identity).

→ **Output**: `spec/milestones/<version>/` populated

### 7. Plan the implementation (`plan.md`)

Write `spec/milestones/<version>/plan.md` following the **plan format** in the
shared conventions — parallel tracks grouped by dependency, `- [ ]` checklist
steps, small one-go steps (oversized tasks split into plan substeps), detailed
steps tied to acceptance criteria, merged seams. In addition:

- **Merge the tasks' implementation plans, don't restate them**: collect the
  `## Implementation plan` steps from every task's `design.md` and combine
  them into this one plan. **Interleaving is expected** — the milestone plan
  is not task-by-task. Reorder freely so that:
  - shared foundations (types, schema/storage, helpers, test fixtures) from
    *any* task are built first, once, and every later step of every task
    builds on them;
  - two tasks needing the same seam get one step serving both, not two
    near-duplicate steps that fight each other;
  - each step lands on code that already exists — no step waits on something
    planned later in the same track.
  Every step keeps the `<TYPE>-slug` handle(s) of the task(s) it serves, so
  the tasks' acceptance criteria stay traceable and a task is done when all
  its steps are ticked.
- **Name the reordering**: where the merged order departs from a task's own
  plan (a step pulled forward, two steps fused, one split), say so in one line
  in the report — the task's `design.md` plan stays as filed; the milestone
  plan is the executed script.
- A task whose steps are absorbed into other tracks still gets a one-line
  "covered by" note under its handle, so nothing looks dropped.

- **Clarify before writing, not after**: where the tasks leave a real
  implementation decision open (conflicting designs, an unspecified seam, a
  security or migration trade-off), **ask the user** — targeted
  multiple-choice questions, your recommended option first, grouped so one
  round of answers usually suffices. Don't ask what the code, the rules files,
  or the task specs already decide.
- End the plan with the milestone's **definition of done**: all task acceptance
  criteria met and ticked in place, the project's checks green (if any are
  defined — how to run them comes from the project's instructions or tooling
  config), and the milestone closed via `/telos-milestone-done` — tasks never
  leave the milestone directory individually. A check the baseline records as
  already red is **excluded** by name, with its cause — a milestone's
  definition of done never silently includes an unrelated repair.

→ **Output**: `plan.md` in the milestone directory

### 8. Report

Summarize: the version, the tasks in it (marking which were auto-added), where
the plan lives, the recorded baseline (naming any check that was already red,
or not run), how the tasks' own plans were reordered or fused in the merge,
and the **first step to start on** — one per track when tracks can run in
parallel. Point at `/telos-milestone-apply` to execute it. Remind that the user reviews and commits the moves
themselves.

## Ground rules

- **At least one task** — this command packages existing tasks; ideas without a
  task directory go through `/telos-task-create` first.
- **No silent scope growth**: every auto-added dependency is named and
  justified before the confirmation gate.
- **The user owns the gate**: version and content are proposed firmly, then
  deferred — nothing moves without explicit agreement.
- **Semver honestly**: when in doubt between two bump levels, present both with
  the deciding question rather than picking the flattering one.
- **One merged plan, optimized for implementation**: the milestone plan is
  built from the tasks' implementation plans and is free to reorder and
  interleave them — foundations first, seams shared, every step standing on
  finished code. Task-by-task execution order is never the goal in itself.
- **North star first**: if the combined scope drifts, flag it at the gate per
  the guard protocol.
- **Never commit**: create and move files, then stop — the user commits.

$ARGUMENTS
