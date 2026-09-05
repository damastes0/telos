---
description: Implement a planned milestone — pick the milestone (or one task in it), then execute plan.md step by step, ticking steps in place; independent steps run as parallel subagents, and the run pauses for review when the diff grows large
argument-hint: [version] [task-name]
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — milestone plan format: @.claude/telos/telos-conventions-plan.md
Shared conventions — checkpoints & verification: @.claude/telos/telos-conventions-apply.md

# Milestone Implementation Workflow (`/telos-milestone-apply`)

You implement work already planned by `/telos-milestone-create`. The milestone's
`plan.md` is the script: execute its steps, tick the `- [ ]` boxes in place as
each finishes, and leave the directory where it is — closing and archiving is
`/telos-milestone-done`'s job, never yours.

Input: `$ARGUMENTS`

- **No arguments** → the next milestone per the shared next-work rule: the
  lowest-version directory under `spec/milestones/`. `.claude/telos/telos.sh next`
  answers this in one call, including any open P1 that preempts it. None
  planned → say so and point at `/telos-milestone-create`.
- **One argument** (`<version>`) → that milestone. Unknown version → list what
  exists under `spec/milestones/` and ask.
- **Two arguments** (`<version> <task-name>`) → implement just that task
  (stable `TYPE-slug` handle; priority prefix optional) within that milestone.
  Task not in the milestone → show the milestone's tasks and ask.

## Workflow

### 1. Load the milestone

Read `plan.md` — it is the script, and it already contains the merged steps.
Note which are ticked; only unticked, unblocked steps are work. Nothing
unticked left → say the milestone looks complete and suggest
`/telos-milestone-done`.

Then read **only what the scoped steps need**:

- the `detail.md` of each task those steps serve — its acceptance criteria are
  what you tick as they come true;
- a task's `design.md` **only when a step points into it** for a decision the
  plan doesn't carry (an architecture note, a rejected alternative).

Do not pre-read every task's `design.md`. The milestone plan is *defined* as
the merge of those implementation plans, so reading them back is re-reading the
same steps in a worse form — un-interleaved, un-deduplicated, and stale
wherever the merge reordered them. A six-task milestone is seven files this
way, not thirteen.

`.claude/telos/telos.sh board` gives the milestone's task list and step counts in one
call if you only need the shape before choosing scope.

### 2. Choose scope (the gate)

- **Task given** → scope is that task's plan steps, plus any unticked steps it
  is marked "blocked by" — name those prerequisites before starting; if the
  user wants the task without them, stop and explain the block.
- **Whole milestone, one task or a small plan** → confirm the scope in one line
  and proceed.
- **Whole milestone, multiple tasks / large plan** → present the tasks (one
  line each, with track and remaining-step count) and ask which to implement,
  offering **all** as an option. The user's pick is the scope.
- **If the chosen scope spans two or more tracks with no "blocked by" between
  them, offer to run them in parallel** — one `telos-fast-worker` per track,
  joined before the next review checkpoint. Say which tracks and how many steps
  each. This is the parallelism `plan.md` was built for: the tracks are
  independent by construction, so it is safe in a way ad-hoc parallelism is
  not. The user picks; sequential is the default when they don't.

North-star guard applies: if executing the scope would drift off-path, flag it
here per the guard protocol before writing code.

- **Standing principles**: read the non-negotiables in `spec/north_star.md` and
  name any scoped step that bends one, in one line each. They constrain *how*
  the work is done rather than what gets built, so they are invisible from the
  plan alone — a step reads as reasonable while quietly costing a
  non-negotiable. Naming them before the first step is also what makes the
  checkpoint trigger usable mid-run; discovering a principle after the diff
  exists is the expensive order.
  A bend already accepted at the milestone gate appears as a row in the plan's
  `## Principle exceptions` — read that section first: those steps proceed
  without stopping, because the decision has been taken and recorded. A step
  bending a principle with **no** row is undecided, and still stops.

### 3. Implement — step by step

The plan's order is the order. Per step:

1. Say which step (and task handle) is starting.
2. Implement it — in-line, or in a subagent per the **step execution with
   agents** rules in the shared conventions: independent steps in different
   tracks/files run as parallel agents; a step with large exploration and a
   small diff is delegated; small steps, same-file steps, and dependent chains
   stay in-line or in one agent so each step sees the previous one's code.
   A step marked "blocked by" waits for the step it names.
