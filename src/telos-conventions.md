# Telos conventions (shared by all `/telos-*` commands)

Every `/telos-*` command that reads or files work follows these definitions.
**This file is the authoritative source** for the task/milestone conventions —
fix it here, don't fork the convention elsewhere.

## Where things live

| What | Where |
|---|---|
| Direction & definition of done | `spec/north_star.md` |
| What the system does *today* — one file per capability | `spec/capabilities/` |
| Idea backlog — one line per idea, grouped by category | `spec/ideas.md` |
| Open tasks — one directory per task | `spec/tasks/` |
| Proposed release order — the roadmap `/telos-plan` writes | `spec/release-plan.md` |
| Planned releases — one dir per version (its tasks + `plan.md`, which orders the work) | `spec/milestones/<version>/` |
| Completed milestones (archived wholesale by `/telos-milestone-done`) | `spec/done/<version>/` |
| Completed ad-hoc tasks (archived individually by `/telos-task-done`) | `spec/done/tasks/` |

A task assigned to a milestone is never moved to `spec/done/` individually — it
is marked complete in place, and its milestone directory is archived whole once
every task in it is verified done. The **exception** is the ad-hoc path: a task
implemented directly with `/telos-task-apply` (no milestone) is closed on its
own by `/telos-task-done`, which moves its directory to `spec/done/tasks/`.
Milestone-first planning is still the preferred flow; the ad-hoc path is for
small or never-versioned projects and deliberate quick fixes.

## Capability specs (`spec/capabilities/`)

`spec/tasks/` and `spec/done/` record *changes* — what was wrong, what got
built. Neither answers **"what does this system do today?"** without replaying
history. `spec/capabilities/` does: one file per capability, holding the
behavior the project is currently known to have.

It is written **forward, at close time** — `/telos-task-done` and
`/telos-milestone-done` promote each acceptance criterion they just verified
into it. Nothing else writes it: a criterion enters only after it has been
confirmed true in the code, so the file never states an intention.

- **File per capability**: `spec/capabilities/<name>.md`. Names are
  domain-level nouns and reuse the categories already in `spec/ideas.md`
  (`workspaces`, `auth`, `file-storage`) — never a type prefix, priority, or
  version.
- **One line per requirement**, observable and testable, followed by the
  `<TYPE>-<slug>` handle that established it and the version it shipped in
  (`(ad-hoc)` for the `/telos-task-done` path):

  ```markdown
  # Capability: workspaces

  ## Requirements

  - Only the workspace owner can delete a workspace; other members get 403. — `FEAT-workspace-delete` (v0.3.0)
  - Workspace name is validated to 1–100 chars. — `FEAT-workspace-crud` (v0.2.0)
  ```

- **Observable behavior only.** A criterion is promoted when it states
  something a reader could check against the running system. Work that is
  behavior-identical by definition (`REF-`, most `TEST-`/`DOC-`) promotes
  nothing — the close says "no capability change" in one line rather than
  filing "the code is cleaner" as a requirement.
- **The edit is the delta.** There are no separate add/modify/remove files: a
  change that alters existing behavior rewrites that requirement line, one that
  ends a behavior deletes it, and git holds the history. A capability whose
  last requirement is removed has its file deleted.
- **Superseding is declared before it happens.** A task that will contradict an
  existing requirement names it under `**Supersedes:**` in its `detail.md`
  (see task files); the close applies exactly those edits. Behavior is never
  changed by a line quietly going stale.
- **Read before filing.** `/telos-task-create` and `/telos-task-update` check
  proposed work against these files — a change that contradicts a shipped
  requirement without declaring it is a regression, and gets flagged as one.

## Release plan (`spec/release-plan.md`)

The roadmap `/telos-plan` writes: the next releases in shipping order, each
with its tasks. It is a **proposal** — no directory, no version, nothing moved.
A release becomes real when `/telos-milestone-create` assembles it.

```markdown
# Release plan

_Shipping order. Proposal only — a release exists once `/telos-milestone-create` assembles it._

## v0.3.1 — patch — session fix

Rationale: must ship before the feature work; a fix alone, so patch.

- `SEC-session-fixation` — rotate the session id on login

## v0.4.0 — minor — workspace sharing

Rationale: one dependency track — sharing needs the invite seam.

- `FEAT-workspace-invite` — invite a member by email
- `FEAT-workspace-roles` — owner/member roles
```

- **File order is shipping order** — the first heading is the next release.
  Nothing is numbered, so a release jumping the queue renumbers nothing.
- **The bump level is the content; the version is tentative.**
  `/telos-milestone-create` derives the exact version at assembly and says so
  when it differs from the one written here.
- **An entry may target a milestone that already exists** — mark it
  `(existing milestone)`; it is grown with `/telos-milestone-update`, never
  created.
- **Tasks are listed by their `<TYPE>-<slug>` handle** plus a one-line title.
  The task directory stays the source of truth; this file only orders it.
