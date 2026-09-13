---
description: Close a single ad-hoc task — verify every acceptance criterion is truly met, promote the verified behavior into spec/capabilities/, then move its directory from spec/tasks/ to spec/done/tasks/ and hand the user the commit commands
argument-hint: <task-name>
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — task files, plans & capabilities: @.claude/telos/telos-conventions-tasks.md

# Ad-hoc Task Completion Workflow (`/telos-task-done`)

You close a **single** task that was implemented directly with
`/telos-task-apply` (no milestone). It follows the **same rules as
`/telos-milestone-done`**, applied to one task instead of a whole milestone
directory: verification comes first, and nothing moves until it passes.

Tasks that belong to a milestone are **not** closed here — they are archived
wholesale with their milestone by `/telos-milestone-done`.

Input: `$ARGUMENTS` — the task name (stable `TYPE-slug` handle; priority prefix
optional). **Required** — if empty, list `spec/tasks/` and ask which to close.

## Workflow

### 1. Resolve the task

- The name must match an existing directory under `spec/tasks/` — unknown →
  show what exists and ask.
- Read its `detail.md` (and `design.md` where present).

→ **Output**: task loaded — its acceptance criteria and status

### 2. Verify completeness (the gate — before anything moves)

- **Acceptance criteria**: every criterion in `detail.md`/`design.md` is checked
  **and** demonstrably true in the code — verify the behavior or artifact
  exists, not just the box. One task's criteria rarely justify a subagent, but
  if locating the evidence means sweeping many files, `telos-fact-checker` can
  find and quote it. The verdict stays here either way: a criterion reported
  met **with no quoted evidence is treated as not met**, per *Delegating to
  agents* in the shared conventions.
- **No checks run here**: this command never runs the project's checks. No red
  check that is the task's own is `/telos-task-apply`'s exit condition — it must
  already hold. A check that run reported as pre-existing stays out of this
  verdict; it is not this task's to fix.
- **Status**: the task files reflect what actually shipped (boxes and statuses
  updated in place).

**Any failure stops the close — nothing moves.** Report exactly what's
incomplete, each blocker paired with a way forward (recommendation first):
finish the named work, or — the user's explicit call, never yours — drop the
task (leave it in `spec/tasks/`, or record it in `spec/done/dropped.md` if
abandoned), then rerun. An unticked box that turns out to be done gets ticked,
not worked around.

→ **Output**: verified-complete verdict, or a list of what's missing

### 3. Promote the verified behavior (`spec/capabilities/`)

Step 2 just confirmed each criterion is true in the code. That result is the
only thing in the whole workflow that describes the **system** rather than a
change to it — record it before it is archived away. Per the **capability
specs** rules in the shared conventions:

1. For each verified criterion that states **observable behavior**, add a line
   to `spec/capabilities/<name>.md`, followed by the task's `<TYPE>-<slug>`
   handle and `(ad-hoc)` in place of a version. Create the file (with its
   `# Capability: <name>` heading and `## Requirements` section) if the
   capability is new; pick the name from the existing files or, failing that,
   the categories in `spec/ideas.md`.
2. Apply the task's `**Supersedes:**` lines: a requirement whose behavior this
   task changed is **rewritten**, one whose behavior it ended is **deleted**.
   A capability left with no requirements has its file deleted.
3. A task that is behavior-identical by definition (`REF-`, most
   `TEST-`/`DOC-`) promotes nothing — say "no capability change" in the report
   in one line rather than filing tidier code as a requirement.
4. If a criterion contradicts a requirement the task never declared under
   `**Supersedes:**`, **stop**: that is either an undeclared regression or a
   stale line. Report both readings and let the user choose — never silently
   overwrite behavior another task established.

5. **Verify the promotion landed**: run `.claude/telos/telos.sh lint` — it
   flags a closed task whose superseded requirement still stands unchanged in
   `spec/capabilities/`, which is exactly this step having been skipped.

→ **Output**: `spec/capabilities/` reflects what the system now does

### 4. Archive the task

Only after verification passes and the capability spec is updated:
`git mv spec/tasks/<task-dir> spec/done/tasks/<task-dir>` — create
`spec/done/tasks/` if it doesn't exist yet. That move **is** the completion
record; no separate log file is written.

→ **Output**: task archived under `spec/done/tasks/`

### 5. Update the changelog (if the project keeps one)

Look for a changelog file at the repo root (`CHANGELOG.md`, `CHANGELOG`, or
whatever the project already uses — don't create one). If found, add a
one-line entry for the task under the file's unreleased/next section,
following its existing format. If `/telos-task-apply` already added an entry
for this task, amend that line instead of adding a second one. Stage it with
the rest of the commit; never commit it yourself.

→ **Output**: changelog updated (or skipped — no changelog file in the repo)

### 6. Report — and hand over the finish

Summarize: the task closed, the capability requirements added, rewritten, or
removed (or "no capability change" for behavior-identical work), where it now
lives, and what's next on the board per the next-work rule. Then hand the user the exact, ready-to-paste commands
to finish — determined from the project itself, never assumed. For a git
project that is at least:

```
git add -A spec/
git commit -m "done: <TYPE>-<slug>"
```

— add the changelog file to that `git add` if step 5 updated one. `git add -A
spec/` already covers the capability edits from step 3. Executing them is the
user's job — suggest, never run.

## Ground rules

- **Verify, then move — never the reverse**: no directory move on an unverified
  or partially complete task.
- **Close writes the spec forward**: verified behavior lands in
  `spec/capabilities/` before the task is archived. A close that skips it turns
  the result into changelog nobody can read back.
- **Only verified behavior is promoted**: a criterion enters the capability
  spec because step 2 confirmed it in the code, never because it was planned.
- **Undeclared contradictions stop the close**: overwriting a requirement the
  task never listed under `**Supersedes:**` is the user's call, not yours.
- **Reality over checkboxes**: a ticked box without the behavior behind it is
  an incomplete task.
- **No silent descoping**: dropping an unfinished task is an explicit user
  decision, recorded, never a shortcut to a green close.
- **Milestone tasks are out of scope**: those close only via
  `/telos-milestone-done`, wholesale with their milestone.
- **Never commit yourself**: move files, then stop — but always hand the user
  the concrete commit commands so the work actually gets recorded.
- **Changelog is opt-in, never invented**: update one only if the project
  already has a changelog file. `spec/capabilities/` is not opt-in — it is part
  of closing.

$ARGUMENTS
