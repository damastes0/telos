---
description: Implement one task directly from spec/tasks/ without assigning it to a milestone — the ad-hoc / quick-fix path; execute its implementation plan step by step (subagents where they help), pausing for review when the diff grows, tick criteria in place, verify against the project's checks
argument-hint: [task-name]
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — task files, plans & capabilities: @.claude/telos/telos-conventions-tasks.md
Shared conventions — checkpoints & verification: @.claude/telos/telos-conventions-apply.md

# Ad-hoc Task Implementation Workflow (`/telos-task-apply`)

You implement a **single** task straight from `spec/tasks/`, without a milestone
or a combined `plan.md`. This is the **not-preferred** path — proper planning
(`/telos-task-create` → `/telos-milestone-create` → `/telos-milestone-apply`)
is still the default. Use this only for:

- small projects with an ad-hoc task board,
- applications that will never be versioned or need no milestone planning,
- a genuine quick fix the user has decided not to route through a milestone.

The implementation itself follows the **same rules as an individual task in
`/telos-milestone-apply`** — the only difference is where the work comes from
(one task directory, not a milestone plan) and that closing is
`/telos-task-done`'s job.

Input: `$ARGUMENTS`

- **No arguments** → the next open task by the shared next-work rule (priority
  order in `spec/tasks/`, security/data-integrity first within a tier);
  `.claude/telos/telos.sh next` answers it in one call. If any
  milestone is planned under `spec/milestones/`, say so and point at
  `/telos-milestone-apply` / `/telos-plan` — milestone-first is preferred —
  before proceeding on the user's confirmation.
- **One argument** (`<task-name>`) → that task (stable `TYPE-slug` handle;
  priority prefix optional). Unknown → list `spec/tasks/` and ask.

## Workflow

### 1. Load the task

Read the task's `detail.md` (and `design.md` where present). The work is the
`## Implementation plan` steps in `design.md`, or — for a single-step task with
no `design.md` — the minimal change its `detail.md` describes. Note which steps
are already ticked; only unticked ones are work. The acceptance criteria are the
definition of done.

A task filed before plans existed (or one whose plan no longer matches the
code) has no script: propose a step split here, get it confirmed, and write it
into `design.md` before implementing — don't improvise step by step.

### 2. Choose scope (the gate)

- Confirm the scope in one line: the task's steps / acceptance criteria.
- **Dependencies**: if `**Dependencies / related:**` names open tasks this one
  *requires*, name those prerequisites and stop — this ad-hoc path implements
  one task, not a chain. If the user wants them too, that's several
  `/telos-task-apply` runs in order, or a milestone.
- North-star guard applies: if implementing the scope would drift off-path,
  flag it here per the guard protocol before writing code.
- **Standing principles**: read the non-negotiables in `spec/north_star.md` and
  name any scoped step that bends one, in one line each. They constrain *how*
  the work is done rather than what gets built, so they are invisible from the
  plan alone — a step reads as reasonable while quietly costing a
  non-negotiable. Naming them before the first step is also what makes the
  checkpoint trigger usable mid-run; discovering a principle after the diff
  exists is the expensive order.
  The ad-hoc path has no milestone plan and so no `## Principle exceptions`
  section to consult: every bend here is undecided by definition, and stops
  for the user.

### 3. Implement — step by step

Work the plan **one step at a time, in order**. Per step:

1. Say which step is starting (one line).
2. Implement it — in-line, or in a subagent per the **step execution with
   agents** rules in the shared conventions (independent steps in parallel, a
   large-exploration/small-diff step delegated; small or same-file steps stay
   in-line, dependent chains stay in one agent).
3. Run the narrow check that step names — the full ones run once, at step
   4 — and tick its `- [ ]` box in `design.md`
   **in place**. Tick acceptance criteria in `detail.md` as they become true —
   never by moving the directory.

**Stop for review** per the **review checkpoints** rules in the shared
conventions — roughly every ~5 files / ~300 lines / 3 steps, at a finished
track, or after anything touching auth, security, migrations, or deletions.
At a checkpoint report the files changed and steps ticked, name the next step,
and wait for the user.

