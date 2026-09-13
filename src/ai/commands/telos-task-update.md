---
description: Update an existing task — re-read its spec, fold in a described change, re-evaluate the issue and explore fixes with a domain-expert lens, then rewrite detail.md/design.md including the implementation plan (and re-merge the milestone plan if the task sits in one); any unresolved difference is put to the user
argument-hint: <task-name> <what changed>
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — task files, plans & capabilities: @.claude/telos/telos-conventions-tasks.md
Shared conventions — milestone plan format: @.claude/telos/telos-conventions-plan.md

# Task Update Workflow (`/telos-task-update`)

You revise a task that was already filed by `/telos-task-create` — new
information, a changed requirement, a sharper problem statement, a corrected
priority, extra or dropped acceptance criteria. Same rigor as creation: the
issue is re-evaluated, the design is questioned by the relevant domain expert,
and a real solution/fix is explored before anything is rewritten.

This is a **synchronous interview**: I re-read the task, work out what the
change implies, and — on **any** difference I cannot resolve without you
(scope, priority, type, conflicting criteria, a solution with real trade-offs,
north-star drift) — I stop and ask, with my best-guess answer attached. No
ghostwriting.

Input: `$ARGUMENTS` — the task name first (stable `TYPE-slug` handle, priority
prefix optional), then a description of the change in any shape. **Both are
required**:

- No task name → list `spec/tasks/` and ask which one.
- No change description → ask what should change about the task.
- Unknown task name → suggest closest matches in `spec/tasks/`; if it is in
  `spec/milestones/<version>/`, say so and update it there in place (never
  move it out); if it is in `spec/done/`, stop — a closed task is reopened
  deliberately, not edited.

## Workflow

### 1. Load the task and restate the change

- Read the task's `detail.md` and `design.md` (if present) in full.
- Restate the requested change in one sentence and name exactly which parts of
  the spec it touches (problem, scope, criteria, priority, type, dependencies).
- If the change is really a **new, separate** concern rather than a revision of
  this one, say so and point at `/telos-task-create` instead of bloating this
  task.

→ **Output**: current task understood, change scoped to specific fields

### 2. Re-evaluate the issue (is the problem still stated correctly?)

Treat the update as a chance to verify the task describes a real problem, not
just to append text:

- Explore the code the task and the change touch — grep the area, identify the
  domain (database? UI? handler? infrastructure?).
- For a `BUG-`/`SEC-`/`PERF-` task: confirm the issue is real and current
  (still reproduces, still present in the code), and locate the **root cause**,
  not just the reported symptom — check sibling call sites that share it.
- For a `FEAT-`/`REF-`/`DOC-`/`TEST-` task: confirm the described outcome is
  still wanted and not already delivered or superseded by other work.
- Re-check `spec/tasks/` and `spec/done/` for tasks that now overlap, and
  `spec/milestones/`/`spec/north_star.md` for fit after the change.
- Re-read `spec/capabilities/` for the area: a `BUG-` task is usually a
  violation of a requirement already written there, and a `FEAT-` whose
  behavior has since shipped is superseded rather than updated.

If the re-evaluation contradicts the requested change (issue no longer exists,
already fixed, change conflicts with another task), stop and put the options
to the user.

→ **Output**: confirmed (updated) problem statement, root cause for a fix

### 3. Domain expert review & solution exploration (is the fix designed well?)

Adopt the relevant specialist lens (DB engineer for data paths, UX designer
for UI, security engineer for auth, backend designer for APIs, performance
engineer for hot paths; for refactors/tests/docs — blast radius and the reader
question that proves it done). Then:

- Ask **2–4 design questions** whose answers change the task — each shipped
  with my best-guess answer.
- **Explore concrete solution / fix options**: sketch the viable approaches for
  the changed task, name the trade-offs, and recommend one. If two approaches
  are genuinely balanced, that is a user decision — present both, recommend
  first, ask.
- Any doubt about the approach, a hidden dependency, a migration/backfill
  need, a security implication → ask, don't assume.

→ **Output**: refined task with design decisions and a chosen fix approach

### 4. Re-classify if the change moved it

Re-derive **type prefix** and **priority** per the conventions after the
change; if either moves, propose the new `P<prio>-<TYPE>-<slug>` name with a
one-line reason and name 1–2 neighboring tasks at the new priority so the user
can compare. A `SEC-` issue being dropped to `P3` gets the hardest push-back.

→ **Output**: unchanged name, or an agreed rename (`git mv`)

### 5. Reconcile acceptance criteria

Show the current criteria and the proposed set side by side — added, removed,
reworded — each still a testable, observable outcome. The user confirms,
refines, or rejects each delta. Don't inflate a trivial task; don't quietly
drop a criterion that still matters.

→ **Output**: agreed acceptance-criteria list

### 6. Dependencies, conflicts & north star

- Do the changed scope or criteria add or remove a blocking dependency? Update
  `**Dependencies / related:**` using stable `<TYPE>-<slug>` handles.
- **Shipped behavior** (`spec/capabilities/`): re-run the regression check
  against the *changed* criteria — a criterion that was compatible with shipped
  behavior before the update may not be now. Rewrite `**Supersedes:**` to match
  the new criteria exactly: requirements no longer contradicted come off the
  list, newly contradicted ones go on it. An accidental contradiction is a
  regression — stop and ask, per `/telos-task-create` step 6.
