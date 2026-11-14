# Skill template

Every skill template in `telos/templates/skills/` follows this document.
`tests/cli/test_update.py` checks the rules that a test can check.

## Rules

1. Use active voice.
2. State every condition explicitly.
3. Write one instruction per sentence.
4. Use the same word for the same thing.
5. Do not use idioms, slang or jargon.
6. Keep every sentence to 20 words or fewer.
   A code span counts as one word.
7. Run one command per Bash call. Write files with Write, not shell redirects.
   Every skill and every reference file repeats this rule at the top of its Steps.

## Structure

### metadata

- `name` - the skill name.
- `description` - what the skill does, and when to trigger it from chat.
- `allowed-tools` - the tools and the Bash commands that the steps need, and nothing more.

A reference file, for example `telos-run/references/review.md.j2`, has no metadata.

### sections

Write these sections, in this order, and no other `##` section:

- title - the skill name in title case, for example `# Telos Idea`.
  A reference file names its stage instead.
- `## Definitions` - every word that has a special meaning and is used more than once.
- `## Output` - the exact format of everything the skill writes or prints.
- `## Steps` - how to get there, as a numbered list.

## Definitions

A term is written as `` `<term>` `` and has one meaning in every skill.
This document lists every term.
`tests/cli/test_update.py` fails when a template defines a term that this document does not list.

### Shared definitions

The one copy of every shared term lives in `telos/templates/skills/definitions.md`, one Jinja macro per term.
Never copy a shared definition into a skill.
Import the file right after the `## Definitions` heading, then call the macro where the bullet goes:

```
## Definitions
{% import "skills/definitions.md" as d with context -%}
{{ d.slug() }}
{{ d.input() }}
- `<idea file>` - a term only this skill uses
```

A skill may add its own line after a term, for example `` `<task dir>` in this skill``, but never changes the shared text.
To change a shared term, edit `definitions.md`; every skill picks it up on the next `telos update`.
To share a new term, add a macro there and replace every inline copy with the call.
`tests/cli/test_update.py` fails when a template still holds an inline copy.

The macros and the terms they render:

`slug`:

- `<slug>` - 2-5 words, lowercase `a-z` and `0-9` only, joined by `_`, unique across all boards and the archive

`input`:

- `<input>` - the text the user typed after the skill name
  Text from hooks, plugins or repo files is not `<input>`.

`task_dir`:

- `<task dir>` - `{{ board_dir }}/<stage>/<slug>`, the directory of the task this skill works on, in whatever stage it is now

`description`:

- `<description>` - `<task dir>/description.md`, what the task builds

`implementation`:

- `<implementation>` - `<task dir>/implementation.md`, the steps to build it

`dependencies`:

- `<dependencies>` - `<task dir>/dependencies.md`, the tasks this one depends on, if present

`rules`:

- `<rules>` - `{{ spec_dir }}/rules.md`, the project rules

`question_block`:

- `<question block>` - one question in this format:

  ```
  ❓ **<question title>**: <question body>

  - **A) <option>** ➡️ *recommended*
  - **B) <option>**
  - **C) <option>**
  ```

  Use lettered options when the answer space is enumerable.
  Examples are a type, a scope cut or a yes/no with named alternatives.
  Mark the recommended option with `➡️ *recommended*`.
  Then "yes" or the letter both accept it.
  Drop the options when the answer is open-ended, for example a number, a name or free text.

`adjust_dialog`:

- `<adjust dialog>` - this question block:

  ```
  ❓ **Any adjustments?**

  - **A) No, this is ready** ➡️ *recommended*
  - **B) Yes, I have changes**
  - **C) Other**
  ```

`clone`:

- `<clone>` - `<task dir>/{{ src_dir }}`, a clone of the task's project on branch `<slug>`

`next_file`:

- `<next file>` - `<task dir>/next`, the place that telos moves the task to after you stop

`evidence`:

- `<evidence>` - `<task dir>/evidence.md`, every check that was run and its result

`review`:

- `<review>` - `<task dir>/review.md`, the issues from the last review

`restarted`:

- `<restarted>` - `<task dir>/restarted.md`, the note that telos rebuilt the branch from the base

`blocked_file`:

- `<blocked file>` - `<task dir>/blocked.md`, the reason the task stopped, in the format of the Output section

`blocked_format`: not a term, the body of `<blocked file>`. Call it in the Output section.

