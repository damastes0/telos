# Telos for Claude Code

Telos is a lightweight workflow package for introducing structured planning and delivery practices to a repository that is used with Claude Code. It provides a small set of slash-command prompts plus a shared conventions file that help a team define direction, break work into tasks, plan milestones, and verify completion.

## What is included

- Shared conventions, split so no command loads rules it cannot use: [core](src/telos/telos-conventions.md) (storage, tooling, naming, filing — every command), plus [tasks](src/telos/telos-conventions-tasks.md), [release](src/telos/telos-conventions-release.md), [plan](src/telos/telos-conventions-plan.md), and [apply](src/telos/telos-conventions-apply.md). Each convention has exactly one home.
- A script in [src/telos/telos.sh](src/telos/telos.sh) that answers the mechanical questions instead of making the model read the board file by file: `next` (what to work on), `board` (every open task and milestone, one line each), `show <task>`, `version` (next free semver), and `lint` (naming, slug uniqueness, version sanity against git tags, required plan blocks).
- Slash-command prompt files in [src/commands](src/commands) that can be copied into a repository for use with Claude Code.
- Agent definition files in [src/agents](src/agents) that can be installed as Claude Code subagents.
- Project instructions in [src/CLAUDE.md](src/CLAUDE.md) that describe the workflow and agent-routing guidance for a repository.
- A generic workflow that focuses on planning, verification, and delivery rather than any specific framework, language, or product domain.

## How to use this in a new repository

1. Copy the shared conventions, command prompts, agent definitions, and project instructions into the target repository:

```bash
mkdir -p .claude/commands .claude/agents .claude/telos
cp src/telos/telos-conventions*.md .claude/telos/
cp src/telos/telos.sh .claude/telos/telos.sh && chmod +x .claude/telos/telos.sh
cp src/commands/*.md .claude/commands/
cp src/agents/*.md .claude/agents/
cp src/CLAUDE.md CLAUDE.md
```

2. Review the copied [src/CLAUDE.md](src/CLAUDE.md) file and adapt it to your repository’s workflow, test commands, coding conventions, or guardrails.

3. Keep the slash-command prompts generic and use the repository-specific files for implementation details.

## Command reference

- /telos-north-star: define or review the project direction and finish line. This produces a north-star document that becomes the reference for future work.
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
