---
description: Add tasks to an existing milestone — resolve dependencies, verify the version still fits, confirm scope, move the tasks in, and merge them into plan.md
argument-hint: <version> <task-name> [task-name ...]
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — task files, plans & capabilities: @.claude/telos/telos-conventions-tasks.md
Shared conventions — the release plan: @.claude/telos/telos-conventions-release.md
Shared conventions — milestone plan format: @.claude/telos/telos-conventions-plan.md

# Milestone Update Workflow (`/telos-milestone-update`)

You add tasks to an **existing** milestone created by `/telos-milestone-create`. Same
rigor as creation — dependency closure, consistency checks, a confirmation
gate — with one hard constraint: **the milestone version never changes**.

This is a **synchronous interview**: nothing is moved and the plan is not
rewritten until the user has approved the addition.

Input: `$ARGUMENTS` — the milestone version first, then one or more task names
(`TYPE-slug` or the full `P<prio>-<TYPE>-<slug>` directory name). **Both are
required** — with no version, list the directories under `spec/milestones/`
and ask which one; with no tasks, list the open tasks in `spec/tasks/` and ask
which to add.

## Workflow

### 1. Resolve the milestone and the tasks

- The version must match an existing `spec/milestones/<version>/` directory —
  unknown version → show what exists and ask. Never create a milestone here;
  that's `/telos-milestone-create`.
- **Misconfiguration check**: **run `.claude/telos/telos.sh lint` and read its
  output** — it is the detection half of the **version-sanity rules** in the
  shared conventions, and it also catches the board problems an addition would
  drag in (a duplicate task handle, a task with no `detail.md`). On any
  finding, stop and ask, offering the remedies those rules list. Never grow a
  milestone whose version conflicts with reality. If the script isn't
  installed, check the rules by hand and say so.
- Read the milestone's `plan.md` and the `detail.md` of every task already in
  it — additions are planned against what's there, not in isolation.
- Match each task argument against `spec/tasks/` exactly as in
  `/telos-milestone-create` step 1: accept the stable handle, suggest closest matches
  on a miss, note tasks already in this milestone (nothing to do), in another
  milestone, or in `spec/done/`.

→ **Output**: target milestone loaded, requested task set fully read

### 2. Dependency closure & consistency (same as creation)

- Run the **dependency-closure rules** from the shared conventions over the
  **combined** set (existing milestone tasks + additions).