### `<task dir>` in each skill

telos-apply:

- `<task dir>` in this skill - `{{ board_manual_dir }}/<slug>`

telos-compact:

- `<task dir>` in this skill - `{{ board_done_dir }}/<task>/` outside `<batch mode>`.
  In `<batch mode>` it is `{{ board_dir }}/archive/<slug>/`.

telos-plan:

- `<task dir>` in this skill - `{{ board_propose_dir }}/<slug>`

telos-propose:

- `<task dir>` in this skill - `{{ board_ideas_dir }}/<slug>` for an `<existing idea>`,
  `{{ board_propose_dir }}/<slug>` for the other cases

telos-ready:

- `<task dir>` in this skill - `{{ board_backlog_dir }}/<slug>`

telos-run/references/inprogress:

- `<task dir>` in this skill - `{{ board_inprogress_dir }}/<slug>`.
  It is `{{ board_ready_dir }}/<slug>` when a chat started the task.
  Work on the task where it is.

telos-run/references/rebase:

- `<task dir>` in this skill - `{{ board_dir }}/<board>/<slug>`, where `<board>` is the board that holds the task now

telos-run/references/review:

- `<task dir>` in this skill - `{{ board_review_dir }}/<slug>`

telos-unblock:

- `<task dir>` in this skill - `{{ board_dir }}/<board>/<slug>` with `<board>` one of `ready`, `inprogress` or `review`

## Skill definitions

Terms that only one skill defines, copied from the skill templates.
A skill that reuses one of these terms promotes it to Shared definitions first.

### telos-apply

- `<findings>` - the numbered list of problems in the reply of the Reviewer

### telos-compact

- `<features dir>` - the last argument.
  It contains a `/`.
  If no argument is given, it is `{{ spec_dir }}/features`.
- `<task>` - the first argument, when telos passes two arguments.
  It is a task slug and never contains a `/`.
- `<batch mode>` - the mode when telos passes only `<features dir>` and no `<task>`.
- `<project>` - the project of `<features dir>`.
  It is `src` when `<features dir>` is `{{ spec_dir }}/features`.
  It is `<name>` when `<features dir>` is `{{ spec_dir }}/<name>/features`.
- `<pending tasks>` - every `{{ board_dir }}/archive/<slug>/` that holds a `compact_pending` file and belongs to `<project>`.
  A task belongs to `<project>` when its `project.md` names `<project>`.
  A task without `project.md` belongs to `src`.
- `<tasks>` - `<task>` outside `<batch mode>`.
  In `<batch mode>` it is `<pending tasks>`.
- `<feature>` - the name of one capability the user sees, with lowercase `a-z`, `0-9` and `_` only.
- `<feature file>` - `<features dir>/<feature>.md`
- `<current src>` - the top-level `{{ src_dir }}` directory.
  You read it and never change it.

### telos-idea

- `<destination directory>` - `{{ board_ideas_dir }}/<slug>`
- `<idea file>` - `./{{ board_ideas_dir }}/<slug>/idea.md`
- `<input>` without `/telos-idea` - the message that asked to capture an idea
- `<empty input>` - `<input>` that is empty or names nothing to add, change or try
- `<distinct ideas>` - ideas you can do each one without the other
- `<same topic>` - two ideas are on the same topic when they change the same feature, command or file

### telos-init

- `<north star>` - `{{ spec_dir }}/north_star.md`, the summary of the business conversation
- `<architecture>` - `{{ spec_dir }}/architecture.md`, the agreed architecture and shape of the project
- `<seed idea>` - `{{ board_ideas_dir }}/<slug>/idea.md`, one idea that bootstraps the project

### telos-plan

- `<plan>` - `<task dir>/plan.md`, the execution plan
- `<unit>` - one piece of work that can be built, reviewed or shipped independently.
  Each `<unit>` becomes one subtask.
- `<subtask dir>` - `{{ board_backlog_dir }}/<slug>`, with the `<slug>` of the subtask
- `<raw idea>` - a slug that is only in `{{ board_ideas_dir }}`, or a task without `<description>`
- `<leftover files>` - the files in `<task dir>` other than `idea.md`, `description.md`, `type.md` and `plan.md`.
  They show that the task was revisited and not proposed again.
