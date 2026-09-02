---
description: Update an existing task — re-read its spec, fold in a described change, re-evaluate the issue and explore fixes with a domain-expert lens, and rewrite detail.md/design.md; any unresolved difference is put to the user
argument-hint: <task-name> <what changed>
---

Shared conventions (storage, naming, priorities, type prefixes): @.claude/telos-conventions.md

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
- Does the change now conflict with another open task or a milestone plan the
  task is part of? Flag it; if the task lives in a milestone, note that its
  `plan.md` step may need `/telos-milestone-update`'s attention (don't rewrite
  the plan here).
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
   section. Preserve any status/ticked criteria that still hold.
3. Update `design.md` if one exists and the change touches architecture or
   steps; add one only if the changed task now earns a real spec.
4. If the task is inside a milestone and the change affects its plan step, say
   so and point at `/telos-milestone-update`.

→ **Output**: task spec updated in place, ready for work

### 8. Report

Summarize: fields changed (before → after), any rename, criteria deltas, new
or dropped dependencies, whether a milestone plan needs follow-up, and where
the task now sits under the next-work rule. Remind that the user reviews and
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
- **Rename is a move**: a priority/type change is a `git mv`, never an in-file
  edit of the name.
- **Security is a must**: a security trade-off is acceptable only when the user
  spells it out and, after the risk is stated, accepts it — never assumed.
- **Scope stays honest**: a change that is really a new concern goes to
  `/telos-task-create`; a change that breaks a milestone plan is flagged for
  `/telos-milestone-update`.
- **North star first**: drift in the changed scope is flagged before the gate.
- **Never commit**: edit files (and `git mv` on rename), then stop — the user
  commits.

$ARGUMENTS
