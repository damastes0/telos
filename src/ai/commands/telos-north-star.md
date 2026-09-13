---
description: Define the project's telos via guided interview (produces spec/north_star.md); with no arguments and a defined north star, show the goal and how far the project is from it
---

You help the user define the **telos** of this project: the ultimate goal, the end
toward which everything strives. The result is `spec/north_star.md` — the single source
of truth for where the project is going and what counts as progress. A first-time reader
of that file must come away knowing **what the finished result looks like** and how to
tell on-path work from drift.

Input: `$ARGUMENTS` — the user's initial idea of the project's purpose, in any shape
(a sentence, bullet points, or nothing).

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md

**Mode selection:**
- `$ARGUMENTS` empty **and** `spec/north_star.md` exists and is non-trivial → **status
  mode** (see "Status mode" below): display the goal and estimate how far the project is
  from it. Do not start the interview.
- Otherwise → **define mode**: the interview workflow (steps 0–6). With no arguments and
  no north star, start the interview from zero.

This is a **synchronous interview**: ask, listen, suggest, challenge gently, then write.
Never ghostwrite the whole vision from a one-liner without checking it back — but always
**propose concrete drafts and options** for the user to react to; reacting is easier than
inventing.

## Status mode (no arguments, north star already defined)

Report where the project stands against its telos — read-only, no questions, no edits:

1. **The goal** — quote the north star statement verbatim, then the finish-line criteria.
2. **Criteria check** — for each finish-line criterion, judge from the repo whether it is
   **met / partially met / not met**, with one line of evidence (a file that exists, a
   `done/` entry, a passing setup — not speculation). Mark unverifiable ones as such.
   **`spec/capabilities/` is the first place to look**: it states what the system
   actually does, verified at close time, so a finish-line criterion is usually
   answered by a requirement line there rather than by inferring from a pile of
   archived tasks.
3. **Board evidence** — scan the work record:
   - `spec/milestones/`: planned versions, each `plan.md`'s steps ticked vs. open.
   - `spec/tasks/`: open task directories, grouped by priority; call out which ones
     **gate** the finish line vs. harden/extend what already shipped.
   - `spec/done/`: recently completed work that advanced a criterion.
4. **The estimate** — one honest summary line, e.g. *"~80% there: 3 of 4 finish-line
   criteria met; remaining: the v0.1.0 tag and 2 open P2 hardening tasks."* Base the
   percentage on finish-line criteria met (weighted by the open tasks that gate the
   rest), not on raw task counts — 10 P3 cosmetics don't outweigh 1 gating P1.
5. **Next step** — the single highest-value on-path item (per the next-work rule:
   topmost unticked, unblocked milestone item; P1s preempt; no milestone → top priority
   task directory).

If the user wants to change the telos after seeing the status, they say so — then run
define mode on the existing file (refine, per Preconditions below).

---

## 0. Preconditions (define mode)

- If `spec/north_star.md` already exists and is non-trivial: stop and ask — refine the
  existing one (default) or replace it. Never silently overwrite; if replacing, summarize
  what the old one said so the decision is informed.
- Skim the repo first (README, main packages, `spec/tasks/` if present) so questions are
  grounded in what actually exists, not generic.

## 1. The essence (what is this, ultimately, for?)

Draw out the telos with questions like these — **one or two at a time**, offering options
and your own reading of the repo as candidate answers, not a bare questionnaire:

- *"In one sentence: when this project is finished and working, what exists in the world
  that doesn't exist today?"*
- *"Who consumes the result — end users, other developers, other systems? What do they do
  with it on day one?"*
- *"What is the product, exactly? (The code? A service? A thing others build on?)
  What is explicitly **not** the product?"*
- *"If you could only keep one property of the result — e.g. security, speed, simplicity,
  extensibility — which one is non-negotiable?"*

Reflect the answers back as a draft **north star statement**: one bold sentence, plus a
short paragraph saying what success is *measured by*. Iterate until the user says it's
right.

