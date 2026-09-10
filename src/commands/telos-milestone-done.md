---
description: Close a milestone — verify every task in it is truly complete, promote the verified behavior into spec/capabilities/, move spec/milestones/<version>/ wholesale into spec/done/, and hand the user the commit/tag commands to finish the release
argument-hint: <version>
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — task files, plans & capabilities: @.claude/telos/telos-conventions-tasks.md

# Milestone Completion Workflow (`/telos-milestone-done`)

You close a milestone created by `/telos-milestone-create`. Tasks are **never archived
individually** — the milestone directory moves to `spec/done/<version>/`
wholesale, tasks and `plan.md` included, and only after every task in it is
**verified** complete. Verification comes first; nothing moves until it passes.

Input: `$ARGUMENTS` — the milestone version. **Required** — if empty, list the
directories under `spec/milestones/` and ask which one to close.

## Workflow

### 1. Resolve the milestone

- The version must match an existing `spec/milestones/<version>/` directory —
  unknown version → show what exists and ask.
- Read `plan.md` and every task's `detail.md` (and `design.md` where present).

→ **Output**: milestone loaded — its plan and full task list

### 2. Verify completeness (the gate — before anything moves)

Check every task, and don't trust checkboxes blindly — spot-check them against
reality:

- **Plan**: every step in `plan.md` is ticked/marked done.
- **Acceptance criteria**: every criterion in every task's
  `detail.md`/`design.md` is checked **and** demonstrably true in the code —
  verify the behavior or artifact exists, not just the box.

  This is the heaviest read in telos and it fans out cleanly: the criteria are
  independent of one another, each answer is a lookup, and each result is one
  line. Run **one `telos-fact-checker` per task, in parallel**, each given that
  task's criteria and asked, for every one, to return the code or test that
  proves it — `file:line` or a test name — or `not found`.

  **The agents supply evidence; this command supplies the verdict.** Per
  *Delegating to agents* in the shared conventions, a gate is never delegated:
  read what came back and judge it yourself. A criterion reported met **with no
  quoted evidence is treated as not met** — a cheap model agreeing that
  everything looks fine is exactly how "reality over checkboxes" would quietly
  stop meaning anything. Spot-check anything whose evidence looks thin, and
  anything touching auth, money, or data integrity, by reading it directly.
- **No checks run here**: this command never runs the project's checks. No red
  check the plan's recorded baseline does not already account for is
  `/telos-milestone-apply`'s exit condition — it must already hold before plan
  steps were ticked. A check the baseline records as red does **not** block the
  close; the definition of done excluded it by name. Completeness is judged
  from `plan.md` and the task files.
- **Status**: each task's `detail.md`/`design.md` reflects what actually
  shipped (statuses and boxes updated in place).

**Any failure stops the close — nothing moves, no partial archive.** Report
exactly what's incomplete, per task, each blocker paired with a way forward
(recommendation first): finish the named work (point at the plan step), or —
the user's explicit call, never yours — descope the task by moving it back to
`spec/tasks/` (or recording it in `spec/done/dropped.md` if abandoned), then
rerun the close. An unticked box that turns out to be done gets ticked, not
worked around.

→ **Output**: verified-complete verdict, or a per-task list of what's missing

### 2b. Sweep in completed tasks that were never in the milestone

Look through `spec/tasks/` for tasks whose work is **already shipped** — every
acceptance criterion in `detail.md`/`design.md` demonstrably true in the code —
but which were never assigned to this milestone and never closed via
`/telos-task-done`. Verify each one to the same standard as step 2 (evidence per
criterion, no evidence → not swept). List the candidates and the evidence, then:

- **Do not touch `plan.md`** and **do not run `/telos-milestone-update`** — the
  milestone plan is left exactly as it is.
- `git mv spec/tasks/<task> spec/done/<version>/` — the verified task rides along
  in this release.
- Its verified criteria are promoted in step 3 and it gets a changelog line in
  step 5, exactly like a task that was in the milestone.

A task in `spec/tasks/` that is **not** fully shipped stays put — this sweep only
picks up work that is done in reality.

→ **Output**: list of swept-in tasks (or none), each moved into
`spec/done/<version>/`

### 3. Promote the verified behavior (`spec/capabilities/`)

Step 2 just confirmed every criterion of every task is true in the code. That
result is the only thing in the whole workflow that describes the **system**
rather than a change to it — record it before the milestone is archived away.
Per the **capability specs** rules in the shared conventions, working task by
task in plan order — then any tasks swept in at step 2b, in `ls` order:

1. For each verified criterion that states **observable behavior**, add a line
   to `spec/capabilities/<name>.md`, followed by the task's `<TYPE>-<slug>`
   handle and this milestone's version. Create the file (with its
   `# Capability: <name>` heading and `## Requirements` section) if the
   capability is new; pick the name from the existing files or, failing that,
   the categories in `spec/ideas.md`.
