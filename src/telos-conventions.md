# Telos conventions (shared by all `/telos-*` commands)

Every `/telos-*` command that reads or files work follows these definitions.
**This file is the authoritative source** for the task/milestone conventions —
fix it here, don't fork the convention elsewhere.

## Where things live

| What | Where |
|---|---|
| Direction & definition of done | `spec/north_star.md` |
| Idea backlog — one line per idea, grouped by category | `spec/ideas.md` |
| Open tasks — one directory per task | `spec/tasks/` |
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
  matters, `**Priority:**`, `**Area:**` (file/line hints), related tasks.
- `design.md` — architecture, the chosen approach, and the task's
  **implementation plan** (see below). Written by `/telos-task-create` for any
  task that needs more than one step; a genuinely single-step task folds its
  one line into `detail.md` instead.

## Task implementation plan (`design.md`)

Every task filed by `/telos-task-create` ends with its implementation plan,
under `## Implementation plan` in `design.md`:

- **Small steps**: one focused change plus its tests per step, finishable in
  one sitting. A step nobody could finish in one go is two steps.
- **Ordered**: foundation pieces (types, storage, helpers) before the code
  that uses them, so each step builds on finished ones.
- **Checklist**: `- [ ]` per step, ticked in place as it is implemented.
- **Detailed**: each step names the files/modules it touches, the tests that
  prove it, and which acceptance criterion it advances.
- A task with one obvious change says so in one line — no manufactured phases.

These steps are the raw material a milestone plan merges (see plan format);
they are rewritten by `/telos-task-update` whenever the design changes.

## Review checkpoints (apply commands)

`/telos-task-apply` and `/telos-milestone-apply` implement step by step and
**stop for review** before continuing whenever the unreviewed pile grows
beyond what a user can read in one sitting. Pause when, since the last review,
any of these is true:

- more than ~5 files touched or ~300 lines changed;
- 3 plan steps ticked;
- a track finished, or the next step rests on a decision the finished steps
  just invalidated;
- the step touched auth, security, data migrations, or deleted anything.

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

Milestone versions must agree with reality. If a planned directory under
`spec/milestones/` collides — its version already exists as a git tag,
duplicates another milestone directory, sits at or below an already-released
tag, or isn't valid semver — **stop and ask the user** before proceeding.
Present the mismatch in one line and offer the ways out (recommendation
first): renumber the planned directory (`git mv` to the next free version),
close it via `/telos-milestone-done` if that version actually shipped, or fix
tags/directories manually and rerun. Never resolve a version conflict
silently — a wrong baseline poisons every version derived after it.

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
- **Detailed steps**: each step names the files/modules touched, the tests
  that prove it, and which task's acceptance criteria it satisfies — pointing
  at the task's `detail.md`/`design.md` for the full criteria instead of
  duplicating them.
- **Merged seams**: when two tasks touch the same file/seam, that seam is
  planned once, noting every task it serves.
