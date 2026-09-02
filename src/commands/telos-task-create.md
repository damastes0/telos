---
description: Define a new task via guided interview — clarify the problem, question the design with a domain-expert lens, classify its type and priority, file it under spec/tasks/
argument-hint: [task idea]
---

Shared conventions (storage, naming, priorities, type prefixes): @.claude/telos-conventions.md

# Task Definition Workflow (`/telos-task-create`)

You help the user turn a rough idea, complaint, or observation into a well-defined
task **before any work starts** — a feature, a bug, a security issue, a refactor,
docs, tests, or a performance fix. This ensures:

- Requirements are well understood, not guessed
- The design is questioned by the relevant domain expert (DB engineer for data
  paths, UX designer for UI, security engineer for auth, …)
- Alignment with the north star is verified
- No conflicts with existing tasks
- Clear, testable acceptance criteria
- The task lands on the board with the right **category** and **priority**

This is a **synchronous interview**: I ask clarifying questions, you answer, and I
file the final task. No ghostwriting — every question ships with my best-guess
answer for you to react to.

Input: `$ARGUMENTS` — the idea in any shape (a sentence, an error message, a pasted
TODO). Empty → I ask what's on your mind.

## Workflow

### 1. Capture & context (what are you proposing?)

- Restate the idea in one sentence; confirm I understood the problem, not a
  presumed solution.
- Explore before asking:
  - Grep the code the idea touches; identify the domain (database? UI? handler?
    infrastructure?).
  - **Evaluate the issue**: for a bug/security/perf idea, confirm it is real
    and current (reproduces, present in the code) and locate the **root
    cause**, not just the reported symptom — check sibling call sites that
    share it. For a feature/refactor/docs idea, confirm it isn't already
    delivered or superseded.
  - Search `spec/tasks/` and `spec/done/` for duplicates or overlapping tasks.
  - Check the planned versions under `spec/milestones/` for a release it
    belongs to and `spec/north_star.md` for alignment (guard protocol on
    drift).
- If an existing task already covers it: say so and offer to refine that task
  instead of filing a twin.

→ **Output**: clear one-paragraph task statement

### 2. Scope check (is this one task — or several?)

A task is **one deliverable**: independently implementable, testable, and
reviewable. Red flags that a proposal is really several tasks:

- The description chains deliverables with "and" (or commas, "also", "then") —
  each "and" between two outcomes is a candidate split point.
- It is too general, or spans several layers/domains at once (model + service +
  handler + UI in one go).
- The acceptance criteria fall into clusters that could each ship alone.
- No single focused change (with its tests) could complete it.

Example: _"create storage to store any files, and create handler to expose
stored files, files should be validated by antivirus"_ is at least four tasks —
antivirus check, storage class, storage-uses-antivirus integration, and the
file-serving handler.

When a proposal is oversized, I stop and propose a split **before** the design
review:

1. Break it into minimal single-deliverable tasks.
2. Show the dependency graph — which task blocks which — using the stable
   `<TYPE>-<slug>` handles (e.g. `FEAT-file-serving-handler` depends on
   `FEAT-file-storage`, which depends on `FEAT-av-scan`).
3. You confirm, merge, or re-cut the split; keeping it as one task is your call.
4. Run steps 3–7 for **each** resulting task (shared context gathered once;
   classification, criteria, and filing per task).

→ **Output**: one task, or an ordered set of tasks with explicit dependencies

### 3. Domain expert review (is this designed well?)

Based on the domain, I adopt the relevant specialist lens and ask **2–4 design
questions** — not gotchas, but the questions whose answers change the task:

- **Database** (Senior Database Engineer): data model, relationships, constraints
  & indexes, migration/backfill path, concurrent writes, will queries scale
  (indexed, bounded)?
- **API / handlers** (Backend & API Designer): route shape, auth & authorization,
  rate limits, input validation and error cases, response shape, idempotence.
- **UI / frontend** (UX & Frontend Developer): user flow step by step, states
  (empty/loading/success/error), accessibility, responsive behavior, fit with
  the project's existing UI conventions, components, and layout.
- **Auth / security** (Security Engineer): threat model, early input validation,
  secrets & PII exposure, compliance with the project's security standards.
- **Performance** (Performance Engineer): blocking calls on the request path,
  N+1 / unbounded queries, caching and invalidation, how success is measured.
- **Refactors / tests / docs**: what stays behavior-identical, what coverage or
  reader question proves it done, blast radius.

**Explore concrete solution / fix options**: sketch the viable approaches, name
their trade-offs, and recommend one. If two approaches are genuinely balanced,
present both (recommendation first) and let the user pick — never assume.

→ **Output**: refined task statement with design decisions and a fix approach
captured

### 4. Classify — category and priority (the decision, made together)

I propose a classification and justify each in one line; you confirm or override:

