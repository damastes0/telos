---
description: Close a milestone — verify every task in it is truly complete, move spec/milestones/<version>/ wholesale into spec/done/, and hand the user the commit/tag commands to finish the release
argument-hint: <version>
---

Shared conventions (storage, naming, priorities, type prefixes): @.claude/telos-conventions.md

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

### 3. Archive the milestone

Only after verification passes:
`git mv spec/milestones/<version> spec/done/<version>` — the whole directory,
tasks and `plan.md` intact. That move **is** the completion record; no
separate log file is written or created.

→ **Output**: milestone archived

### 4. Update the changelog (if the project keeps one)

Look for a changelog file at the repo root (`CHANGELOG.md`, `CHANGELOG`, or
whatever casing/extension the project already uses — don't create one if
none exists). If found, add an entry for `<version>` summarizing what shipped
— one line per task, drawn from the milestone's `plan.md`/task titles —
following the file's existing format and section conventions. Entries the
apply runs already left under unreleased/next are moved into that section, not
repeated below it. Stage it with the rest of the release commit; never commit
it yourself.

→ **Output**: changelog updated (or skipped — no changelog file in the repo)

### 5. Report — and hand over the finish

Summarize: the version closed, the tasks that shipped, where it now lives, and
what's next on the board (the next planned `spec/milestones/` version, or
`/telos-milestone-create` to define one).

Then make sure the user can **finish the release**: suggest the exact,
ready-to-paste commands the project's tooling requires — determined from the
project itself (its VCS, instructions, release scripts), never assumed. For a
git project that is at least:

```
git add -A spec/
git commit -m "release: close milestone v<version>"
git tag v<version>
```

— add the changelog file to that `git add` if step 4 updated one — plus
whatever else the project's own release process adds (push, publish script).
Executing them is the user's job — suggest, never run.

## Ground rules

- **Verify, then move — never the reverse**: no directory moves on an
  unverified or partially complete milestone.
- **All or nothing**: tasks are never archived individually; the milestone
  directory moves wholesale or not at all.
- **No silent descoping**: dropping an unfinished task out of the milestone is
  an explicit user decision, recorded, never a shortcut to a green close.
- **Reality over checkboxes**: a ticked box without the behavior behind it is
  an incomplete task.
- **Never commit or tag yourself**: move files, then stop — but always hand
  the user the concrete commit/tag commands so the release actually gets
  finished; the user reviews and runs them.
- **Changelog is opt-in, never invented**: update one only if the project
  already has a changelog file; don't create the convention for a project
  that doesn't use it.

$ARGUMENTS
