The work happens in `<task dir>/{{ src_dir }}`, a clone of the task's project
(`project.md`, default `src`; `ro` projects are never edited) already
checked out on branch `<task>`. Make every code change and run every
check there, never in the top-level `{{ src_dir }}`. Do not commit or push:
telos commits and pushes the branch once the task lands in
`{{ board_done_dir }}`. Nothing outside the clone and the task dir is
writable. If a step asks to edit a file generated from `{{ src_dir }}` (e.g.
`{{ spec_dir }}/telos.md`), change only its source in the clone and treat the
step as done; it is regenerated after the merge.

Never move, copy or recreate the task directory yourself — a half-moved
task loses its clone. To move the task, write the target board name
(`inprogress`, `review` or `done`) into `<task dir>/next`, e.g.
`echo review > <task dir>/next`; telos moves it after you stop. No `next` file = the task stays where it is.

{% include "partials/implement_rules.md" %}