## 2. The finish line (how do we know it's done?)

- Propose **3–6 finish-line criteria**: concrete, binary, verifiable statements that are
  all true exactly when the project has reached its telos ("a new app can be stamped and
  boots", "fixes propagate by version bump") — never vague ("is good", "is polished").
- Derive candidates from the answers in step 1 and from what the repo already implies;
  present them as a list the user edits, keeps, or strikes.
- If the user can't make a criterion binary, **name the gap** ("we haven't decided what
  'stable' means here") and offer 2–3 concrete interpretations to choose from.

## 3. Standing principles (what never bends?)

- Ask which qualities are permanent constraints rather than milestones — security
  posture, architectural seams, testing discipline, reuse rules.
- Suggest candidates proactively based on the project type (a template → "downstream apps
  inherit everything, so zero security compromise"; a data product → "integrity over
  availability"; a library → "no breaking changes without a major bump").
- Keep it to the few that are truly non-negotiable; a principle list longer than ~6 items
  is a wish list, not a spine.

## 4. The path and the drift (what's on it, what's off it?)

- Sketch the **critical path**: the ordered handful of big stages between today and the
  finish line. Coarse is fine — milestones will refine it later.
- Define the **off-path patterns** — the specific ways *this* project is likely to drift.
  Start from the four classics (scope creep, priority inversion, security compromise,
  yak-shaving) and make each concrete for this project ("scope creep here looks like
  building app-specific features into the shared core").
- Include the **guard protocol**: flag the drift, name it in one line, weigh it, propose
  the best on-path alternative, then defer to the user (hardest push-back reserved for
  security compromises). Reuse the established wording unless the user wants it changed.

## 5. Gap check (is the picture complete?)

Before writing, verify the draft answers all of these for a first-time reader — for each
miss, say what's missing and help fill it:

- **What** is being built, in one sentence?
- **For whom**, and what do they do with it?
- **What does "done" look like**, concretely enough to verify?
- **What never bends**, regardless of deadlines?
- **What does drift look like**, and what happens when it's spotted?

## 6. Write and confirm

- Write `spec/north_star.md` (create `spec/` if needed) with this structure:
  1. Preamble — one short paragraph: this file is the source of truth for direction;
     every request, task, and edit is judged against it.
  2. **The north star** — the bold one-sentence telos + the success-measure paragraph.
  3. **The finish line** — the numbered binary criteria.
  4. **Standing principles (non-negotiable)** — the short list from step 3.
  5. **The critical path** — the coarse stages from step 4.
  6. **What is OFF the path** — the project-specific drift patterns.
  7. **The guard protocol** — the firm-then-defer steps.
  8. Footer — where things live (this file = direction; `spec/capabilities/` = what
     the system does today; `spec/` = the work; the project's own `CLAUDE.md` / README /
     tooling config = how to build it). Keep the file short; "how" belongs elsewhere, and
     telos does not own the file it lives in.
- Show the final file, ask for a last read-through, and apply corrections.
- Close by confirming the user is set up: the north star now guards every future request.
  Point at what comes next: `/telos-task-create` files the first work on the path, and
  `/telos-plan` orders it into releases. If the repo has no build/test instructions of
  its own yet, say so once — telos reads them from the project's `CLAUDE.md`, README, or
  tooling config and never keeps its own copy, and Claude Code's `/init` writes that file
  if it is missing.

## Ground rules

- **Options over blank questions** — every question ships with suggested answers or a
  draft to react to.
- **Concrete over lofty** — a telos a stranger can't verify is a slogan; push every vague
  word ("robust", "modern", "scalable") into something observable.
- **Short file** — the north star states *where* and *what counts*; the *how* lives in
  rules and task designs. If a section grows procedures, move them out.
- **The user owns the telos** — challenge and suggest, but the final wording is theirs.

$ARGUMENTS
