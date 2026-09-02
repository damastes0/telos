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
- `design.md` (optional) — architecture, implementation steps, acceptance
  criteria — only when the task earns a real spec.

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