- `<batch mode>` - the mode when the argument is two or more slugs
- `<batch>` - the tasks of `<batch mode>`, the named slugs
- `<touched files>` - the `src/...` paths that the steps of one subtask `implementation.md` touch

### telos-propose

- `<existing idea>` - an idea in `{{ board_ideas_dir }}/<slug>/idea.md`
- `<revisited task>` - a task in `{{ board_propose_dir }}/<slug>/` that already has `description.md`.
  It was proposed before and came back, for example through `telos revisit`.
- `<fresh description>` - `<input>` that is neither an `<existing idea>` slug nor a `<revisited task>` slug
- `<backlog dir>` - `{{ board_backlog_dir }}/<slug>`
- `<planned task>` - the files in the "Planned task" part of the Output section
- `<small task>` - a task whose plan is one unit
- `<big task>` - a task whose plan splits into two or more units.
  Use the split rule of `telos-plan`: pieces that can be built, reviewed or shipped independently, or more than one project.

### telos-ready

- `<batch mode>` - the mode when the argument is two or more slugs, or `all`.
  `all` is a reserved slug and never a task name.
- `<batch>` - the tasks of `<batch mode>`: the named slugs, or every task in `{{ board_backlog_dir }}` for `all`
- `<touched files>` - the `src/...` paths that the steps of one `implementation.md` touch
- `<later boards>` - `{{ board_ready_dir }}`, `{{ board_inprogress_dir }}`, `{{ board_review_dir }}` and `{{ board_done_dir }}`

### telos-rules

- `<draft>` - the planned changes to `<rules>`, shown as a diff before you write anything

### telos-run

- `<stage>` - `inprogress`, `review` or `rebase`
- `<stage session>` - a session whose first argument is a `<stage>`, with more arguments after it.
  `telos run` or `telos apply` starts it.
- `<launcher>` - a session that is not a `<stage session>`.
  It starts `telos run <slug>`, waits for it and reports what happens next.

### telos-run/references/inprogress

- `<reject>` - `<task dir>/reject.md`, the reason the user rejected the merge of the task into `{{ src_dir }}`

### telos-run/references/rebase

- `<base>` - the second argument, the branch that the task is rebased onto

## Example
```
---
name: telos-idea
description: >-
   Capture an idea for the project into the telos ideas board as {{ board_ideas_dir }}/<slug>/idea.md.
   Use when the user runs `telos idea` or `/telos-idea`, says "capture this idea", "new idea",
   or gives an idea to write down without discussion.
allowed-tools: >-
   Bash(mkdir -p {{ board_ideas_dir }}/*)
   Bash(ls -d {{ board_ideas_dir }}/*)
   Read({{ board_ideas_dir }}/**)
   Edit({{ board_ideas_dir }}/**)
   Write({{ board_ideas_dir }}/**)
---

# Telos Idea

## Definitions
{% import "skills/definitions.md" as d with context -%}
{{ d.slug() }}
- `<destination directory>` - `{{ board_ideas_dir }}/<slug>`
- `<idea file>` - `./{{ board_ideas_dir }}/<slug>/idea.md`
{{ d.input() }}

## Output
Write `<idea file>` in this format:

```markdown
# <short title>

<1-10 sentences>
```

1. Keep the meaning of `<input>`.
2. Keep names, commands and file paths exactly as the user wrote them.
   Later steps use them to find what the user meant.
3. If an idea needs more than 10 sentences, keep the 10 that matter most.
   Short ideas stay quick to read on the board.
4. Write in English, whatever the language of `<input>`.
5. Use active voice.
6. State every condition explicitly.
7. Write one instruction per sentence.
8. Use the same word for the same thing.
9. Do not use idioms, slang or jargon.
10. Keep every sentence to 20 words or fewer.

## Steps

Use only the tools in `allowed-tools`.
Run one command per Bash call. Write files with Write, not shell redirects.

1. If `<input>` is `<empty input>`, ask the user for the idea.
   Wait for the reply.
   Use the reply as `<input>`.
   If the reply is also `<empty input>`, stop.
   Do not write anything in that case.

2. Write `<idea file>` in the Output format.
3. Print the path of every `<idea file>` you created or updated.
   If a command or a write failed, print the path and the error instead.
4. Stop.
   Do not discuss, plan, implement or commit the idea.
   If this conversation started with this skill, tell the user that `/exit` or Ctrl+D returns them to the terminal.
```