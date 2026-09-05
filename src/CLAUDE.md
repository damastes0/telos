# Spec-driven development (telos)
This project uses the telos workflow for task organization — work is defined as specs before it's coded. Everything lives under `spec/`:

- `spec/north_star.md` — the project's goal; check progress or redefine with /telos-north-star
- `spec/capabilities/` — what the system **does today**, one file per capability. Written forward by /telos-task-done and /telos-milestone-done from criteria they verified; read before filing new work so a change can't silently regress shipped behavior. This is the spec; `spec/done/` is the history
- `spec/ideas.md` — condensed idea backlog grouped by category, captured with /telos-idea; an idea becomes a task via /telos-task-create and gets its task handle appended
- `spec/tasks/` — open tasks, each defined via /telos-task-create (guided interview)
- `spec/release-plan.md` — proposed release order written by /telos-plan; a new task joins it as it is filed, and /telos-milestone-create with no arguments assembles its first release
- `spec/milestones/<version>/` — tasks assembled into a versioned milestone with a combined plan.md, via /telos-milestone-create (which takes the first release of `spec/release-plan.md` when called with no arguments)
- `spec/done/` — closed milestones (`<version>/`) and closed ad-hoc tasks (`tasks/`), moved there by /telos-milestone-done and /telos-task-done

Flow: define tasks (/telos-task-create) → order them into releases (/telos-plan, writing `spec/release-plan.md`) → assemble the first one (/telos-milestone-create, no arguments) → implement it (/telos-milestone-apply, ticking plan.md steps) → close and release (/telos-milestone-done, which promotes verified criteria into `spec/capabilities/`). New work should enter through a task spec, not ad-hoc coding.

`.claude/telos/telos.sh` answers the mechanical questions about the board in one call each, instead of a read per task — prefer it over opening directories by hand:
`next` (what to work on), `board` (every open task and planned milestone, one line each), `show <task>` (criteria, deps, step count), `version` (next free semver), `lint` (naming, slug uniqueness, version sanity against git tags, required plan blocks). Read the files themselves when you need content — a problem statement, a plan step's detail — not when you need the shape of the board.

Ad-hoc path (not preferred, for small or never-versioned projects and quick fixes): implement one task straight from `spec/tasks/` with /telos-milestone-apply's rules via /telos-task-apply, then close it on its own with /telos-task-done (moves it to `spec/done/tasks/`).

Project-specific instructions live in `.claude/rules/project.md` — technical details and rules for project maintenance (stack, commands, conventions). Fill or update it with /telos-project-rules.

# Orchestration workflow
The agent currently implementing the task is the lead agent for that task. It stays responsible for the scope, the plan, and the final result. Delegate by role rather than by model tier:

- **Lead agent**: owns the task, makes the call, and reports back
- **Reasoning / design** → deep-reasoner
- **Grunt work / edits / tests / formatting** → fast-worker
- **Fact gathering / verification** → fact-checker

Maintain lead agent ownership throughout the task. Avoid secondary orchestrators like Fable. Delegate only to sub-agents with models cheaper than or equal to the lead agent (e.g., Opus lead → Sonnet or Haiku).

- **Thinking hard** → deep-reasoner (Opus)
- **Typing fast** → fast-worker (Sonnet)
- **Finding facts** → fact-checker (Haiku)

## deep-reasoner (Opus)
Use for phases where being wrong is expensive:
- Architecture and design decisions, trade-off analysis
- Debugging complex or subtle issues
- Algorithm design
- Reviewing a plan before committing to it

For high-stakes decisions, run it twice with slightly different framings and synthesize the best of both. Give it the full problem context; expect back a concise, actionable conclusion — the recommendation first, then reasons and risks.

## fast-worker (Sonnet)
Use for well-defined, mechanical execution:
- Boilerplate, scaffolding, repetitive edits
- Writing tests for existing behavior
- Formatting, renames, simple refactors
- Applying a change that deep-reasoner (or you) already designed

Give it precise instructions — it executes exactly what's asked, no scope creep. It verifies its own work cheaply and reports back briefly. Don't send it open-ended design questions.

## fact-checker (Haiku, read-only)
Use for anything where the *finding* matters more than the *thinking*:
- Recon: "find every caller of X", "which files handle Y", "does a helper for Z already exist"
- Summarization: boil long logs, diffs, or test output down to the lines that matter
- Verification: run tests/builds and report pass/fail

It cannot edit files (tools: Read, Grep, Glob, Bash). Don't send it judgment calls, subtle debugging, or code writing — that's fast-worker's floor. Prefer fact-checker over doing your own multi-file grepping: it keeps your context lean at minimal cost.