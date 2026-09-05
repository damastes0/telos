# Telos for Claude Code

Telos is a lightweight workflow package for introducing structured planning and delivery practices to a repository that is used with Claude Code. It provides a small set of slash-command prompts plus a shared conventions file that help a team define direction, break work into tasks, plan milestones, and verify completion.

## What is included

- Shared conventions, split so no command loads rules it cannot use: [core](src/telos/telos-conventions.md) (storage, tooling, naming, filing — every command), plus [tasks](src/telos/telos-conventions-tasks.md), [release](src/telos/telos-conventions-release.md), [plan](src/telos/telos-conventions-plan.md), and [apply](src/telos/telos-conventions-apply.md). Each convention has exactly one home.
- A script in [src/telos/telos.sh](src/telos/telos.sh) that answers the mechanical questions instead of making the model read the board file by file: `next` (what to work on), `board` (every open task, milestone and capability, one line each), `show <task>`, `version` (next free semver), and `lint` — naming, slug uniqueness, version sanity against git tags, required plan blocks, capability requirement wording and attribution, the supersedes lifecycle checked from both ends, and complete principle-exception rows. `lint --strict` promotes the wording warnings to failures, for CI.
- Slash-command prompt files in [src/commands](src/commands) that can be copied into a repository for use with Claude Code.
- Two optional subagents in [src/agents](src/agents), both pinned to a model cheaper than a typical lead so delegating actually saves something: `telos-fact-checker` (haiku — search, recon, running checks, reporting only) and `telos-fast-worker` (sonnet — mechanical edits where nothing is left to decide). Neither is required; the conventions name roles, not agent names, so an install without them just runs the steps in-line. There is deliberately no reasoning agent — delegating hard thinking to the same model tier costs more than doing it where the context already is.
- A skill in [src/skills/telos/SKILL.md](src/skills/telos/SKILL.md), installed to `.claude/skills/telos/`, which Claude Code discovers on its own — so the workflow is known without telos writing anything into your `CLAUDE.md`.
- A generic workflow that focuses on planning, verification, and delivery rather than any specific framework, language, or product domain.

## How to use this in a new repository

```bash
./setup-telos.sh /path/to/your/repo
```

Then verify the install:

```bash
cd /path/to/your/repo && .claude/telos/telos.sh doctor
```

`doctor` checks that every conventions file is present, that `telos.sh` is executable, that each command's `@`-includes resolve, and that no file from an older telos is still lying around. It exits non-zero if the install is incomplete.

## What telos owns, and what it doesn't

Telos writes only inside `.claude/`:

| Path | Contents |
|---|---|
| `.claude/telos/` | the conventions files and `telos.sh` |
| `.claude/commands/telos-*.md` | the slash commands |
| `.claude/skills/telos/` | the workflow skill Claude Code discovers on its own |
| `.claude/agents/telos-*.md` | the two optional subagent definitions |

**It never writes `CLAUDE.md`, and it defines no project-instruction file of its own.** That file belongs to the project: a workflow package that overwrites it stops the repository from having instructions of its own, and makes telos something you have to adopt wholesale rather than add. How to build, test and lint a given project is read from that project's own `CLAUDE.md`, README or tooling config at the moment it's needed — never assumed, never copied into telos. If a repository has no such file yet, Claude Code's built-in `/init` writes one; telos does not duplicate it.

Installing over an older telos removes the files it used to own — `.claude/rules/project.md`, the old flat `.claude/telos-conventions*.md`, `.claude/telos-lint.sh` — and reports what it cleared. Earlier versions also shipped agents under generic, unprefixed names (`deep-reasoner`, `fast-worker`, `fact-checker`) straight into the project's agent namespace; the installer removes those **only when the file is still the copy telos wrote**, checked by content. A file someone else authored under the same name is theirs, is left alone, and is reported as such. An existing `CLAUDE.md` is likewise never touched, even if a previous version of telos wrote it; if you want the old telos section gone, delete it yourself.

## Command reference

- /telos-north-star: define or review the project direction and finish line. This produces a north-star document that becomes the reference for future work.
- /telos-capabilities: describe what an existing codebase already does — seed spec/capabilities/ with provisional requirements marked unverified, so a project adopting telos late has something for the regression check to compare against. With no arguments, reports how much of the system is described and how much is still seeded.
- /telos-idea: capture a raw idea as one line in spec/ideas.md, grouped by category, to be promoted into a task later.
- /telos-task-create: turn an idea into a scoped task with a priority, acceptance criteria, dependencies, and a step-by-step implementation plan. When a release plan exists the task is placed in it as it is filed — urgent work as its own release ahead of the queue. Answers that aren't load-bearing are recorded as assumptions rather than asked, and the whole task is confirmed at one gate.
- /telos-task-update: revise an existing task — re-evaluate the issue, explore the fix, and rewrite its spec and implementation plan (re-merging its milestone plan when it belongs to one), asking on any unresolved difference.
- /telos-milestone-create: group related tasks into a milestone — with no arguments, the first release in spec/release-plan.md — derive a version, and merge the tasks' implementation plans into one optimized plan (interleaved, foundations first) with a criterion-to-step coverage table proving the merge dropped nothing.
- /telos-milestone-update: add tasks to an existing milestone without changing its version, re-merging the plan around them.
- /telos-plan: triage the open task board and write the proposed release order to spec/release-plan.md — a roadmap, not milestones; /telos-milestone-create assembles it one release at a time.
- /telos-milestone-apply: execute an approved plan step by step (subagents where they help), pausing for review when the diff grows, ticking progress in place and verifying against the project’s tests.
- /telos-milestone-done: verify that a milestone is complete, promote the verified criteria into spec/capabilities/, and archive it.
- /telos-task-apply: implement one task straight from the board without a milestone — the not-preferred ad-hoc / quick-fix path, same implementation rules as /telos-milestone-apply.
- /telos-task-done: verify a single ad-hoc task is complete, promote its verified criteria into spec/capabilities/, and archive it to spec/done/tasks/.


## Recommended usage pattern

A practical way to adopt this package is:

1. Define the north star first.
2. Capture concrete tasks.
3. Order them into releases with /telos-plan, then assemble the first one.
4. Implement the plan and verify it.
5. Close the milestone only after the evidence is present — the close is what writes the verified behavior into `spec/capabilities/`.

That sequence keeps the workflow consistent while leaving the actual implementation details to the repository itself.

## Two records, not one

`spec/tasks/`, `spec/milestones/` and `spec/done/` describe **changes**: what was wrong, what got built, in what order. Replaying all of them is the only way to answer "what does this system do?" — which is why they are not the spec.

`spec/capabilities/` is. One file per capability, one line per requirement, each written only after a `-done` command verified it against the code. New work is checked against it before filing, so a change that would contradict shipped behavior is either declared (`**Supersedes:**`) or caught as a regression. The task board stays the plan; the capability files stay the truth.

A repo adopting telos late starts with that file empty, which makes the regression check useless for a while. `/telos-capabilities` seeds it from the existing codebase — reading tests first, documentation last — and marks every line `— seeded (unverified)`, because nothing in that pass has been verified. A seeded line earns its handle and version the first time a task touches that behavior and a close confirms it; `telos.sh board` and `lint` both report how many are still provisional.
