# Telos conventions — milestone planning

Dependency closure, version sanity, and the format of a milestone `plan.md` —
its tracks, recorded baseline, and coverage table. Loaded by the commands that
assemble, grow, or execute a milestone plan. Read with `telos-conventions.md`
(core).

## Dependency closure (milestone assembly)

When assembling or growing a milestone, close the task set over dependencies:

- From each task's `**Dependencies / related:**` line (and anything its
  detail/design text names as a prerequisite), pull in the open tasks in
  `spec/tasks/` the set **requires** — transitively, until closed.
- Distinguish *requires* (goes in) from *related* (mentioned only) — only pull
  in what the set cannot ship without.
- A dependency that is itself unfinished design work (no clear `detail.md`)
  blocks — it needs `/telos-task-create` first.
- Report every auto-added task with a one-line reason ("FEAT-avatars requires
  FEAT-file-storage: avatars are stored through it") — no silent scope growth.

## Version sanity (misconfiguration check)

Milestone versions must agree with reality. **Detection is not a judgement
call — run `.claude/telos/telos.sh lint` and read its output** rather than comparing
directory names against `git tag` by eye. It reports the collisions that matter
here: a version that already exists as a git tag, duplicates another milestone
directory, sits at or below an already-released tag, or isn't valid semver.

On any collision, **stop and ask the user**. Present the mismatch in one line
and offer the ways out (recommendation first): renumber the planned directory
(`git mv` to the next free version), close it via `/telos-milestone-done` if
that version actually shipped, or fix tags/directories manually and rerun.
Never resolve a version conflict silently — a wrong baseline poisons every
version derived after it.

## Plan format (`plan.md`)

One combined plan per milestone — never per-task copies. Whether written at
creation (`/telos-milestone-create`) or merged into (`/telos-milestone-update`), the
plan follows these rules:

- **Merged from the task plans**: the milestone plan is assembled from the
  tasks' `## Implementation plan` steps, not invented afresh — but it is free
  to **reorder and interleave** them. Task-by-task order is not a goal:
  optimize the implementation so shared foundations (types, storage, helpers)
  from any task land early and every later step builds on code that already
  exists. Each step keeps the `<TYPE>-slug` handle of the task it serves (a
  merged seam names all of them), so a step's task is always traceable and the
  task is done when all its steps are ticked.
- **Tracks**: tasks that depend on each other form one ordered track —
  shared/foundation pieces first, features on top, so every step builds on
  finished ones. Tasks or groups with no cross-dependencies become separate,
  named **parallel tracks** that different people or teams can work at the
  same time. A step that needs another track's result marks it explicitly
  ("blocked by: Track A step 2") — the only ordering constraints between
  tracks.
- **Checklist**: every step is a `- [ ]` checkbox under its track, ticked in
  place as it finishes — `plan.md` doubles as the progress board the
  next-work rule reads.
- **Small steps**: each step is finishable in one go — one focused change plus
  its tests, never a sweep across the whole codebase. A task too big for one
  step is split into several **substeps in the plan** (all referencing that
  task; the task is complete when all its substeps are ticked). A task that
  turns out to be several deliverables goes back through `/telos-task-create`
  instead.
- **Detailed steps**: each step names the files/modules touched, the check
  that proves it, and which task's acceptance criteria it satisfies — pointing
  at the task's `detail.md`/`design.md` for the full criteria instead of
  duplicating them. *Cheapest proof per step*, *Intent, not transcribed file
  state* and *Repeated edits name a search* from **Task implementation plan**
  apply to merged steps unchanged: per-step checks are narrow, full suites run
  once at the end.
- **Merged seams**: when two tasks touch the same file/seam, that seam is
  planned once, noting every task it serves.
- **Recorded baseline**: the plan opens with the baseline recorded when it was
  written (see below). An apply run compares against it instead of
  rediscovering what was already broken.
- **Principle exceptions**: any standing principle this milestone bends is
  recorded as a row (see below) — never as a remark at a gate that nobody can
  find afterwards.
- **Coverage**: the plan closes with the criterion-to-step map (see below).
  Writing it is what proves the merge lost nothing.

### Recorded baseline (`plan.md`)

Every `plan.md` carries, near the top, the state of the project's checks at
the moment the plan was written — which were run, at which commit, and the
result, with a one-line cause for any that were already failing:

```markdown
## Baseline (commit <sha>, <date>)

`<check A>` ✅ · `<check B>` ✅ · `<check C>` ❌ pre-existing — <one-line cause>.
Not caused by this milestone; a step here is not expected to fix it.
```

The checks are whatever the project's own instructions name — this file never
hardcodes commands. One that is expensive or explicitly local-run-only is
recorded as *not run* rather than guessed at.

This is what makes "is this failure mine?" answerable without an archaeology
run, and it stops a milestone's definition of done from silently demanding an
unrelated repair.

### Coverage (`plan.md`)

Every `plan.md` ends with a table mapping each task's acceptance criteria to
the steps that satisfy them:

```markdown
## Coverage

| Task | Criterion | Steps |
|---|---|---|
| `FEAT-file-storage` | AC1 — file stored and retrieved by id | A1, A2 |
| `FEAT-file-storage` | AC2 — oversize upload rejected with 413 | A3 |
| `FEAT-av-scan` | AC1 — infected upload is refused and logged | A2, B1 |
```

The table is checked **in both directions**, and a gap either way stops the
plan before it is written:

- **Every criterion has at least one step.** A criterion with none is work the
  milestone would discover it never did at `/telos-milestone-done` — after
  implementation, at the close gate, which is the most expensive possible place
  to find it.
- **Every step serves at least one criterion.** A step mapped to nothing is
  either scope nobody asked for, or a criterion missing from a task's
  `detail.md`. Both are decisions for the user, not something to write past.

A gap is reported with its cause and the fix (add the missing step; add the
missing criterion via `/telos-task-update`; drop the unrequested step), never
patched by inventing a criterion to justify a step. Because the merge
interleaves and fuses steps across tasks, this table is also the only place a
task's acceptance criteria stay traceable once its own plan has been broken
apart.

The table is refreshed whenever the plan changes — `/telos-milestone-update`
when tasks are added, `/telos-task-update` when a task's steps are re-merged.

### Principle exceptions (`plan.md`)

A standing principle in `spec/north_star.md` is non-negotiable by definition,
so bending one is a decision — and a decision that exists only as something the
user said "yes" to at a gate is a decision nobody can audit a month later. When
the `/telos-milestone-create` gate surfaces a principle this milestone bends
and the user accepts it, the acceptance is **written into the plan**:

```markdown
## Principle exceptions

| Principle | Bent by | Why accepted | What would undo it |
|---|---|---|---|
| No breaking changes without a major bump | `REF-config-api` | The config seam is internal in practice; no stamped app reads it | Any downstream app reading `config.*` — then this needs a major |
```

- **Only the user creates a row.** The gate names the conflict and proposes;
  the row records what the user decided. A model never files one on its own,
  and never files one for a principle the user was not shown.
- **All four columns or it is not a decision.** "What would undo it" is the
  column that does the work: it names the condition under which the exception
  stops being acceptable, so a later reader can check whether it still holds.
  `telos.sh lint` fails an incomplete row.
- **Apply runs read them.** The two apply commands load this section with the
  plan; a step covered by an exception proceeds without stopping at the
  standing-principle checkpoint, because the decision has already been taken.
  A step bending a principle with **no** row still stops.
- **The close surfaces them.** `/telos-milestone-done` reports every exception
  in the release summary, so a bent principle is visible at the moment the
  version ships rather than buried in an archived plan.
- **An exception that outlives its milestone means the principle is wrong.**
  These are per-milestone records, not a permanent register. If the same
  exception is needed again, that is the signal to amend `spec/north_star.md`
  through `/telos-north-star` — carrying a standing exception forever is how a
  principle quietly stops meaning anything.