- **New tasks join it at filing time** — `/telos-task-create` places the task
  in the release it fits, or, when it must ship before everything else (P1, or
  security/data-integrity), as a **new release inserted at the top**, ahead of
  every release not yet assembled, at the bump level its own type sets (a fix
  alone → patch).
- **Assembly consumes the entry**: the command that builds it removes that
  release from this file; a file with no releases left is deleted.
- **Unscheduled tasks stay out**: the backlog lives in `spec/tasks/`, not here.

## Next-work rule (milestone-first)

The next thing to work on is the **first unticked, unblocked step in the
`plan.md` of the lowest-version planned milestone** under `spec/milestones/`.
Open `P1` tasks preempt the milestone. If no milestone is planned
(`spec/milestones/` empty or absent), work the task directories purely by
priority (P1 → P2 → P3 — i.e. `ls spec/tasks/` order), security/data-integrity
first within a tier.

## Task naming

Directory name **is** the task line: `P<prio>-<TYPE>-<slug>/`

- **Priority:** `P1` do next / must-fix · `P2` soon · `P3` someday.
  Priority change = `git mv` to the new name.
- **Type prefixes:**

  | Prefix | Meaning |
  |---|---|
  | `SEC-` | security issue |
  | `BUG-` | defect |
  | `PERF-` | performance issue |
  | `DOC-` | documentation |
  | `TEST-` | testing |
  | `REF-` | refactor |
  | `FEAT-` | feature to build |

- **Slug:** short kebab-case; must be unique — grep across all of `spec/`
  (including `done/` and `milestones/`) before using it. The stable handle is
  `<TYPE>-<slug>` (survives priority renames); use it in `plan.md` references,
  commit messages, and cross-references. No ticket numbers.

## Task files

- `detail.md` (**required**) — problem statement: what's wrong or missing, why it
  matters, `**Priority:**`, `**Area:**` (file/line hints), related tasks,
  `**Assumptions:**` (the answers taken without asking — see below) and
  `**Supersedes:**` (capability requirements this task will change or end).
- `design.md` — architecture, the chosen approach, and the task's
  **implementation plan** (see below). Written by `/telos-task-create` for any
  task that needs more than one step; a genuinely single-step task folds its
  one line into `detail.md` instead.

### Recorded assumptions (`detail.md`)

A spec is written from answers, and most answers do not need a round trip. An
open question is **load-bearing** when a wrong answer invalidates the work —
the design, the scope, or the classification would have to be redone. Those are
asked. Everything else is decided with the best available answer and
**recorded** rather than asked:

```markdown
**Assumptions:**
- Uploads are scoped per workspace, not per user — matches every other resource here.
- Existing rows are backfilled lazily on first read; no migration window.
```

Each line is the assumption plus the one-line reason it is the safe default.
The user reads them at the confirmation gate and overturns any of them in one
pass — which is cheaper for them than answering the same questions one at a
time. An assumption that survives to implementation is a decision; it stays in
`detail.md` as the record of why the task is shaped the way it is.

An assumption is **never** the vehicle for a security trade-off, a data
migration, or a scope cut. Those are load-bearing by definition and get asked.

## Task implementation plan (`design.md`)

Every task filed by `/telos-task-create` ends with its implementation plan,
under `## Implementation plan` in `design.md`:

- **Small steps**: one focused change plus its check per step, finishable in
  one sitting. A step nobody could finish in one go is two steps.
- **Ordered**: foundation pieces (types, storage, helpers) before the code
  that uses them, so each step builds on finished ones.
- **Checklist**: `- [ ]` per step, ticked in place as it is implemented.
- **Detailed**: each step names the files/modules it touches, the check that
  proves it (see below), and which acceptance criterion it advances.
- **Cheapest proof per step**: a step names the *narrowest* check that fails if
  the step is wrong — one test, one test file, one linted module. Full suites
  run once at the end of an apply run, not per step. A step whose only named
  check is a whole-suite run is under-specified; the project's own instructions
  say how to run both.
- **Intent, not transcribed file state**: line numbers, column positions, and
  quoted snippets rot between planning and execution. Name the *seam* and how
  to find it (the search that locates it), not what line it currently sits on.
  If a fact matters and one command settles it, name the command instead of
  asserting the answer — a wrong assertion in a plan costs more than a lookup.
- **Repeated edits name a search**: a step applying one edit across N files
  names the search that finds them plus the expected count, never N file:line
  pairs. A different count means the plan is stale — that is a stop, not a
  judgement call.
- A task with one obvious change says so in one line — no manufactured phases.

These steps are the raw material a milestone plan merges (see plan format);
they are rewritten by `/telos-task-update` whenever the design changes.

## Review checkpoints (apply commands)

`/telos-task-apply` and `/telos-milestone-apply` implement step by step and
**stop for review** before continuing whenever the unreviewed pile grows
beyond what a user can read in one sitting. Pause when, since the last review,
any of these is true:

