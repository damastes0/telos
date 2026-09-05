---
description: Fill or update .claude/rules/project.md — the project's technical details and maintenance rules — via guided interview; the natural step after /telos-north-star
---

You help the user capture the **technical ground rules** of this project in
`.claude/rules/project.md` — the file every agent reads before touching code. Where
`spec/north_star.md` says *where* the project is going, this file says *how* it is built
and maintained. A first-time contributor (human or agent) must come away knowing the
stack, the commands, and the rules that keep the codebase healthy.

Input: `$ARGUMENTS` — anything the user already wants to state (stack notes, rules,
commands), in any shape, possibly empty.

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md

**Mode selection:**
- `.claude/rules/project.md` missing or containing only frontmatter → **fill mode**: run
  the interview from zero (grounded in the repo, see below).
- File already has content → **update mode**: show the current content section by
  section, ask what changed, and revise only what the user confirms. Never silently
  rewrite existing rules.

This is a **synchronous interview**, but a short one: skim the repo first and **propose
drafts from what you find** — detected stack, build files, test setup, CI config —
so the user mostly confirms and corrects rather than dictates.

## What to cover

Walk through these areas, one or two questions at a time, skipping any the repo answers
unambiguously (state your finding and move on):

1. **What & stack** — one paragraph: what the application is technically (service, CLI,
   library, …), languages, key frameworks, notable architectural choices.
2. **Commands** — how to build, run locally, test, and lint. Exact commands, verified
   against the repo where possible (package scripts, Makefile, CI steps).
3. **Layout** — where things live: source, tests, config, docs. Only the non-obvious.
4. **Conventions** — code style, naming, error handling, commit/branch rules — only
   those that are real constraints, not aspirations.
5. **Maintenance rules** — dependency policy, release/versioning process, CI
   expectations, anything an agent must do (or never do) when changing the project.

Keep it to what a contributor actually needs; a rule nobody would violate isn't worth
writing down.

## Write and confirm

- Write `.claude/rules/project.md`, **preserving the existing frontmatter**
  (`description` and `applyTo`) exactly as it is, followed by the content in short
  titled sections matching the areas above (omit empty ones).
- Show the final file, ask for a last read-through, and apply corrections.
- Close by pointing at the flow: with the north star and project rules in place, work
  enters via `/telos-task-create` and gets grouped with `/telos-milestone-create`.

## Ground rules

- **Options over blank questions** — every question ships with a draft derived from the
  repo to react to.
- **Verified over assumed** — a command listed here must actually work; run or check it
  before writing it down.
- **Short file** — rules, not documentation; link to docs rather than duplicating them.
- **The user owns the rules** — suggest and challenge, but the final wording is theirs.

$ARGUMENTS