3. Run the narrow check that step names — the full ones run once, at step
   4 — then tick its `- [ ]` box in `plan.md` **in
   place**, and tick the acceptance criteria its task's `detail.md` now
   satisfies. A task is complete when all its steps are ticked — the directory
   never moves.

**Stop for review** per the **review checkpoints** rules in the shared
conventions — roughly every ~5 files / ~300 lines / 3 steps, at a finished
track, or after anything touching auth, security, migrations, or deletions.
Report the files changed and steps ticked, name the next step, and wait. With
parallel agents, the checkpoint is after the batch joins, not mid-flight.

If the review says the work is heading the wrong way, stop and route the fix
through `/telos-task-update` on the task in question: it re-evaluates the
design, rewrites that task's implementation plan, and re-merges the affected
`plan.md` steps (ticked steps stay frozen). Resume from the rewritten plan —
never re-plan here.

### 4. Verify

Run the project's full checks **once**, after the scoped steps are done — the
per-step ones during implementation are the narrow checks the plan names. When
a full run produces a long log, hand it to `telos-fact-checker` — "run this,
report pass/fail per check and quote the failing assertions" — so the triage
below works from a summary instead of the lead carrying the whole log.
Determine how to run both from the project itself (`CLAUDE.md`, README, tooling
config), never assume a command — green is part of done.

Triage a red check per **Verification & pre-existing failures** in the shared
conventions — the plan's recorded baseline first, then the ownership test —
before spending anything on investigation. A `plan.md` with no baseline block
(one written before they existed) falls back to the ownership test alone; say
so in the report.

A failure that is yours: fix and rerun until green — **this command does not
end while a check that is yours is red**. One genuinely outside the scoped
steps is still fixed if trivial, but reported separately from the plan's steps
and never ticked as one; otherwise report it as a blocker rather than expanding
into it. Never tick a step or report the scope done over a red check that
triage left as yours.

### 5. Update the changelog (if the project keeps one)

Look for a changelog file at the repo root (`CHANGELOG.md`, `CHANGELOG`, or
whatever the project already uses — don't create one). If found, add an entry
for what the scoped steps changed — one line per task — under the file's
unreleased/next section, following its existing format and section
conventions. Leave it for the user to commit with the rest of the diff.
`/telos-milestone-done` folds these lines into the `<version>` section at
release rather than writing them again.

→ **Output**: changelog updated (or skipped — no changelog file in the repo)

### 6. Report

Summarize: which steps/tasks were implemented (and by which agent, when
parallel), check results — naming any red one the baseline accounts for, and
any red since the baseline — whether the changelog was updated, what remains
unticked in the milestone, and the next
step — the next unticked plan step, or `/telos-milestone-done` if everything
is ticked. Remind that the user reviews and commits.

## Ground rules

- **The plan is the script**: steps are executed in plan order, one at a time;
  no work outside the scoped steps. A gap goes back through
  `/telos-task-update` (which re-merges the plan) or
  `/telos-milestone-update`, never improvised mid-run.
- **Stop before the user drowns**: review checkpoints are honored — a long run
  of unreviewed change is paused and handed over, not pushed through because
  the plan had more steps.
- **Standing principles are checked at the step, not just at the gate**: any
  scoped step that bends a non-negotiable is named before the first step and
  stops the run at a checkpoint when it is reached.
- **Agents serve the plan**: subagents are used where they help (parallel
  independent steps, noisy exploration) and skipped where they don't; each
  gets its task's spec and its step verbatim and invents no scope.
- **Tick in place**: progress is recorded only as checkboxes in `plan.md` and
  status updates in the task files — never by moving directories.
- **Read the plan, not its sources**: `plan.md` is the merged script; a task's
  `design.md` is opened only when a step points into it. Re-reading every task
  plan duplicates what the merge already did.
- **Iterate narrow, verify once**: per-step checks are the narrow ones the
  plan names; the project's full checks run once, at step 4.
- **The baseline says what is yours**: red checks are triaged against the
  recorded baseline and the ownership test before being investigated —
  pre-existing failures are reported, not adopted, and a trivial fix for one is
  reported apart from the plan's steps, never ticked as one.
- **Checks are part of done**: no step reported finished over a red check that
  is yours, and the command never ends on one — `/telos-milestone-done` trusts
  this and does not rerun them.
- **Changelog is opt-in, never invented**: an entry is added only when the
  project already has a changelog file; the file is never created here.
- **Never commit**: edit files, tick boxes, then stop — the user commits.
- **Never close**: archiving the milestone is `/telos-milestone-done`'s job.

$ARGUMENTS
