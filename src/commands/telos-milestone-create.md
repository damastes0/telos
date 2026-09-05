---
description: Assemble the next product version from named tasks (or, with no arguments, the first release in spec/release-plan.md) — resolve dependencies, derive the semver bump, confirm scope, create spec/milestones/<version>/ with the tasks and one combined plan.md merged from their implementation plans, opening with the project's recorded check baseline and closing with the criterion-to-step coverage table
argument-hint: [task-name ...]
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — task files, plans & capabilities: @.claude/telos/telos-conventions-tasks.md
Shared conventions — the release plan: @.claude/telos/telos-conventions-release.md
Shared conventions — milestone plan format: @.claude/telos/telos-conventions-plan.md

# Milestone Assembly Workflow (`/telos-milestone-create`)

You turn a set of already-defined tasks into the **next product version**: a
versioned milestone directory containing the tasks and a single combined
implementation plan. Tasks are defined first (via `/telos-task-create`); this command
only packages and plans them.

This is a **synchronous interview**: nothing is created or moved until the user
has approved both the task list and the version.

Input: `$ARGUMENTS` — one or more task names (`TYPE-slug` or the full
`P<prio>-<TYPE>-<slug>` directory name), whitespace-separated.

**Empty arguments → the release plan decides.** If `spec/release-plan.md`
exists, take its **first release**: its task list is the task set, and its bump
level and tentative version are the starting proposal for step 3. If that first
entry is marked `(existing milestone)`, it is a growth entry — say so and stop,
pointing at `/telos-milestone-update <version>`. With no release plan and no
arguments, list the open tasks in `spec/tasks/` and ask which ones the next
version should ship.

## Workflow

### 1. Resolve the tasks

- Match each argument — or each handle in the release plan's first release —
  against the directories in `spec/tasks/` (accept the stable `TYPE-slug`
  handle; the priority prefix may be omitted or stale).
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

- Baseline: **run `.claude/telos/telos.sh version`**. It reports the highest
  released version (`spec/done/` and `git tag` together), every planned
  milestone, and the next free patch/minor/major above them — which is the
  whole derivation, done deterministically. Milestones may be planned ahead of
  anything released, so both sources count and the **highest** wins; the script
  already takes them together rather than using one as a fallback for the
  other. If it reports nothing released or planned, propose a starting version
  and ask.
