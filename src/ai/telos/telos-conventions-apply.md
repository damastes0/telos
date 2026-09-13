# Telos conventions — applying a plan

How an apply run paces itself, loads context, delegates to subagents, and
decides whether a red check is its own. Loaded by `/telos-task-apply` and
`/telos-milestone-apply`. Read with `telos-conventions.md` (core).

## Loading code context cheaply (apply commands)

The plan is the script, but each step still has to load the code it changes
and the **seam it builds on** — a prior step's output, an upstream service,
the interface a caller expects. On a typical apply run this load is the single
largest cost, and most of it is avoidable:

- **Pull the contract, not the whole file.** When a step needs how something
  is *called* — a signature, a return/DTO shape, the public surface of a
  module — get exactly that: an interface or signature lookup, a code-graph
  query, or a `telos-fact-checker` recon asked to return the seam and nothing
  else. Reading a large service end to end to use one method is the default
  waste here. This is **Delegating to agents** rule 2 (delegate when the
  output compresses) applied to reading code — and *compression*, not
  parallelism, is the trigger, so it holds on a single-track run too.
- **Range-limit the reads you keep.** When you do open a known large file,
  read the one class or function the step touches, not the module.
- **A new file that mirrors an existing one** — a second handler, a parallel
  template, another test module — is copied from its sibling and edited down,
  not composed from a blank file. You pay for the delta, not for re-deriving
  a shape the repo already contains.

A full read is still right when a step's decision genuinely turns on a file's
whole shape — a design's reasoning, a plan step's detail, a capability spec.
The rule is against reading a file to learn one line of it.

## Standing principles at the scope gate (apply commands)

Both apply commands, at the scope gate, read the non-negotiables in
`spec/north_star.md` and name any scoped step that bends one, one line each.
Principles constrain *how* the work is done rather than what gets built, so
they are invisible from the plan alone — a step reads as reasonable while
quietly costing a non-negotiable. Naming them before the first step is also
what makes the checkpoint trigger usable mid-run; discovering a principle
after the diff exists is the expensive order.

What a named bend then does differs by command:

- **`/telos-milestone-apply`**: a bend already accepted at the milestone gate
  is a row in the plan's `## Principle exceptions` — read that section first;
  those steps proceed without stopping, the decision having been taken and
  recorded. A step bending a principle with **no** row is undecided, and still
  stops.
- **`/telos-task-apply`**: the ad-hoc path has no milestone plan and so no
  `## Principle exceptions` section to consult — every bend is undecided by
  definition, and stops for the user.

## Review checkpoints (apply commands)

`/telos-task-apply` and `/telos-milestone-apply` implement step by step and
**stop for review** before continuing whenever the unreviewed pile grows
beyond what a user can read in one sitting. Pause when, since the last review,
any of these is true:

- more than ~5 files touched or ~300 lines changed;
- 3 plan steps ticked — counting steps that carried a **decision**. Mechanical,
  independently checked steps (the same one-line edit repeated across files, a
  documentation sentence) don't count toward this trigger: it exists to cap
  unreviewed judgement, not unreviewed lines;
- a track finished, or the next step rests on a decision the finished steps
  just invalidated;
- the step touched auth, security, data migrations, or deleted anything;
- the step bends a **standing principle** from `spec/north_star.md`. A
  non-negotiable is where drift is least visible and most expensive: the code
  looks reasonable in isolation, and only the principle says otherwise. Name
  the principle and stop, even if nothing else on this list has tripped.

At a checkpoint: report what changed (files, steps ticked), name the next step,
and **wait**. The user continues, or redefines the work with
`/telos-task-update` — which rewrites the task's implementation plan and, when
the task sits in a milestone, that milestone's plan steps in the same pass.
The numbers are a guide: one hairy step is its own checkpoint, and a run of
trivial ticks may pass them when the user has said to keep going.

## Step execution with agents (apply commands)

The general rules — script before agent, evidence never verdicts, tier matched
to judgement, and what is never delegated — are in **Delegating to agents**
(core). What follows is what those mean at the level of a single plan step.

Steps run in-line by default. Delegate a step to a subagent only when it
genuinely helps:

- independent steps in different tracks/files → one agent each, in parallel;
- a step with large exploration but a small diff (find every call site, then
  change them) → the agent keeps that noise out of the main context;
- a step that wants a specialist lens the available agent types actually offer;
- a step whose **check produces long output** — a full suite, an integration
  run — where `telos-fact-checker` runs it and returns pass/fail plus the
  failing assertions, and the log never enters the lead's context. A single
  fast unit test is cheaper run in-line than shipped to an agent.

**Parallel tracks are the designed case.** `plan.md` groups independent work
into named tracks precisely so it can run at once, and a step that needs
another track's result says so with "blocked by". When the scoped work spans
two or more tracks with no cross-blocks between them, running one
`telos-fast-worker` per track is safe *by construction* — the tracks were built
not to touch each other. Join the batch before the next review checkpoint, and
report per track. If two tracks turn out to touch the same file, the plan's
merged-seam rule was broken: stop and say so rather than letting two agents
fight over it.

Keep a step in-line when it is small, when it touches files an already-running
agent is editing (two agents in one file is a self-inflicted merge conflict),
or when that step is the one you are about to reconsider. An agent gets the
task's `detail.md`/`design.md` and its step verbatim, and invents no scope —
the plan is still the script. Dependent chains stay in a single agent (or
in-line) so each step sees the previous one's code.

## Verification & pre-existing failures (apply commands)

An apply run verifies against the plan's **recorded baseline**, not against a
blank slate. How to run the project's full checks and its narrow ones comes
from the project's own instructions — never assumed, and never hardcoded here.

- **Iterate narrow, verify once.** Per-step checks are the narrow ones the
  plan names. The project's full checks run once, when the scoped steps are
  done. Running a full suite to prove a one-line step is the default failure
  mode here.
- **Triage before investigating.** On a red check, take these in order and
  stop at the first that answers:
  1. **Recorded baseline** — a check it already records as failing, for the
     cause it records, is reported, not investigated.
  2. **Ownership test** — what does the failure touch, and is that file in
     your diff? A failure whose path does not intersect the diff is not
     yours: report it and move on. This is the whole triage when there is no
     baseline (an ad-hoc task, or a plan written before baselines existed).
  3. Otherwise it is yours — fix it.
- **Archaeology needs a reason.** Reconstructing a baseline (stashing the work
  and re-running a suite) is warranted only when the failing path *does*
  intersect the diff and its cause is still unclear. It is never the first
  move — and a missing baseline is not a reason to reconstruct one, it is a
  reason to report what you found red.
- **Baselines go stale.** The block records a commit and a date. If `HEAD` has
  moved past it, a check that is red now but green in the baseline is reported
  as *red since baseline, cause unknown* — never claimed as pre-existing.
- **Out-of-plan fixes stay out of the plan.** A pre-existing failure that is
  genuinely trivial may be fixed, but it is reported separately from the
  scoped steps, never ticked as one, and never quietly folded into the
  milestone's diff — the user decides whether it is its own task or its own
  commit.
- **A red check stops the run.** No step is ticked and no scope is reported
  done over a red check that triage left as yours.
