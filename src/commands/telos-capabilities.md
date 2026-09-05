---
description: Describe what an existing codebase already does — survey it and seed spec/capabilities/ with provisional requirements marked unverified; with no arguments and capabilities already present, report how much of the system is described and how much is still seeded
argument-hint: [area or path to describe]
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — task files, plans & capabilities: @.claude/telos/telos-conventions-tasks.md

# Capability Survey (`/telos-capabilities`)

`spec/capabilities/` is normally written **forward**, one close at a time: a
criterion enters it because `/telos-task-done` or `/telos-milestone-done` just
verified it. That works from the first task onward — and leaves a repo that
adopted telos late with an empty description of itself for a long time. Every
regression check in `/telos-task-create` reads that file, so an empty one means
those checks find nothing to compare against.

This command closes that gap once: it reads the codebase and writes down what
it appears to already do, marked **`— seeded (unverified)`** so the claim is
never confused with a verified one.

Input: `$ARGUMENTS` — an area, path, or capability name to describe. Empty →
see mode selection.

**Mode selection:**
- `spec/capabilities/` missing or empty → **seed mode** (steps 1–5).
- It exists and `$ARGUMENTS` is empty → **status mode** (below): report what is
  described, what is still seeded, and what is not covered at all.
- It exists and `$ARGUMENTS` names an area → **seed mode for that area only**,
  adding to what is there without touching existing lines.

## Status mode

Read-only. Report, in this order:

1. **Coverage** — run `.claude/telos/telos.sh board` and quote the capabilities
   block: each file, its requirement count, and how many are still seeded.
2. **The seeded backlog** — how many requirements are still provisional, and
   which capabilities carry the most. These are the areas where the regression
   check is weakest, because it is comparing against something nobody verified.
3. **Undescribed areas** — parts of the codebase with no capability file at
   all, named in one line each. Judge from the source layout, not from
   guesswork about what "should" exist.
4. **Lint** — run `.claude/telos/telos.sh lint` and report any capability
   finding (unattributed lines, unobservable wording, chore-shaped
   requirements, citations to tasks that no longer exist).
5. **Next step** — the single highest-value area to describe or verify next,
   which is normally whichever one the next planned work touches.

---

## Seed mode

### 1. Choose the scope (small, not everything)

A ten-year-old codebase does not get described in one pass, and pretending
otherwise produces a long file nobody trusts. Propose a **small first scope**
and confirm it:

- the areas the next planned work touches (from `.claude/telos/telos.sh board`
  and any `spec/release-plan.md`) — these are where the regression check pays
  off first;
- then whatever is most security- or data-sensitive, where a silent regression
  costs the most.

Everything else waits for a later run. Say plainly that this is a first pass.

→ **Output**: an agreed, named scope — usually two to four capabilities

### 2. Read the code, ranked by how much the source actually proves

Sources are not equal, and this ranking is the whole method:

1. **Tests** — the best source by a distance. A passing test is an executable
   statement of observable behavior; it is the only thing here that has been
   checked against a running system. Read the assertions, not the test names.
2. **Handlers, routes, schemas, validators, permission checks** — the code that
   decides what is accepted and refused. Status codes, constraints, and
   authorization rules read almost directly as requirements.
3. **Migrations and models** — what the data is allowed to be.
4. **README and docs** — **the weakest source, and the most confident.**
   Documentation describes intent and goes stale silently; a claim found only
   in prose gets checked against code before it is written down, or it is not
   written down.

Never seed a requirement from a source that only *implies* it. If two sources
disagree, that is a finding for the report, not something to average out.

**Fan the reading out.** This is the most read-heavy command in telos, and the
scoped areas are independent — run **one `telos-fact-checker` per capability
area**, in parallel. Give each the ranking above and ask for candidate
behaviors, each with the `file:line` that shows it and which rank of source it
came from. What comes back is raw material, not requirements: per *Delegating
to agents* in the shared conventions, the wording, the decision of what belongs
in the spec at all, and every contradiction are handled here, by you. An agent
never writes a capability file.

→ **Output**: the observed behavior of the scoped areas, with the file that
shows each one

### 3. Write the requirements

Per the **capability specs** rules in the shared conventions:

- One file per capability, `spec/capabilities/<name>.md`, named for a domain
  noun — reuse the categories in `spec/ideas.md` where they fit.
- One line per requirement, **observable and specific**: what a reader could
  check against the running system. `telos.sh lint` rejects the two failure
  modes here, so write to it: no unobservable words (*gracefully*, *properly*,
  *robust*, *as expected*), and no line starting with an imperative verb — a
  requirement says what the system *does*, not what someone should build.
- Every line ends `— seeded (unverified)`. **No exceptions in this command**:
  it has verified nothing. A handle and version are earned at a close, and
  writing one here would be a lie the whole model depends on not telling.
- Prefer fewer, sharper requirements over many vague ones. Twelve lines someone
  can check beats sixty nobody will.
- Where the code contradicts a README claim, or a behavior looks like a bug
  rather than an intention, **do not seed it**: list it in the report as a
  candidate for `/telos-task-create`.

→ **Output**: draft capability files

### 4. Confirm in one pass (the gate)

Show the drafts in full and ask for corrections in a single round: they are
short, and reading them is faster than answering questions about them. Name
explicitly:

- anything seeded from a weak source, and which file backs it;
- anything deliberately left out, and why;
- any contradiction found between code, tests, and docs.

**Nothing is written before this gate passes.** The user strikes, rewords, or
adds; a struck line is simply not seeded.

→ **Output**: confirmed requirements

### 5. Write and report

1. Write the files. Run `.claude/telos/telos.sh lint` and fix anything it
   flags — the wording checks apply to seeded lines exactly as they do to
   verified ones.
2. Report: the capabilities written, the requirement count per file, the areas
   left undescribed, the contradictions found, and any candidate tasks worth
   filing.
3. Say what changes now: `/telos-task-create` will check new work against these
   files, so the regression check starts working immediately — against
   provisional statements, which is better than against nothing and worse than
   against verified ones.
4. Point at how seeded lines get upgraded: the first task that touches one of
   these behaviors names it under `**Supersedes:**` if it changes it, and the
   close replaces the seeded line with a real handle and version.

→ **Output**: `spec/capabilities/` seeded, with its provisional status visible

## Ground rules

- **Seeded is never verified**: every line this command writes says so. The
  distinction is the only thing keeping the capability spec honest, and this is
  the one command that could quietly break it.
- **Tests over prose**: a requirement is seeded from the strongest source that
  shows it, and documentation is the weakest. A claim found only in a README is
  checked against code or dropped.
- **Small first pass**: scope is a handful of capabilities, chosen for where
  the next work and the biggest risks are — never "describe the whole system".
- **Observable or nothing**: the lint's wording rules apply here in full; a
  requirement nobody could check is worse than a missing one, because it looks
  like coverage.
- **Bugs are not behavior**: something that looks wrong is reported as a
  candidate task, not written down as a requirement the project must keep.
- **One gate**: drafts are confirmed in a single pass, not line by line.
- **Never commit**: write the files, then stop — the user reviews and commits.

$ARGUMENTS