2. Apply each task's `**Supersedes:**` lines: a requirement whose behavior the
   milestone changed is **rewritten**, one whose behavior it ended is
   **deleted**. A capability left with no requirements has its file deleted.
3. Where two tasks in this milestone touch the same requirement, the **last one
   in plan order wins** — the earlier task's line is superseded within the
   milestone, not listed twice.
4. A task that is behavior-identical by definition (`REF-`, most
   `TEST-`/`DOC-`) promotes nothing — say so in one line rather than filing
   tidier code as a requirement.
5. If a criterion contradicts a requirement no task declared under
   `**Supersedes:**`, **stop**: that is either an undeclared regression or a
   stale line. Report both readings and let the user choose — never silently
   overwrite behavior an earlier milestone established.

6. **Verify the promotion landed**: run `.claude/telos/telos.sh lint`. It
   checks the supersedes lifecycle from the archived side — a closed task whose
   superseded requirement is still in `spec/capabilities/` character for
   character means this step was skipped. Fix it here; the check exists so a
   declared supersede cannot be lost between filing and release.

→ **Output**: `spec/capabilities/` reflects what the system does as of
`<version>`

### 4. Archive the milestone

Only after verification passes and the capability spec is updated:
`git mv spec/milestones/<version> spec/done/<version>` — the whole directory,
tasks and `plan.md` intact. That move **is** the completion record; no
separate log file is written or created.

→ **Output**: milestone archived

### 5. Update the changelog (if the project keeps one)

Look for a changelog file at the repo root (`CHANGELOG.md`, `CHANGELOG`, or
whatever casing/extension the project already uses — don't create one if
none exists). If found, add an entry for `<version>` summarizing what shipped
— one line per task, drawn from the milestone's `plan.md`/task titles, plus a
line for each task swept in at step 2b —
following the file's existing format and section conventions. Entries the
apply runs already left under unreleased/next are moved into that section, not
repeated below it. Stage it with the rest of the release commit; never commit
it yourself.

→ **Output**: changelog updated (or skipped — no changelog file in the repo)

### 6. Report — and hand over the finish

Summarize: the version closed, the tasks that shipped, the capability
requirements added, rewritten, or removed (naming any task that made no
capability change), **every `## Principle exceptions` row the plan carries** —
a bent principle should be read at the moment the version ships, not left in an
archived plan, and an exception the project has now needed twice is a sign the
principle wants amending via `/telos-north-star` — where it now lives, and what's next on the board (the next
planned `spec/milestones/` version, or `/telos-milestone-create` to define
one).

Then make sure the user can **finish the release**: suggest the exact,
ready-to-paste commands the project's tooling requires — determined from the
project itself (its VCS, instructions, release scripts), never assumed. For a
git project that is at least:

```
git add -A spec/
git commit -m "release: close milestone v<version>"
git tag v<version>
```

— add the changelog file to that `git add` if step 5 updated one — plus
whatever else the project's own release process adds (push, publish script).
`git add -A spec/` already covers the capability edits from step 3. Executing
them is the user's job — suggest, never run.

## Ground rules

- **Verify, then move — never the reverse**: no directory moves on an
  unverified or partially complete milestone.
- **All or nothing**: tasks are never archived individually; the milestone
  directory moves wholesale or not at all.
- **Close writes the spec forward**: verified behavior lands in
  `spec/capabilities/` before the milestone is archived. A close that skips it
  turns the release into changelog nobody can read back.
- **Only verified behavior is promoted**: a criterion enters the capability
  spec because step 2 confirmed it in the code, never because it was planned.
- **Undeclared contradictions stop the close**: overwriting a requirement no
  task listed under `**Supersedes:**` is the user's call, not yours.
- **No silent descoping**: dropping an unfinished task out of the milestone is
  an explicit user decision, recorded, never a shortcut to a green close.
- **Reality over checkboxes**: a ticked box without the behavior behind it is
  an incomplete task.
- **Verification may be gathered by agents, never decided by them**: a
  criterion is met when this command has seen the evidence, not when a subagent
  said so. No evidence quoted → not met.
- **Never commit or tag yourself**: move files, then stop — but always hand
  the user the concrete commit/tag commands so the release actually gets
  finished; the user reviews and runs them.
- **Completed strays ride the release**: a task in `spec/done/tasks/` that is
  already shipped in reality is swept into `spec/done/<version>/` at close and
  promoted like any other — without editing `plan.md` or running
  `/telos-milestone-update`. Unfinished tasks are never swept.
- **Changelog is opt-in, never invented**: update one only if the project
  already has a changelog file; don't create the convention for a project
  that doesn't use it. `spec/capabilities/` is not opt-in — it is part of
  closing.

$ARGUMENTS
