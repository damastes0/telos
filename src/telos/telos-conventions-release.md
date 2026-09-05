# Telos conventions — the release plan

The roadmap `/telos-plan` writes, `/telos-task-create` keeps current, and
`/telos-milestone-create` consumes one release at a time. Read with
`telos-conventions.md` (core).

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
