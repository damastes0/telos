---
name: telos
description: This repository organizes work with telos — spec-driven development where work is defined as a task spec before it is coded, under spec/. Use when asked what to work on next, when a new feature/bug/refactor/idea comes up that should be captured rather than immediately coded, when grouping work into a release or milestone, when implementing or closing planned work, or when asked what the system currently does. Triggers on: task, spec, backlog, idea, roadmap, milestone, release, north star, capabilities, "what's next", "add a task", "plan the work".
---

# Telos — spec-driven development

Work is defined as a spec before it is coded. Everything lives under `spec/`.

## Where things live

| Path | What it is |
|---|---|
| `spec/north_star.md` | the project's goal and finish line — `/telos-north-star` |
| `spec/capabilities/` | **what the system does today**, one file per capability |
| `spec/ideas.md` | one-line idea backlog, grouped by category — `/telos-idea` |
| `spec/tasks/` | open tasks, one directory each — `/telos-task-create` |
| `spec/release-plan.md` | proposed release order — `/telos-plan` |
| `spec/milestones/<version>/` | tasks assembled into a version, with a merged `plan.md` |
| `spec/done/` | closed milestones (`<version>/`) and closed ad-hoc tasks (`tasks/`) |

`spec/capabilities/` is the spec; `spec/done/` is the history. Capability files
are written **forward** by the two `-done` commands from criteria they just
verified, and are read before filing new work so a change cannot silently
regress shipped behavior. A codebase that predates telos seeds them once with
`/telos-capabilities` — those lines are marked `seeded (unverified)` until a
close confirms them.

## The flow

`/telos-task-create` (define) → `/telos-plan` (order into releases) →
`/telos-milestone-create` (assemble the first one) → `/telos-milestone-apply`
(implement, ticking `plan.md`) → `/telos-milestone-done` (close and release).

New work enters through a task spec, not ad-hoc coding. When someone describes
work that isn't captured yet, offer `/telos-idea` for a passing thought or
`/telos-task-create` for something real — don't just start editing.

**Ad-hoc path** (not preferred — small or never-versioned projects, and
deliberate quick fixes): implement one task straight from `spec/tasks/` with
`/telos-task-apply`, then close it with `/telos-task-done`.

## Ask the script, don't read the board

`.claude/telos/telos.sh` answers the mechanical questions in one call each,
instead of a file read per task:

| Call | Answers |
|---|---|
| `telos.sh next` | what to work on now |
| `telos.sh board` | every open task, planned milestone and capability, one line each |
| `telos.sh show <task>` | one task's criteria, dependencies, step count |
| `telos.sh version` | next free semver |
| `telos.sh lint` | everything mechanical the conventions require (`--strict` for CI) |
| `telos.sh doctor` | whether the telos install itself is intact |

Read the files themselves when you need **content** — a problem statement, a
plan step's detail. Use the script when you need the **shape** of the board.

## Delegating

The agent implementing a task stays its lead and owns the result. Delegate by
role, and **never to a model more expensive than the lead** — a same-tier
delegation buys a fresh context window and nothing else, and an upgrade spends
money nobody asked for.

Telos ships two agents, both pinned to a cheaper model than a typical lead:

- **search, recon, summarizing logs or test output** → `telos-fact-checker`
  (haiku, reports only). Prefer it over doing multi-file greps yourself; it
  keeps the lead's context lean at minimal cost.
- **mechanical edits where nothing is left to decide** → `telos-fast-worker`
  (sonnet).

For reasoning, architecture and hard debugging, use Claude Code's built-in
`Plan` agent or think it through in-line — there is no telos agent for it,
because delegating hard thinking to the same model tier costs more than doing
it where the context already is.

Each agent's definition in `.claude/agents/` carries the detail. Neither is
required: the conventions name roles, not agent names, so an install without
them simply runs the steps in-line.

## What telos does not own

Telos never writes `CLAUDE.md` and defines no project-instruction file of its
own. How to build, test, and lint **this** project comes from the project's own
instructions — its `CLAUDE.md`, README, or tooling config — and is read there,
never assumed and never duplicated into telos. If those instructions don't
exist yet, Claude Code's own `/init` writes them.