- **Type prefix** — per the conventions table. Tie-breakers:
  - Exploitable or weakens the security posture → `SEC-` (never `BUG-`).
  - Wrong behavior vs. spec/intent → `BUG-`; slow but correct → `PERF-`.
  - No behavior change, code only → `REF-`; missing coverage only → `TEST-`;
    prose only → `DOC-`; new user-visible capability → `FEAT-`.
- **Priority**:
  - `P1` — security/data-integrity issues, or blocks the current milestone's
    earliest open stage.
  - `P2` — should happen this milestone or soon after; real user/developer pain.
  - `P3` — true "someday": nice-to-have, cosmetic, speculative.
- Sanity-check against the board: I name 1–2 neighboring tasks of the proposed
  priority so you can compare ("this would sit above P2-REF-error-handling —
  agree?").

→ **Output**: agreed `P<prio>-<TYPE>-<slug>` name

### 5. Acceptance criteria (how do we know it's done?)

I propose **2–5 testable, observable outcomes** — e.g. _"only the workspace owner
can delete it (other members see 403)"_, _"name is validated to 1–100 chars"_ —
and you confirm, refine, or reject; these drive testing. For trivial tasks a
single "done when" line in `detail.md` is enough — don't inflate.

→ **Output**: acceptance criteria list

### 6. Dependencies & conflicts (does this fit?)

- **Blocking tasks**: does this depend on an open task or milestone stage?
  For a split set from step 2, this is where the dependency graph is finalized.
- **North star**: on the path, or drifting (scope creep, priority inversion,
  security compromise, yak-shaving)?
- **Secrets / PII**: does it touch sensitive data? Does it follow the security
  standards?

If conflicts exist, I flag them and ask: adjust scope, defer, or proceed.

→ **Output**: dependencies listed, conflicts resolved

### 7. File it (lock it in)

Per the shared conventions:

1. Pick a slug no other task uses (grep `spec/`, including `done/`).
2. Create `spec/tasks/P<prio>-<TYPE>-<slug>/` with `detail.md`:

   ```markdown
   # <TYPE>-<slug>: [Title]

   **Priority:** P<prio>
   **Area:** [files / modules touched]

   **Problem:**
   [What's wrong or missing, why it matters, why now. For features: the user
   story — as a <user>, I want <action>, so that <outcome>.]

   **Scope:**
   [In scope / explicitly out.]

   **Acceptance criteria:**
   - [ ] Criterion 1
   - [ ] Criterion 2

   **Dependencies / related:** [tasks, or "none"]
   **Security notes:** [auth/PII/validation touched, or "n/a"]
   ```

3. Add `design.md` (target architecture, implementation steps) only when the
   task earned a real spec in steps 3–6 — fold everything into `detail.md`
   otherwise.
4. For a split set from step 2: file every task, and record the cross-
   dependencies in each `detail.md` under `**Dependencies / related:**` using
   the stable `<TYPE>-<slug>` handles, so the blocking order survives priority
   renames.
5. Suggest the milestone home: a split set should be grouped so it ships
   together in dependency order — propose `/telos-milestone-create` to assemble one
   (or `/telos-milestone-update <version>` if a planned release under
   `spec/milestones/` already fits, likewise for a single task that belongs
   there). Never move tasks yourself; filing ends in `spec/tasks/`.
6. If `spec/ideas.md` holds an idea this task covers, append the task's
   `<TYPE>-<slug>` handle to that idea's line and delete any sub-bullets the
   task now covers — what stays is what is still uncovered (see `/telos-idea`).
7. Report: the directories created, the classification rationale, the
   dependency order for a set, and where it lands on the board relative to the
   next-work rule.

→ **Output**: task filed in `spec/tasks/` and ready for work

## Ground rules

- **Always sync**: I ask, you answer, I document — no ghostwriting, and every
  question carries a proposed answer.
- **Domain expertise**: I adopt the relevant specialist lens and challenge the
  design.
- **North star first**: drift gets flagged before filing, per the guard protocol.
- **Testable criteria**: acceptance criteria must be observable and unambiguous.
- **Security is a must**: it is taken seriously and without compromise. A
  security trade-off is acceptable only when the user explicitly defines it and,
  after the risk is spelled out, confirms and accepts it — never assumed
  silently. Hardest push-back when a `SEC-` issue is being filed as `P3`.
- **One deliverable per task**: a description that chains outcomes with "and",
  stays too general, or bundles many changes at once gets split in step 2 into
  minimal tasks with explicit dependencies — never filed as one oversized task
  without your sign-off.
- **No scope creep**: if scope expands during discussion, I ask — this task or a
  separate one?
- **You own the final classification**: I recommend firmly, then defer.

If at any step you want to change scope, add detail, or refocus, say so — the
interview adapts.

$ARGUMENTS
