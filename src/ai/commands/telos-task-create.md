---
description: Define a new task via guided interview — clarify the problem, question the design with a domain-expert lens, classify its type and priority, file it under spec/tasks/, and end with a step-by-step implementation plan
argument-hint: [task idea]
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md
Shared conventions — task files, plans & capabilities: @.claude/telos/telos-conventions-tasks.md
Shared conventions — the release plan: @.claude/telos/telos-conventions-release.md

# Task Definition Workflow (`/telos-task-create`)

You help the user turn a rough idea, complaint, or observation into a well-defined
task **before any work starts** — a feature, a bug, a security issue, a refactor,
docs, tests, or a performance fix. This ensures:

- Requirements are well understood — and where one was assumed rather than
  asked, the assumption is written down instead of buried
- The design is questioned by the relevant domain expert (DB engineer for data
  paths, UX designer for UI, security engineer for auth, …)
- Alignment with the north star is verified
- No conflicts with existing tasks, and no silent regression of behavior the
  project has already shipped (`spec/capabilities/`)
- Clear, testable acceptance criteria
- The task lands on the board with the right **category** and **priority**
- The task ends with an **implementation plan** — the work split into small
  steps, ready for `/telos-task-apply` or a milestone plan to merge

This is an **interview with one gate**, not a questionnaire. Most answers do
not need a round trip: I take the best available answer, **record it as an
assumption** with the reason it is the safe default, and put the whole set to
you at a single confirmation gate (step 6b) where you overturn any of them at
once. I stop to ask mid-flight only for **load-bearing** questions — the ones
where a wrong answer means redoing the design, the scope, or the
classification — and for anything touching security, data migration, or a
scope cut, which are load-bearing by definition.

The point is not to guess more; it is to batch. Nothing is filed before you
have seen every assumption it rests on. See **Recorded assumptions** in the
shared conventions.

Input: `$ARGUMENTS` — the idea in any shape (a sentence, an error message, a pasted
TODO). Empty → I ask what's on your mind.

## Workflow

### 1. Capture & context (what are you proposing?)

- Restate the idea in one sentence; confirm I understood the problem, not a
  presumed solution.
- Explore before asking. The searches below are recon, not judgement — when
  they span more than a couple of files, hand them to `telos-fact-checker`
  (duplicate sweep, the capability check, and the grep for the code the idea
  touches, in one brief) and work from the compact report. You need the
  conclusion — "no duplicate; `FEAT-x` is adjacent; `auth.md` line 3 governs
  this" — not the files themselves. Evaluating the *design* stays here:
  - Grep the code the idea touches; identify the domain (database? UI? handler?
    infrastructure?).
  - **Evaluate the issue**: for a bug/security/perf idea, confirm it is real
    and current (reproduces, present in the code) and locate the **root
    cause**, not just the reported symptom — check sibling call sites that
    share it. For a feature/refactor/docs idea, confirm it isn't already
    delivered or superseded.
  - Search `spec/tasks/` and `spec/done/` for duplicates or overlapping tasks.
  - **Read `spec/capabilities/`** for the behavior the project already has in
    this area. It answers two things `spec/done/` cannot: whether the feature
    is already delivered, and which shipped requirements this idea would
    contradict. For a `BUG-`, the requirement the code is violating is usually
    already written there.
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
4. Ask: file all resulting tasks now in one pass, or work through them one at a
   time? Default to "all at once" once the split is confirmed.
5. Run steps 3–8 for **each** resulting task (shared context gathered once;
   classification, criteria, filing, and its own implementation plan per task)
   — each task gets its own confirmation gate (step 6b) before it's filed.

→ **Output**: one task, or an ordered set of tasks with explicit dependencies

### 3. Domain expert review (is this designed well?)

Based on the domain, I adopt the relevant specialist lens and work through the
design questions below — not gotchas, but the ones whose answers change the
task. Each gets an answer either way; what differs is whether it costs you a
round trip:

- **Load-bearing** (a wrong answer means redoing the design, the scope, or the
  classification; or it touches security, PII, a data migration, or a scope
  cut) → **asked now**, as a numbered list or multiple-choice options when the
  answer space is small enough to enumerate, never buried in prose, each with
  my best-guess answer.
- **Everything else** → answered with the best available reading of the code
  and the project's existing patterns, and **recorded as an assumption** for
  the step-6b gate.

Typically that is 0–2 questions asked and the rest recorded. A task with no
load-bearing unknown asks nothing here and goes straight to the gate.

The questions themselves, by domain:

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

**Evaluate implementation scenarios**: for anything non-trivial — more than one
viable approach, real trade-offs, or it spans more than one domain — sketch
**three distinct implementation scenarios** (not three trivial variants of the
same idea). For each, give a one-line description plus its pros and cons
(complexity, blast radius, performance, maintainability, fit with existing
patterns). Weigh them against each other and **make a recommendation with
reasoning** — don't just list options and punt. A trivial task with one obvious
approach skips this: say so in one line instead of manufacturing scenarios.

→ **Output**: refined task statement with the evaluated scenarios (or a
one-line "obvious approach" note for trivial tasks), the chosen approach, and
the reasoning captured