- Dependencies already inside the milestone are satisfied — don't re-add them,
  but do say when an addition depends on one ("FEAT-x builds on FEAT-y, already
  in this milestone").
- Identify **gaps**: work the additions require that no task covers, or
  conflicts with the existing plan (two tasks now touching the same seam with
  different designs). A gap needs `/telos-task-create` first; a conflict needs a
  decision at the gate.
- **Every blocker ships with an alternative.** Whenever something argues
  against adding a task — a gap, a conflict, a version mismatch (step 3), a
  blocked dependency, north-star drift — never just refuse: state the reason
  in one line and propose the concrete way forward (file the missing task via
  `/telos-task-create` and retry; defer the task to the next milestone via
  `/telos-milestone-create`; pick one of the conflicting designs; the on-path
  alternative per the guard protocol). The user chooses; the default
  recommendation comes first.

→ **Output**: complete addition list, gaps and conflicts named — each blocker
paired with an alternative

### 3. Version fit check (the constraint)

- The version is **fixed**. Re-derive the bump level for the combined task set
  per `/telos-milestone-create` step 3 and compare:
  - Fits (additions don't exceed the bump the version already encodes) →
    proceed.
  - Exceeds it (e.g. a `FEAT-` into a patch release, a breaking change into a
    minor) → **stop and say so**. Offer the choices: drop the offending
    task(s) from this addition (recommended — it belongs in the next
    milestone via `/telos-milestone-create`), or the user explicitly overrides.
    Never silently ship a version that lies about its content.

→ **Output**: confirmation the version still describes the milestone

### 4. Confirm shape (the gate)

Present for approval in one message: the milestone and its unchanged version,
the tasks being added (requested vs. auto-added), any version-fit override in
play, unresolved conflicts with their options (recommendation first), and
anything notable per the guard protocol (P1 preemption, north-star drift).

**Nothing is moved until the user agrees.** If they cut or add tasks, redo
steps 2–3 for the new set and confirm again.

→ **Output**: user-approved addition list

### 5. Move the tasks and merge the plan

Adjusting `plan.md` is **part of the addition, not optional follow-up** — a
task sitting in the milestone directory without its steps in the plan is an
unfinished update.

1. `git mv` each approved task directory from `spec/tasks/` into
   `spec/milestones/<version>/` (names unchanged). If `spec/release-plan.md`
   lists any of them, remove them from their release there — and remove the
   release itself once it holds no tasks (delete the file if none is left).
   The roadmap only ever holds work that hasn't been assembled.
2. Update `plan.md` — **merge, don't append**, keeping the **plan format**
   from the shared conventions. Take the addition's `## Implementation plan`
   steps from its `design.md` and fold them into the existing plan the same
   way `/telos-milestone-create` step 7 builds one:
   - slot each new step into the track its dependencies put it in — or open a
     new parallel track when the addition is independent of the existing work;
   - **reorder within the unticked remainder** so foundations the addition
     brings (types, storage, helpers) land before the steps that will use
     them, and so an existing unticked step that could now build on the
     addition's code is moved after it — interleaving across tasks is
     expected, not avoided;
   - re-plan any existing step whose seam the additions touch, noting every
     task it now serves, and keep the rest intact;
   - split an addition too big for one step into plan substeps, each keeping
     its task's `<TYPE>-slug` handle.
   **Ticked steps are frozen**: already-completed steps (`- [x]`) are never
   reordered or rewritten — if the addition invalidates completed work, say so
   at the gate and let the user decide (a follow-up task, or accepting the
   rework).
3. Clarify open implementation decisions before writing, exactly as in
   `/telos-milestone-create` step 7 — targeted multiple-choice questions,
   recommendation first.
4. **Refresh the recorded baseline.** The plan's baseline block was taken when
   it was written; the additions arrive against today's tree. Re-run the
   project's checks and update the block (commit and date included), noting any
   that has gone red since — that is a finding for the report, not a step to
   plan around. Nothing else in the plan changes because of it.
5. **Refresh the `## Coverage` table.** Add a row for every acceptance
   criterion the additions bring, and update the rows of any existing step the
   merge re-planned or re-pointed. Re-check it **in both directions** per the
   shared conventions — every criterion has a step, every step serves a
   criterion. A gap stops the update and goes to the user with its cause and
   the fix, exactly as at creation: the whole reason interleaving into an
   existing plan is allowed is that this table catches what it drops.

→ **Output**: tasks in the milestone directory, `plan.md` coherent again

### 6. Report

Summarize: the milestone and version (unchanged), the tasks added (marking
auto-added dependencies), how `plan.md` changed — including any existing
unticked step that moved so it can build on the addition — the refreshed
baseline, naming any check that has gone red since the plan was written, any
coverage gap found and how it was resolved, any standing principle the grown
scope now bends — and the **next step to work on** under the merged plan. Remind that the user
reviews and commits the moves themselves.

## Ground rules

- **Version is immutable** — a mismatch between content and version blocks the
  addition; resolving it is the user's explicit call, never a silent bump.
- **At least one task, one existing milestone** — new milestones go through
  `/telos-milestone-create`, new ideas through `/telos-task-create`.
- **Same rigor as creation**: closure, gap check, and gate are never skipped
  because "it's just one task".
- **No silent scope growth**: every auto-added dependency is named and
  justified before the gate.
- **Plan stays true**: `plan.md` is adjusted in the same update that moves the
  tasks — baseline and `## Coverage` table included — never left for later.
- **The merge proves itself**: coverage is re-checked both ways after every
  addition; a criterion with no step, or a step serving none, stops the update.
- **Detection is the linter's job**: version sanity and board consistency come
  from `.claude/telos/telos.sh lint`, not from comparing names by eye.
- **One merged plan, optimized for implementation**: additions are merged from
  the task's own implementation plan and may reorder the unticked remainder so
  foundations come first and later steps stand on finished code; completed
  steps are never reshuffled.
- **Refusals come with a path**: any reason to keep a task out is stated
  plainly together with at least one alternative approach for the user to
  choose from.
- **North star first**: drift in the grown scope gets flagged at the gate per
  the guard protocol — including any standing principle the combined scope
  bends that the individual tasks did not.
- **Never commit**: move files and update the plan, then stop — the user
  commits.

$ARGUMENTS