- more than ~5 files touched or ~300 lines changed;
- 3 plan steps ticked — counting steps that carried a **decision**. Mechanical,
  independently checked steps (the same one-line edit repeated across files, a
  documentation sentence) don't count toward this trigger: it exists to cap
  unreviewed judgement, not unreviewed lines;
- a track finished, or the next step rests on a decision the finished steps
  just invalidated;
- the step touched auth, security, data migrations, or deleted anything;
- the step bends a **standing principle** from `spec/north_star.md`. A
  non-negotiable is where drift is least visible and most expensive: the code
  looks reasonable in isolation, and only the principle says otherwise. Name
  the principle and stop, even if nothing else on this list has tripped.

At a checkpoint: report what changed (files, steps ticked), name the next step,
and **wait**. The user continues, or redefines the work with
`/telos-task-update` — which rewrites the task's implementation plan and, when
the task sits in a milestone, that milestone's plan steps in the same pass.
The numbers are a guide: one hairy step is its own checkpoint, and a run of
trivial ticks may pass them when the user has said to keep going.

## Step execution with agents (apply commands)

Steps run in-line by default. Delegate a step to a subagent only when it
genuinely helps:

- independent steps in different tracks/files → one agent each, in parallel;
- a step with large exploration but a small diff (find every call site, then
  change them) → the agent keeps that noise out of the main context;
- a step that wants a specialist lens the available agent types actually offer.

Keep a step in-line when it is small, when it touches files an already-running
agent is editing (two agents in one file is a self-inflicted merge conflict),
or when that step is the one you are about to reconsider. An agent gets the
task's `detail.md`/`design.md` and its step verbatim, and invents no scope —
the plan is still the script. Dependent chains stay in a single agent (or
in-line) so each step sees the previous one's code.

## Verification & pre-existing failures (apply commands)

An apply run verifies against the plan's **recorded baseline**, not against a
blank slate. How to run the project's full checks and its narrow ones comes
from the project's own instructions — never assumed, and never hardcoded here.

- **Iterate narrow, verify once.** Per-step checks are the narrow ones the
  plan names. The project's full checks run once, when the scoped steps are
  done. Running a full suite to prove a one-line step is the default failure
  mode here.
- **Triage before investigating.** On a red check, take these in order and
  stop at the first that answers:
  1. **Recorded baseline** — a check it already records as failing, for the
     cause it records, is reported, not investigated.
  2. **Ownership test** — what does the failure touch, and is that file in
     your diff? A failure whose path does not intersect the diff is not
     yours: report it and move on. This is the whole triage when there is no
     baseline (an ad-hoc task, or a plan written before baselines existed).
  3. Otherwise it is yours — fix it.
- **Archaeology needs a reason.** Reconstructing a baseline (stashing the work
  and re-running a suite) is warranted only when the failing path *does*
  intersect the diff and its cause is still unclear. It is never the first
  move — and a missing baseline is not a reason to reconstruct one, it is a
  reason to report what you found red.
- **Baselines go stale.** The block records a commit and a date. If `HEAD` has
  moved past it, a check that is red now but green in the baseline is reported
  as *red since baseline, cause unknown* — never claimed as pre-existing.
- **Out-of-plan fixes stay out of the plan.** A pre-existing failure that is
  genuinely trivial may be fixed, but it is reported separately from the
  scoped steps, never ticked as one, and never quietly folded into the
  milestone's diff — the user decides whether it is its own task or its own
  commit.
- **A red check stops the run.** No step is ticked and no scope is reported
  done over a red check that triage left as yours.

## Filing rules

- New tasks are always filed under `spec/tasks/`; if one belongs in an
  already-planned release, it enters `spec/milestones/<version>/` only via
  `/telos-milestone-update`. The directory stays the single source of truth.
- Open `P1` tasks preempt the milestone; security/data-integrity ranks first
  within a tier.
- Every new task is judged against `spec/north_star.md` before filing — flag
  drift per the guard protocol instead of silently filing off-path work.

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
call — run `.claude/telos-lint.sh` and read its output** rather than comparing
directory names against `git tag` by eye. It reports the collisions that matter
here: a version that already exists as a git tag, duplicates another milestone
directory, sits at or below an already-released tag, or isn't valid semver.

On any collision, **stop and ask the user**. Present the mismatch in one line
and offer the ways out (recommendation first): renumber the planned directory
(`git mv` to the next free version), close it via `/telos-milestone-done` if
that version actually shipped, or fix tags/directories manually and rerun.
Never resolve a version conflict silently — a wrong baseline poisons every
version derived after it.

## Lint (`.claude/telos-lint.sh`)

The mechanical half of these conventions is checked by a script, not by
re-deriving it every run: task directory naming, required `detail.md`, slug
uniqueness across all of `spec/`, semver and ordering of milestone versions
against `git tag`, and the presence of a `plan.md` with its baseline and
coverage blocks. Run it before trusting the board — `/telos-milestone-create`
and `/telos-milestone-update` run it as part of their version check, and any
command may run it when the board looks inconsistent.

It reports; it never edits. A finding is presented to the user with the fix,
per the rules above.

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
