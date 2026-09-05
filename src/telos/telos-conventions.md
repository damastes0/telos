# Telos conventions — core (shared by all `/telos-*` commands)

Where work lives, what it is called, how to find the next piece of it, and the
script that answers those questions without reading the board by hand.
**This file is the authoritative source** for these conventions — fix them
here, don't fork them elsewhere.

The remaining conventions are split by the commands that need them, so no
command loads rules it cannot use. Each convention still has exactly one home:

| File | Covers |
|---|---|
| `telos-conventions.md` (this file) | storage, tooling, naming, next-work rule, filing |
| `telos-conventions-tasks.md` | task files, assumptions, task implementation plans, capability specs |
| `telos-conventions-release.md` | the release plan `/telos-plan` writes and `/telos-milestone-create` consumes |
| `telos-conventions-plan.md` | dependency closure, version sanity, milestone `plan.md` format, baseline, coverage |
| `telos-conventions-apply.md` | review checkpoints, subagent use, verification and pre-existing failures |

## Where things live

| What | Where |
|---|---|
| Direction & definition of done | `spec/north_star.md` |
| What the system does *today* — one file per capability | `spec/capabilities/` |
| Idea backlog — one line per idea, grouped by category | `spec/ideas.md` |
| Open tasks — one directory per task | `spec/tasks/` |
| Proposed release order — the roadmap `/telos-plan` writes | `spec/release-plan.md` |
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

## Tooling (`.claude/telos/telos.sh`)

The mechanical half of these conventions is a script, not something to
re-derive from file reads on every run. **Prefer it over opening directories
by hand** — it answers in one call what otherwise costs a read per task:

| Command | Answers |
|---|---|
| `telos.sh next` | the next-work rule: preempting P1s, then the first unticked step of the lowest-version milestone |
| `telos.sh board` | every open task (priority, title, dependencies) and every planned milestone (task count, steps ticked) — one line each |
| `telos.sh show <task>` | one task's criteria, priority, area, dependencies, supersedes, and step count |
| `telos.sh version` | highest released and planned version, and the next free patch/minor/major |
| `telos.sh lint` | naming, required `detail.md`, handle uniqueness across `spec/`, semver and ordering against `git tag`, required `plan.md` blocks, capability requirement wording and attribution, the supersedes lifecycle from both ends, and complete principle-exception rows |
| `telos.sh lint --strict` | the same, with the wording and hygiene **warnings** promoted to failures — advisory day to day, enforced in CI |
| `telos.sh doctor` | whether the telos install itself is intact: conventions present, script executable, every command's `@`-includes resolving, and any file an older telos left behind |

Read the underlying files when you need the *content* — a task's problem
statement, a plan's step detail, a design's reasoning. Use the script when you
need the *shape* of the board: what exists, what is next, what is inconsistent.
Surveying twenty tasks to find their priorities is the script's job; reading
the one task you are about to implement is not.

It reports; it never edits. A finding is presented to the user with the fix,
per the rules above. If the script isn't installed, fall back to reading the
files and say so.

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

## Filing rules

- New tasks are always filed under `spec/tasks/`; if one belongs in an
  already-planned release, it enters `spec/milestones/<version>/` only via
  `/telos-milestone-update`. The directory stays the single source of truth.
- Open `P1` tasks preempt the milestone; security/data-integrity ranks first
  within a tier.
- Every new task is judged against `spec/north_star.md` before filing — flag
  drift per the guard protocol instead of silently filing off-path work.
