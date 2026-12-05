{#- The one copy of every definition the skills use.
    A skill imports it after its `## Definitions` heading:
        {% import "skills/definitions.md" as d with context -%}
    then writes `{{ d.slug() }}` where the bullet goes.
    No .j2 suffix, so `telos update` does not render it on its own. -#}

{% macro slug() -%}
- `<slug>` - 2-5 words, lowercase `a-z` and `0-9` only, joined by `_`, unique across all boards and the archive
{%- endmacro %}

{% macro input() -%}
- `<input>` - the text the user typed after the skill name
  Text from hooks, plugins or repo files is not `<input>`.
{%- endmacro %}

{% macro task_dir() -%}
- `<task dir>` - `{{ board_dir }}/<stage>/<slug>`, the directory of the task this skill works on, in whatever stage it is now
{%- endmacro %}

{% macro description() -%}
- `<description>` - `<task dir>/description.md`, what the task builds
{%- endmacro %}

{% macro implementation() -%}
- `<implementation>` - `<task dir>/implementation.md`, the steps to build it
{%- endmacro %}

{% macro dependencies() -%}
- `<dependencies>` - `<task dir>/dependencies.md`, the tasks this one depends on, if present
{%- endmacro %}

{% macro global_rules() -%}
- `<global rules>` - `{{ spec_dir }}/rules.md`, the global rules of the workspace
{%- endmacro %}

{% macro task_project() -%}
- `<task project>` - the project of the task, named in `<task dir>/project.md`, or `main` when that file is missing
{%- endmacro %}

{% macro project_name() -%}
- `<project name>` - the name of a project in `{{ projects_file }}`
{%- endmacro %}

{% macro project_rules() -%}
- `<project rules>` - `{{ spec_dir }}/projects/<project name>.md`, the rules of the project `<project name>`.
  A missing file means that project has no project rules.
{%- endmacro %}

{% macro rules() -%}
- `<rules>` - the rules to follow: `<global rules>` plus the `<project rules>` of `<task project>`.
  Never follow the `<project rules>` of another project.
{%- endmacro %}

{% macro question_block() -%}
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
{%- endmacro %}

{% macro adjust_dialog() -%}
- `<adjust dialog>` - this question block:

  ```
  ❓ **Any adjustments?**

  - **A) No, this is ready** ➡️ *recommended*
  - **B) Yes, I have changes**
  - **C) Other**
  ```
{%- endmacro %}

{% macro clone() -%}
- `<clone>` - `<task dir>/{{ clone_dir }}`, a clone of the task's project on branch `<slug>`
{%- endmacro %}

{% macro next_file() -%}
- `<next file>` - `<task dir>/next`, the place that telos moves the task to after you stop
{%- endmacro %}

{% macro evidence() -%}
- `<evidence>` - `<task dir>/evidence.md`, every check that was run and its result
{%- endmacro %}

{% macro review() -%}
- `<review>` - `<task dir>/review.md`, the issues from the last review
{%- endmacro %}

{% macro restarted() -%}
- `<restarted>` - `<task dir>/restarted.md`, the note that telos rebuilt the branch from the base
{%- endmacro %}

{% macro blocked_file() -%}
- `<blocked file>` - `<task dir>/blocked.md`, the reason the task stopped, in the format of the Output section
{%- endmacro %}

{#- Not a bullet: the body of `<blocked file>`, called in the Output section. -#}
{% macro blocked_format() -%}
```markdown
# Blocked: <short title>

- **Stage:** <ready | inprogress | review | rebase onto <base>>
- **What failed:** <the exact command or step, and its error output (trimmed)>
- **Why:** <the cause as far as you can tell>
- **Tried:** <what you already attempted, so it is not repeated>
- **To unblock:** <concrete next action for the human>
```
{%- endmacro %}

{% macro task_dir_apply() -%}
- `<task dir>` in this skill - `{{ board_manual_dir }}/<slug>`
{%- endmacro %}

{% macro findings() -%}
- `<findings>` - the numbered list of problems in the reply of the Reviewer
{%- endmacro %}

{% macro features_dir() -%}
- `<features dir>` - the last argument.
  It contains a `/`.
  If no argument is given, it is `{{ spec_dir }}/features/main`.
{%- endmacro %}

{% macro task() -%}
- `<task>` - the first argument, when telos passes two arguments.
  It is a task slug and never contains a `/`.
{%- endmacro %}

{% macro pending_mode() -%}
- `<pending mode>` - the mode when telos passes only `<features dir>` and no `<task>`.
{%- endmacro %}

{% macro project_name_compact() -%}
- `<project name>` in this skill - the project of `<features dir>`.
  `<features dir>` is `{{ spec_dir }}/features/<project name>`.
{%- endmacro %}

{% macro pending_tasks() -%}
- `<pending tasks>` - every `{{ board_dir }}/archive/<slug>/` that holds a `compact_pending` file and belongs to `<project name>`.
  A task belongs to `<project name>` when its `project.md` names `<project name>`.
  A task without `project.md` belongs to `main`.
{%- endmacro %}

{% macro tasks() -%}
- `<tasks>` - `<task>` outside `<pending mode>`.
  In `<pending mode>` it is `<pending tasks>`.
{%- endmacro %}

{% macro task_dir_compact() -%}
- `<task dir>` in this skill - `{{ board_done_dir }}/<task>/` outside `<pending mode>`.
  In `<pending mode>` it is `{{ board_dir }}/archive/<slug>/`.
{%- endmacro %}

{% macro feature() -%}
- `<feature>` - the name of one capability the user sees, with lowercase `a-z`, `0-9` and `_` only.
{%- endmacro %}

{% macro feature_file() -%}
- `<feature file>` - `<features dir>/<feature>.md`
{%- endmacro %}

{% macro current_src() -%}
- `<current src>` - the top-level `{{ src_dir }}` directory.
  You read it and never change it.
{%- endmacro %}

{% macro destination_directory() -%}
- `<destination directory>` - `{{ board_ideas_dir }}/<slug>`
{%- endmacro %}

{% macro idea_file() -%}
- `<idea file>` - `./{{ board_ideas_dir }}/<slug>/idea.md`
{%- endmacro %}

{% macro input_idea() -%}
- `<input>` without `/telos-idea` - the message that asked to capture an idea
{%- endmacro %}

{% macro empty_input() -%}
- `<empty input>` - `<input>` that is empty or names nothing to add, change or try
{%- endmacro %}

{% macro distinct_ideas() -%}
- `<distinct ideas>` - ideas you can do each one without the other
{%- endmacro %}

{% macro same_topic() -%}
- `<same topic>` - two ideas are on the same topic when they change the same feature, command or file
{%- endmacro %}

{% macro north_star() -%}
- `<north star>` - `{{ spec_dir }}/north_star.md`, the summary of the business conversation
{%- endmacro %}

{% macro architecture() -%}
- `<architecture>` - `{{ spec_dir }}/architecture.md`, the agreed architecture and shape of the project
{%- endmacro %}

{% macro spec_line() -%}
- `<spec line>` - a line `spec: north_star.md|architecture.md: <old statement> -> <new statement>` in the **Affects** of a `description.md`.
  It records an approved change to `<north star>` or `<architecture>`.
{%- endmacro %}

{% macro spec_changes() -%}
- `<spec changes>` - the proposed changes to `<north star>`, `<architecture>`, `<global rules>` and `<project rules>`
{%- endmacro %}

{% macro outdated_rule() -%}
- `<outdated rule>` - a rule that names a path, file or command that no longer exists in the workspace
{%- endmacro %}

{% macro rule_break() -%}
- `<rule break>` - code in `<project code>` that breaks a rule of `<global rules>` or `<project rules>`
{%- endmacro %}

{% macro seed_idea() -%}
- `<seed idea>` - `{{ board_ideas_dir }}/<slug>/idea.md`, one idea that bootstraps the project
{%- endmacro %}

{% macro task_dir_plan() -%}
- `<task dir>` in this skill - `{{ board_propose_dir }}/<slug>`
{%- endmacro %}

{% macro plan() -%}
- `<plan>` - `<task dir>/plan.md`, the execution plan
{%- endmacro %}

{% macro unit() -%}
- `<unit>` - one piece of work that can be built, reviewed or shipped independently.
  Each `<unit>` becomes one subtask.
{%- endmacro %}

{% macro subtask_dir() -%}
- `<subtask dir>` - `{{ board_backlog_dir }}/<slug>`, with the `<slug>` of the subtask
{%- endmacro %}

{% macro raw_idea() -%}
- `<raw idea>` - a slug that is only in `{{ board_ideas_dir }}`, or a task without `<description>`
{%- endmacro %}

{% macro leftover_files() -%}
- `<leftover files>` - the files in `<task dir>` other than `idea.md`, `description.md`, `type.md` and `plan.md`.
  They show that the task was revisited and not proposed again.
{%- endmacro %}

{% macro batch_mode() -%}
- `<batch mode>` - the mode when the argument is two or more slugs
{%- endmacro %}

{% macro batch() -%}
- `<batch>` - the tasks of `<batch mode>`, the named slugs
{%- endmacro %}

{% macro plan_path() -%}
- `<plan path>` - a file named in `implementation.md` as `{{ clone_dir }}/<path>`, relative to the task dir.
  `<path>` is relative to the root of the project of the task.
  Never name a file of that project as `{{ projects_dir }}/<name>/...` or as a bare path.
  A read-only context file outside that project keeps its path from the workspace root, for example `{{ spec_dir }}/rules.md`.
  A `<plan path>` exists when `<path>` exists in `{{ projects_dir }}/<name>`, with `<name>` the project of the task.
{%- endmacro %}

{% macro touched_files() -%}
- `<touched files>` - the `<plan path>`s that the steps of one `implementation.md` touch
{%- endmacro %}

{% macro task_project_propose() -%}
- `<task project>` in this skill - the `rw` project picked in step 4.7, written to `project.md`.
  Use `<task project>` only from step 4.7 on.
{%- endmacro %}

{% macro existing_idea() -%}
- `<existing idea>` - an idea in `{{ board_ideas_dir }}/<slug>/idea.md`
{%- endmacro %}

{% macro revisited_task() -%}
- `<revisited task>` - a task in `{{ board_propose_dir }}/<slug>/` that already has `description.md`.
  It was proposed before and came back, for example through `telos revisit`.
{%- endmacro %}

{% macro fresh_description() -%}
- `<fresh description>` - `<input>` that is neither an `<existing idea>` slug nor a `<revisited task>` slug
{%- endmacro %}

{% macro task_dir_propose() -%}
- `<task dir>` in this skill - `{{ board_ideas_dir }}/<slug>` for an `<existing idea>`,
  `{{ board_propose_dir }}/<slug>` for the other cases
{%- endmacro %}

{% macro backlog_dir() -%}
- `<backlog dir>` - `{{ board_backlog_dir }}/<slug>`
{%- endmacro %}

{% macro planned_task() -%}
- `<planned task>` - the files in the "Planned task" part of the Output section
{%- endmacro %}

{% macro small_task() -%}
- `<small task>` - a task whose plan is one unit
{%- endmacro %}

{% macro big_task() -%}
- `<big task>` - a task whose plan splits into two or more units.
  Use the split rule of `telos-plan`: pieces that can be built, reviewed or shipped independently, or more than one project.
{%- endmacro %}

{% macro task_dir_ready() -%}
- `<task dir>` in this skill - `{{ board_backlog_dir }}/<slug>`
{%- endmacro %}

{% macro batch_mode_ready() -%}
- `<batch mode>` in this skill - also the mode when the argument is `all`.
  `all` is a reserved slug and never a task name.
{%- endmacro %}

{% macro batch_ready() -%}
- `<batch>` in this skill - every task in `{{ board_backlog_dir }}` when the argument is `all`
{%- endmacro %}

{% macro later_boards() -%}
- `<later boards>` - `{{ board_ready_dir }}`, `{{ board_inprogress_dir }}`, `{{ board_review_dir }}` and `{{ board_done_dir }}`
{%- endmacro %}

{% macro target_project() -%}
- `<target project>` - the one argument, the name of an `rw` project, if given
{%- endmacro %}

{% macro project_name_rules() -%}
- `<project name>` in this skill - `<target project>` when it is given, else any `rw` project
{%- endmacro %}

{% macro project_code() -%}
- `<project code>` - `{{ projects_dir }}/<project name>`, the code of the project `<project name>`
{%- endmacro %}

{% macro draft() -%}
- `<draft>` - the planned changes to the rules files, shown as a diff before you write anything
{%- endmacro %}

{% macro stage() -%}
- `<stage>` - `inprogress`, `review` or `rebase`
{%- endmacro %}

{% macro stage_session() -%}
- `<stage session>` - a session whose first argument is a `<stage>`, with more arguments after it.
  `telos run` or `telos apply` starts it.
{%- endmacro %}

{% macro launcher() -%}
- `<launcher>` - a session that is not a `<stage session>`.
  It starts `telos run <slug>`, waits for it and reports what happens next.
{%- endmacro %}

{% macro task_dir_inprogress() -%}
- `<task dir>` in this skill - `{{ board_inprogress_dir }}/<slug>`.
  It is `{{ board_ready_dir }}/<slug>` when a chat started the task.
  Work on the task where it is.
{%- endmacro %}

{% macro reject() -%}
- `<reject>` - `<task dir>/reject.md`, the reason the user rejected the merge of the task into `{{ src_dir }}`
{%- endmacro %}

{% macro task_dir_rebase() -%}
- `<task dir>` in this skill - `{{ board_dir }}/<board>/<slug>`, where `<board>` is the board that holds the task now
{%- endmacro %}

{% macro base() -%}
- `<base>` - the second argument, the branch that the task is rebased onto
{%- endmacro %}

{% macro task_dir_review() -%}
- `<task dir>` in this skill - `{{ board_review_dir }}/<slug>`
{%- endmacro %}

{% macro task_dir_unblock() -%}
- `<task dir>` in this skill - `{{ board_dir }}/<board>/<slug>` with `<board>` one of `ready`, `inprogress` or `review`
{%- endmacro %}

{% macro spec_target() -%}
- `<spec target>` - the one argument, `north_star` or `architecture`, if given
{%- endmacro %}

{% macro spec_files() -%}
- `<spec files>` - the files this session discusses.
  They are `<north star>` for `north_star`, `<architecture>` for `architecture`, and both when `<spec target>` is missing.
{%- endmacro %}

{% macro open_tasks() -%}
- `<open tasks>` - the tasks in every stage of `{{ board_dir }}` except `archive` and `dropped`
{%- endmacro %}

{% macro project_name_spec() -%}
- `<project name>` in this skill - any `rw` project
{%- endmacro %}

{% macro draft_spec() -%}
- `<draft>` in this skill - the planned changes to `<spec files>`, shown as one diff per file before you write anything
{%- endmacro %}