- **Misconfiguration check** — **run `.claude/telos/telos.sh lint` and read its
  output** rather than comparing directory names against `git tag` by eye; it
  is the detection half of the **version-sanity rules** in the shared
  conventions, and it also catches the board problems that would corrupt this
  milestone (a duplicate task handle, a task with no `detail.md`). On any
  finding, stop and ask, offering the remedies those rules list. If the script
  isn't installed, fall back to checking the rules by hand and say so.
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
- A version written in `spec/release-plan.md` is a **proposal like any
  other**: derive the version from the baseline and the task set as above, and
  when the result differs from the planned one (the baseline moved, the set
  changed bump level), say so with the reason rather than honouring a stale
  number.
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
- **Standing principles**: read the non-negotiables in `spec/north_star.md` and
  name any task in this set that bends one, in one line each ("`REF-config-api`
  renames a public seam — the principle is no breaking changes without a major
  bump"). They were checked when each task was filed *individually*; the
  combined scope is the first place a milestone-level violation becomes
  visible, and this gate is the last place it is cheap to fix. Nothing is
  silently waved through. If the user accepts a bend, it becomes a
  **`## Principle exceptions` row** in `plan.md` (step 7) — principle, the task
  that bends it, why it was accepted, and **what would undo it**. Ask for that
  last column explicitly; it is the one that lets a later reader check whether
  the exception still holds, and `telos.sh lint` fails a row without it. A bend
  the user does not accept is not a row — it goes back to the task.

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

A full check run is long, noisy output that the rest of this command has no use
for. Hand it to `telos-fact-checker` — "run these, report pass/fail per check
and quote the cause of any failure" — and record its summary; the log itself
never needs to reach this context.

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
3. If `spec/release-plan.md` lists this release, remove that entry — it is
   assembled now, and a plan holding it twice sends the next run at tasks that
   already moved. Tasks that were added here but listed under a *later*
   release are removed from that release's list too. Delete the file if no
   release is left in it.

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

- **Record the accepted bends — `## Principle exceptions`**: every standing
  principle the step-4 gate surfaced *and the user accepted* becomes a row, in
  the format the shared conventions define. No bend accepted → no section. A
  bend the user rejected is not recorded here; it changed the scope instead.
- **Prove the merge lost nothing — the `## Coverage` table**: interleaving
  steps across tasks is exactly the operation that drops one. Before the plan
  is finished, build the criterion-to-step table defined in the shared
  conventions and check it **in both directions**:
  - every acceptance criterion of every task in the milestone maps to at least
    one step — a criterion with none is work this milestone would only discover
    it never did at `/telos-milestone-done`, after implementation, at the close
    gate;
  - every step maps to at least one criterion — a step serving nothing is
    either unrequested scope or a criterion missing from a task's `detail.md`.

  A gap either way **stops the plan** and goes to the user with its cause and
  the fix (add the step; add the criterion via `/telos-task-update`; drop the
  step). Never close a gap by inventing a criterion to justify a step you
  already wrote. Once the merge has broken the tasks' own plans apart, this
  table is the only place their criteria stay traceable.
- **Clarify before writing, not after**: where the tasks leave a real
  implementation decision open (conflicting designs, an unspecified seam, a
  security or migration trade-off), **ask the user** — targeted
  multiple-choice questions, your recommended option first, grouped so one
  round of answers usually suffices. Don't ask what the code, the rules files,
  or the task specs already decide.
- End the plan with the milestone's **definition of done**: all task acceptance
  criteria met and ticked in place, every row of the `## Coverage` table
  satisfied, the project's checks green (if any are defined — how to run them
  comes from the project's instructions or tooling config), and the milestone
  closed via `/telos-milestone-done` — which promotes the verified criteria
  into `spec/capabilities/` and archives the directory whole; tasks never leave
  it individually. A check the baseline records as
  already red is **excluded** by name, with its cause — a milestone's
  definition of done never silently includes an unrelated repair.

→ **Output**: `plan.md` in the milestone directory

### 8. Report

Summarize: the version, the tasks in it (marking which were auto-added), where
the plan lives, the recorded baseline (naming any check that was already red,
or not run), how the tasks' own plans were reordered or fused in the merge, any
coverage gap found and how it was resolved, any standing principle the scope
bends and the decision taken on it, the release-plan entry consumed (and what
now sits first in it), and the **first step to start on** — one
per track when tracks can run in parallel. Point at `/telos-milestone-apply` to execute it. Remind that the user reviews and commits the moves
themselves.

## Ground rules

- **At least one task** — from the arguments or the release plan's first
  release; this command packages existing tasks, and ideas without a task
  directory go through `/telos-task-create` first.
- **The release plan proposes, this command decides**: its task set is taken
  as given (subject to the step-4 gate), its version never is — versions are
  always derived against the real baseline.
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
- **The merge proves itself**: the `## Coverage` table is written and checked
  both ways before the plan is done. A criterion with no step, or a step with
  no criterion, stops the plan — the whole point of being free to interleave is
  that something has to catch what interleaving drops.
- **Detection is the linter's job**: version sanity and board consistency come
  from `.claude/telos/telos.sh lint`, not from comparing names by eye; the remedies
  stay a conversation with the user.
- **North star first**: if the combined scope drifts, flag it at the gate per
  the guard protocol — and name every standing principle the combined scope
  bends, which no single task's filing could have seen.
- **Never commit**: create and move files, then stop — the user commits.

$ARGUMENTS