If the review says the work is going the wrong way, the fix is
`/telos-task-update` — it re-evaluates the design and rewrites this task's
implementation plan (and its milestone plan step, if the task lives in a
milestone). Resume from the rewritten plan afterwards; don't patch the plan
here. A gap in the task's definition likewise goes back through
`/telos-task-update` (or `/telos-task-create` for a genuinely new concern),
not improvised.

### 4. Verify

Run the project's full checks **once**, after the scoped steps are done — the
per-step ones during implementation are the narrow checks the task's plan
names. When a full run produces a long log, hand it to `telos-fact-checker` —
"run this, report pass/fail per check and quote the failing assertions" — so
triage works from a summary rather than the lead carrying the whole log. Determine how to run both from the project itself (`CLAUDE.md`, README,
tooling config), never assume a command.

An ad-hoc task has no milestone `plan.md`, so it has no recorded baseline and
the **ownership test** is the whole triage, per **Verification & pre-existing
failures** in the shared conventions: what does the failure touch, and is that
file in your diff? A failure whose path does not intersect the diff is not
yours — report it rather than investigating it, and don't stash-and-rerun to
reconstruct the baseline the task never had. Note in the report which checks
you found already red, so the next run does not rediscover them.

A failure that is yours: fix and rerun until green — **this command does not
end while a check that is yours is red**. One genuinely outside the task's
scope is still fixed if trivial, but reported separately and never ticked as a
step; otherwise report it as a blocker rather than expanding into it.

### 5. Update the changelog (if the project keeps one)

Look for a changelog file at the repo root (`CHANGELOG.md`, `CHANGELOG`, or
whatever the project already uses — don't create one). If found, add a
one-line entry for the change under the file's unreleased/next section,
following its existing format. Leave it for the user to commit with the rest
of the diff. This is the same entry `/telos-task-done` would write, so that
command amends it rather than adding a second one.

→ **Output**: changelog updated (or skipped — no changelog file in the repo)

### 6. Report

Summarize: which steps were ticked (and by which agent, when delegated), check
results — naming any found red that the ownership test put outside this task —
whether the changelog was updated, any acceptance criteria still unmet, and the
next step — `/telos-task-done <task-name>` once every criterion
is met and demonstrably true. Remind that the user reviews and commits.

## Ground rules

- **The plan is the script**: the task's `## Implementation plan` is executed
  step by step, in order; no work outside it. A gap goes back through
  `/telos-task-update` (or `/telos-task-create` for a new concern), never
  improvised mid-run.
- **Stop before the user drowns**: review checkpoints are honored — a long run
  of unreviewed change is paused and handed to the user, not pushed through
  because the plan had more steps.
- **Standing principles are checked at the step, not just at filing**: any
  scoped step that bends a non-negotiable is named before the first step and
  stops the run at a checkpoint when it is reached.
- **Agents serve the plan**: a subagent is used when it helps (parallel
  independent steps, noisy exploration) and skipped when it doesn't; it gets
  the task spec and its step verbatim and invents no scope.
- **Tick in place**: progress is recorded only as checkboxes and status updates
  in the task files — never by moving the directory.
- **Iterate narrow, verify once**: per-step checks are the narrow ones the
  plan names; the project's full checks run once, at step 4.
- **The ownership test says what is yours**: a red check whose failing path
  does not intersect the diff is pre-existing — reported, not adopted, and a
  trivial fix for one is reported apart from the task's steps, never ticked as
  one.
- **Checks are part of done**: nothing reported finished over a red check that
  is yours, and the command never ends on one — `/telos-task-done` trusts this
  and does not rerun them.
- **Changelog is opt-in, never invented**: an entry is added only when the
  project already has a changelog file; the file is never created here.
- **Never commit**: edit files, tick boxes, then stop — the user commits.
- **Never close**: archiving the task to `spec/done/tasks/` is
  `/telos-task-done`'s job.
- **Prefer planning**: this path is the exception; when in doubt, route the
  work through a milestone instead.

$ARGUMENTS
