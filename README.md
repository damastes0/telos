# Telos for Claude Code

Telos is a lightweight workflow package for introducing structured planning and delivery practices to a repository that is used with Claude Code. It provides a small set of slash-command prompts plus a shared conventions file that help a team define direction, break work into tasks, plan milestones, and verify completion.

## What is included

- A shared conventions file in [src/telos-conventions.md](src/telos-conventions.md) defining the task and milestone structure.
- Slash-command prompt files in [src/commands](src/commands) that can be copied into a repository for use with Claude Code.
- Agent definition files in [src/agents](src/agents) that can be installed as Claude Code subagents.
- Project instructions in [src/CLAUDE.md](src/CLAUDE.md) that describe the workflow and agent-routing guidance for a repository.
- A generic workflow that focuses on planning, verification, and delivery rather than any specific framework, language, or product domain.

## How to use this in a new repository

1. Copy the shared conventions, command prompts, agent definitions, and project instructions into the target repository:

```bash
mkdir -p .claude/commands .claude/agents
cp src/telos-conventions.md .claude/telos-conventions.md
cp src/commands/*.md .claude/commands/
cp src/agents/*.md .claude/agents/
cp src/CLAUDE.md CLAUDE.md
```

2. Review the copied [src/CLAUDE.md](src/CLAUDE.md) file and adapt it to your repository’s workflow, test commands, coding conventions, or guardrails.

3. Keep the slash-command prompts generic and use the repository-specific files for implementation details.

## Command reference

- /telos-north-star: define or review the project direction and finish line. This produces a north-star document that becomes the reference for future work.
- /telos-idea: capture a raw idea as one line in spec/ideas.md, grouped by category, to be promoted into a task later.
- /telos-task-create: turn an idea into a scoped task with a priority, acceptance criteria, dependencies, and a step-by-step implementation plan.
- /telos-task-update: revise an existing task — re-evaluate the issue, explore the fix, and rewrite its spec and implementation plan (re-merging its milestone plan when it belongs to one), asking on any unresolved difference.
- /telos-milestone-create: group related tasks into a milestone, derive a version, and merge the tasks' implementation plans into one optimized plan (interleaved, foundations first).
- /telos-milestone-update: add tasks to an existing milestone without changing its version, re-merging the plan around them.
- /telos-plan: review the open task board and propose a roadmap across milestones.
- /telos-milestone-apply: execute an approved plan step by step (subagents where they help), pausing for review when the diff grows, ticking progress in place and verifying against the project’s tests.
- /telos-milestone-done: verify that a milestone is complete and archive it.
- /telos-task-apply: implement one task straight from the board without a milestone — the not-preferred ad-hoc / quick-fix path, same implementation rules as /telos-milestone-apply.
- /telos-task-done: verify a single ad-hoc task is complete and archive it to spec/done/tasks/.


## Recommended usage pattern

A practical way to adopt this package is:

1. Define the north star first.
2. Capture concrete tasks.
3. Group tasks into milestones.
4. Implement the plan and verify it.
5. Close the milestone only after the evidence is present.

That sequence keeps the workflow consistent while leaving the actual implementation details to the repository itself.
