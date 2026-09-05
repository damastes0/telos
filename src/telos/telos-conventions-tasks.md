# Telos conventions — tasks and capabilities

How a task is written down, and how verified work becomes the project's
description of itself. Loaded by the commands that create, update, apply, or
close a task. Read with `telos-conventions.md` (core).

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