- Does the change now conflict with another open task or a milestone plan the
  task is part of? Flag it. If the task lives in a milestone, name the
  `plan.md` steps the change touches (its own, and any other task's unticked
  steps that leaned on the old design) — step 7 re-merges them. Adding or
  removing a *task* from the milestone is still
  `/telos-milestone-update`'s job.
- North-star check on the changed scope — flag drift per the guard protocol
  before writing.

→ **Output**: dependencies current, conflicts surfaced with options

### 7. Confirm and rewrite (the gate)

Present in one message for approval: the change, every field it touches
(before → after), any rename, criteria deltas, unresolved conflicts with
options (recommendation first), and anything notable per the guard protocol.

**Nothing is written until the user agrees.** Then:

1. If the priority/type changed: `git mv` the task directory to the new name.
2. Rewrite `detail.md` — merge the change into the existing structure (keep the
   `/telos-task-create` `detail.md` shape), don't append a loose "Update:"
   section. Preserve any status/ticked criteria that still hold. Reconcile
   `**Assumptions:**` in the same pass: an assumption this change *answers* is
   deleted (it is now a stated requirement), one it *invalidates* is replaced,
   and any new answer taken without asking is added with its reason. A stale
   assumption is worse than none — it reads as a decision nobody made.
   Rewrite `**Supersedes:**` per step 6.
3. Update `design.md` — architecture and chosen approach — and **rewrite its
   `## Implementation plan`** per the task-implementation-plan rules in the
   shared conventions: re-split the changed approach into small ordered steps.
   Steps already implemented and ticked stay ticked; drop steps the change
   made pointless (say which), add the new ones, and re-order so foundations
   still come first. A task that had no plan gets one now.
4. **If the task lives in `spec/milestones/<version>/`, fix that plan in the
   same pass** — a milestone plan that still scripts the old design is a
   broken plan, not a follow-up. Re-merge this task's rewritten steps into
   `plan.md` exactly as `/telos-milestone-create` step 7 merges them
   (interleaved, foundations first, seams shared, each step keeping its
   `<TYPE>-slug` handle), touching only unticked steps:
   - already-ticked steps are frozen — if the change invalidates completed
     work, name it at the gate and let the user choose (rework now, or a
     follow-up task);
   - unticked steps of *other* tasks that depended on the old design are
     re-planned too, and every one you move is listed in the report;
   - if the change means the milestone needs a task it doesn't have, stop and
     point at `/telos-task-create` + `/telos-milestone-update` —
     don't invent one here;
   - **refresh the plan's `## Coverage` table** for the criteria and steps that
     moved, and re-check it both ways per the shared conventions. A criterion
     added by this update with no step, or a step left serving nothing after a
     criterion was dropped, is exactly the breakage this update introduces —
     catch it here, not at the close gate.

→ **Output**: task spec and implementation plan updated in place — plus the
milestone `plan.md` re-merged when the task belongs to a milestone — ready for
work

### 8. Report

Summarize: fields changed (before → after), any rename, criteria deltas,
assumptions added / answered / invalidated, changes to `**Supersedes:**`, new
or dropped dependencies, how the task's implementation plan changed (steps
added / dropped / reordered, which stayed ticked), how the milestone `plan.md`
and its coverage table were re-merged if applicable, and where the task now
sits under the next-work rule. If an apply run was interrupted to make this change, name the step to
resume from. Remind that the user reviews and
commits.

## Ground rules

- **Always sync**: I ask, you answer, I document — every question carries a
  proposed answer, and any difference I can't resolve alone is put to you.
- **Re-evaluate, don't just append**: the issue is re-confirmed and the root
  cause re-located as part of the update.
- **Explore the fix**: viable solution approaches are sketched with trade-offs
  and a recommendation before the spec is rewritten — no improvised design.
- **Domain expertise**: the relevant specialist lens challenges the changed
  design.
- **Merge, don't bolt on**: the updated `detail.md`/`design.md` reads as one
  coherent spec, not an original plus a changelog.
- **Assumptions are reconciled, not accumulated**: one the change answers is
  deleted, one it invalidates is replaced. The field always describes the
  current task.
- **Re-check against shipped behavior**: `**Supersedes:**` is rewritten to
  match the changed criteria; an accidental contradiction with
  `spec/capabilities/` stops the update.
- **Rename is a move**: a priority/type change is a `git mv`, never an in-file
  edit of the name.
- **Security is a must**: a security trade-off is acceptable only when the user
  spells it out and, after the risk is stated, accepts it — never assumed.
- **Plans follow the design**: the task's `## Implementation plan` is rewritten
  with the spec, and a milestone `plan.md` containing the task is re-merged in
  the same pass — its `## Coverage` table included — never left describing a
  design that changed. Ticked steps are frozen; invalidated completed work is
  the user's call.
- **Scope stays honest**: a change that is really a new concern goes to
  `/telos-task-create`; adding or removing tasks in a milestone stays
  `/telos-milestone-update`'s job.
- **North star first**: drift in the changed scope is flagged before the gate.
- **Never commit**: edit files (and `git mv` on rename), then stop — the user
  commits.

$ARGUMENTS
