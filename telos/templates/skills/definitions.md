{#- The one copy of every definition shared by skills.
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

{% macro rules() -%}
- `<rules>` - `{{ spec_dir }}/rules.md`, the project rules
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