### 3b. Resolve the load-bearing unknowns (only if there are any)

If step 3 surfaced load-bearing questions, ask them **now, in one batch** —
before the design is built on a guess that a later answer would invalidate.
Present the problem, the chosen scenario, and the questions together, each with
my recommended answer first.

If there were none, say so in one line and continue to step 4 without
stopping. The full picture — including every assumption — still reaches you at
the step-6b gate; this step exists only for the answers that cannot wait
that long.

→ **Output**: load-bearing questions answered, or explicitly none

### 4. Classify — category and priority (the decision, made together)

I derive a classification and justify each in one line. It is **proposed, not
gated here** — you confirm or override it at step 6b along with everything
else:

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
which you confirm, refine, or reject at step 6b; these drive testing. For
trivial tasks a single "done when" line in `detail.md` is enough — don't
inflate.

Write them as statements about the **system**, not about the work ("the owner
can delete", not "add a delete button"). These exact lines are what
`/telos-task-done` and `/telos-milestone-done` promote into
`spec/capabilities/` once they are verified — a criterion phrased as a chore
cannot be promoted and has to be rewritten at close time.

→ **Output**: acceptance criteria list

### 6. Dependencies & conflicts (does this fit?)

- **Blocking tasks**: does this depend on an open task or milestone stage?
  For a split set from step 2, this is where the dependency graph is finalized.
- **Shipped behavior** (`spec/capabilities/`): does any acceptance criterion
  here contradict a requirement the project already ships? Compare the criteria
  from step 5 against the capability files read in step 1, line by line, in the
  areas this task touches.
  - Contradicts nothing → nothing to record.
  - Deliberately changes or ends a shipped behavior → list every affected
    requirement under `**Supersedes:**` in `detail.md`, one sub-bullet each,
    **copied character for character** from the capability file. The close
    applies exactly those edits, and `telos.sh lint` matches the text literally
    from both ends — before the close it must exist, after the close it must be
    gone or changed. A paraphrase reads as a stale declaration and fails the
    lint. **Naming it is what makes it a decision instead of a regression.**
  - Contradicts one *by accident* → that is a regression, and it is
    load-bearing: stop and ask whether the shipped behavior is being changed on
    purpose, is a bug in the requirement, or is a constraint this task has to
    respect.
  - A `MODIFIED`-shaped change usually also changes the bump level a milestone
    will derive — say so here, so it isn't a surprise at
    `/telos-milestone-create`.
- **North star**: on the path, or drifting (scope creep, priority inversion,
  security compromise, yak-shaving)? Check the **standing principles** section
  specifically — a task that bends a non-negotiable is load-bearing, never an
  assumption.
- **Secrets / PII**: does it touch sensitive data? Does it follow the security
  standards?

If conflicts exist, I flag them and ask: adjust scope, defer, or proceed.

→ **Output**: dependencies listed, superseded requirements named, conflicts
resolved

### 6b. Confirm the whole task (the gate)

One message, one round trip — everything proposed since step 3, presented
together so it can be corrected in a single pass:

1. **The problem** and the chosen implementation scenario, with the reasoning
   in one or two lines.
2. **Assumptions** — every answer I took without asking, each with its
   one-line reason. This is the part to read closely: it is where the task
   could be wrong in a way nothing else reveals.
3. **Classification** — the proposed `P<prio>-<TYPE>-<slug>`, with the 1–2
   neighboring tasks from step 4 for comparison.
4. **Acceptance criteria** — the list from step 5.
5. **Dependencies, superseded requirements, and anything flagged** by the
   guard protocol.

Ask directly: **does this match what you meant, and are the assumptions
right?**

- Confirmed → file it (step 7).
- Corrected → take the corrections as new input, re-run only the parts of
  steps 1–6 they touch (never restart from scratch), and re-present. An
  overturned assumption often invalidates others — say which ones changed with
  it rather than presenting a silently different task.

**Nothing is written before this gate passes.**

→ **Output**: confirmed task statement, assumptions, classification, and
criteria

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

   **Assumptions:**
   - [Answer taken without asking — the one-line reason it is the safe default.]
   - [Omit the field entirely when everything was asked.]

   **Acceptance criteria:**
   - [ ] Criterion 1
   - [ ] Criterion 2

   **Supersedes:**
   - `<capability>.md` — [the requirement line's text, copied character for
     character from the capability file]
   [or the single line `**Supersedes:** none`]
   **Dependencies / related:** [tasks, or "none"]
   **Security notes:** [auth/PII/validation touched, or "n/a"]
   ```

3. Add `design.md` with the target architecture and the chosen approach from
   step 3 — plus the implementation plan written in step 8. A task with one
   obvious change folds its single step into `detail.md` instead.
4. For a split set from step 2: file every task, and record the cross-
   dependencies in each `detail.md` under `**Dependencies / related:**` using
   the stable `<TYPE>-<slug>` handles, so the blocking order survives priority
   renames.
5. Place it on the roadmap — `spec/release-plan.md` exists → **add the task
   to it**, per the **release plan** in the shared conventions: into the
   release whose theme, bump level, and dependency order it fits, or — when it
   must ship before everything else (P1, or a security/data-integrity fix) and
   no release at the top already fits — as a **new release inserted above every
   release not yet assembled**, at the bump level its own type sets (a fix
   alone → patch). A split set from step 2 goes into one release, in dependency
   order, so it ships together. A task nobody needs scheduled stays off the
   plan and waits in `spec/tasks/`.

   No `spec/release-plan.md` → suggest the milestone home instead: propose
   `/telos-milestone-create` to assemble one (or `/telos-milestone-update
   <version>` if a planned release under `spec/milestones/` already fits,
   likewise for a single task that belongs there), or `/telos-plan` to triage
   the whole board into a roadmap.

   Either way, never move tasks yourself; filing ends in `spec/tasks/`.
6. If `spec/ideas.md` holds an idea this task covers, append the task's
   `<TYPE>-<slug>` handle to that idea's line and delete any sub-bullets the
   task now covers — what stays is what is still uncovered (see `/telos-idea`).
7. Report: the directories created, the classification rationale, the
   assumptions recorded, any superseded capability requirements, the dependency
   order for a set, where it landed on the release plan (naming the release,
   and saying so plainly when it was inserted ahead of everything else), and
   where it lands on the board relative to the next-work rule — then continue to step 8 for the implementation plan.

→ **Output**: task filed in `spec/tasks/`, ready for its plan

### 8. Plan the implementation (split it small)

The task isn't done being defined until the work is broken down. Following the
**task implementation plan** rules in the shared conventions, append an
`## Implementation plan` section to the task's `design.md`:

- Split the chosen approach into **small steps** — one focused change plus its
  check each, finishable in one sitting. Anything bigger is two steps.
- Order them so foundations come first: types, schema/storage, helpers, then
  the code that uses them, then wiring and UI. Each step should leave the
  project working.
- Every step is a `- [ ]` checkbox naming the files/modules it touches, the
  check that proves it, and which acceptance criterion it advances. Follow
  *Cheapest proof per step*, *Intent, not transcribed file state* and *Repeated
  edits name a search* in the shared conventions: the named check is the
  *narrowest* one that fails if the step is wrong (full suites run once at the
  end of an apply run, not per step); a step points at the seam and the search
  that finds it rather than quoting line numbers that will have moved by the
  time anyone implements it.
- Mark a step that depends on another task with that task's `<TYPE>-slug`
  handle ("blocked by: FEAT-file-storage") — the milestone plan uses those to
  order and interleave.
- A truly one-change task says so in one line rather than manufacturing
  phases.
- For a split set from step 2, each task gets its own plan; steps that would be
  shared across two of them are planned in the task that owns the seam and
  referenced from the other.

Show the plan and ask for confirmation — the second and last round trip. It is
the script `/telos-task-apply` will execute, and the raw material a milestone
plan merges.

→ **Output**: `## Implementation plan` in `design.md`, confirmed by the user

## Ground rules

- **Assume and record, ask only what is load-bearing**: a question whose wrong
  answer would mean redoing the design, scope, or classification is asked (step
  3b); everything else is answered with the best available reading and written
  into `**Assumptions:**` with its reason. Security trade-offs, data
  migrations, and scope cuts are load-bearing by definition and are never
  assumed.
- **Nothing is filed unseen**: every assumption reaches you at the step-6b
  gate, in one message, before anything is written. Batching the questions is
  the point — guessing past you is not.
- **Questions carry answers**: whatever is asked comes as a numbered list or
  multiple-choice options with my recommendation first, never buried in
  prose.
- **Domain expertise**: I adopt the relevant specialist lens and challenge the
  design.
- **Evaluate before deciding**: non-trivial tasks get three concrete
  implementation scenarios weighed against each other, not a single guess
  presented as the answer (step 3). The chosen one is confirmed with you at the
  step-6b gate.
- **Check against what already ships**: criteria are compared with
  `spec/capabilities/` before filing. A deliberate change to shipped behavior
  is declared under `**Supersedes:**`; an accidental one is a regression and
  gets asked about, never filed.
- **Criteria describe the system, not the work**: they are the lines that
  become the capability spec at close time, so they are written as observable
  behavior from the start.
- **The roadmap stays current**: when `spec/release-plan.md` exists, the task
  is placed in it as it is filed — urgent work as its own release ahead of the
  queue — so the plan never falls behind the board. Placement is reported, not
  silent; the user moves it in one line.
- **North star first**: drift gets flagged before filing, per the guard protocol.
- **Testable criteria**: acceptance criteria must be observable and unambiguous.
- **Security is a must**: it is taken seriously and without compromise. A
  security trade-off is acceptable only when the user explicitly defines it and,
  after the risk is spelled out, confirms and accepts it — never assumed
  silently. Hardest push-back when a `SEC-` issue is being filed as `P3`.
- **Every task ends with a plan**: the implementation is split into small,
  ordered, checkbox steps before the interview ends (step 8) — a task filed
  without its plan is unfinished. Rework of the design later goes through
  `/telos-task-update`, which rewrites the plan.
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
