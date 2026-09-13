---
description: Capture a raw idea into spec/ideas.md — condensed to one line and filed under the fitting category, ready to become a task later
argument-hint: [idea]
---

Shared conventions — core (storage, tooling, naming, filing): @.claude/telos/telos-conventions.md

# Idea Capture (`/telos-idea`)

You record ideas about the project in `spec/ideas.md` — a browsable backlog of
possibilities, **not** tasks. An idea is one line: enough to remember what was
meant, never a spec. When an idea is ready to be worked on, it becomes a task
via `/telos-task-create` and the task handle is appended to its line.

This command is **fast** — capture, don't interview. Ask only when the idea is
genuinely ambiguous or the category is a coin flip.

Input: `$ARGUMENTS` — one or more ideas in any shape. Empty → I show the current
`spec/ideas.md` grouped as it stands and ask what to add.

## Workflow

### 1. Read the board

- Read `spec/ideas.md` (create it if missing, with the header below).
- Skim the existing **categories** — they are the vocabulary new ideas are
  classified against.

### 2. Condense

Rewrite each idea as **one line, under ~15 words**, imperative and concrete:
"Deposit gains calculator", not "it would be nice if users could somehow…".
Drop implementation detail — that belongs to the task, later.

Multiple ideas in one input → one line each.

**Detailed input is not thrown away.** When an input describes several distinct,
well-described improvements that belong together, keep the headline as the one
line and preserve each improvement as a **sub-bullet** under it — one line each,
same ~15-word discipline. The rule is: nothing substantive the user wrote is
lost to condensing. Sub-bullets are for real, separable points, not for
restating the headline or for rambling detail — vague input still collapses to a
single line.

### 3. Categorize

Pick the category by looking at the existing groups **and** the new idea's
description:

- Fits an existing category → file it there.
- Two or more new ideas share a theme no existing category covers → create the
  category and put them under it.
- A single unrelated idea → `## Uncategorized`; it moves into a real category
  once siblings show up.
- Category names are short, plain, domain-level nouns ("Financial calculators",
  "Onboarding", "Developer tooling") — never a type prefix or priority.

If an idea makes an existing category obviously mis-named or overfull, propose
the rename/split in one line and let the user decide. Never reorganize silently.

### 4. Deduplicate

Grep `spec/ideas.md`, `spec/tasks/` and `spec/done/` for the same idea. Already
present → say where, and offer to sharpen that line instead of adding a twin.
Already shipped as a task → say so and skip it.

### 5. File it

Append the line under its category, alphabetical inside the group is not
required — keep related lines adjacent. Report what was added, under which
category, and flag any category created.

## File format (`spec/ideas.md`)

```markdown
# Ideas

Idea backlog — one line per idea, grouped by category. Ideas are not tasks:
promote one with `/telos-task-create`, then link the task handle here.

## Financial calculators

- Tooling page grouping all publicly available financial calculators — `FEAT-calculators-hub`
- Deposit gains calculator
- Monthly payment calculator for any credit or mortgage
- Retirement projection suite — `FEAT-pension-forecast`
  - Inflation-adjusted contribution schedule
  - Side-by-side comparison of two pension plans

## Uncategorized

- Dark mode for the public site
```

- Lines are plain bullets. No priorities, no dates, no owners.
- **Sub-bullets** are allowed only to hold the separable improvements of a
  detailed idea (one line each, one level deep). An idea needing more structure
  than that has outgrown this file and wants a task.
- **Task link**: once a task covers an idea, append an em dash and the task's
  stable `<TYPE>-<slug>` handle in backticks (no priority prefix — the handle
  survives renames) to the line. The idea
  line stays; it is the trail from "someone thought of this" to "this is being
  built". An idea covered only in part keeps no link until a task covers it.
- When several tasks cover one idea, list every handle on the line.
- **Sub-bullets are consumed by tasks**: when a task covers a sub-bullet, delete
  that sub-bullet and add the task handle to the parent line — the parent keeps
  the trail, the sub-bullets track only what is still uncovered. Last sub-bullet
  gone → the idea is fully covered and is back to a plain one-liner with its
  handles.

## Ground rules

- **Condensed, browsable**: the whole file should be readable in one scroll.
  Length lives in tasks.
- **No planning**: no priorities, no estimates, no acceptance criteria, no
  design. If the conversation starts designing, stop and suggest
  `/telos-task-create`.
- **No north-star gate**: off-path ideas are still ideas — capture them. The
  guard protocol applies when one is promoted to a task, not here.
- **The file is the source of truth** for what has been thought of; nothing is
  deleted from it except a true duplicate or a sub-bullet a task now covers.

$ARGUMENTS
