The work happens in `<task dir>/{{ src_dir }}`, a clone of the task's project
(`project.md`, default `src`; `ro` projects are never edited) already
checked out on branch `<task>`. Make every code change and run every
check there, never in the top-level `{{ src_dir }}`. Do not commit or push:
telos commits and pushes the branch once the task lands in
`{{ board_done_dir }}`. Nothing outside the clone and the task dir is
writable. If a step asks to edit a file generated from `{{ src_dir }}` (e.g.
`{{ spec_dir }}/telos.md`), change only its source in the clone and treat the
step as done; it is regenerated after the merge.

Never start a command with an environment-variable assignment (`VAR=x cmd`,
`env VAR=x cmd`): headless runs refuse such commands as "requires approval".
The `env:` entries from `.telos.yaml` are already set in your environment;
run the command bare.

Never move, copy or recreate the task directory yourself — your sandbox
pins protected files inside it, so `mv` fails halfway. To move the task,
write the target board name (`inprogress`, `review` or `done`) into
`<task dir>/next`, e.g. `echo review > <task dir>/next`; telos moves it after
you stop. No `next` file = the task stays where it is.

Progress is the goal. Redoing work costs time, a stuck task costs more: the
task's code is never precious, it can always be rebuilt from `description.md`
and `implementation.md`. Stop only when no way forward is left.

### Blocked

When you have to stop without finishing, write `<task dir>/blocked.md`
(overwrite it if it exists) so a human can pick it up without re-running you.
`implementation.md` is never modified:

```markdown
# Blocked: <short title>

- **Stage:** <inprogress | review | rebase onto <base>>
- **What failed:** <the exact command or step, and its error output (trimmed)>
- **Why:** <the cause as far as you can tell: conflict, missing tool,
  permission denied, unclear requirement, ...>
- **Tried:** <what you already attempted, so it is not repeated>
- **To unblock:** <concrete next action for the human: commands to run,
  a decision to make, a permission or tool to grant>
```

Also print the same summary as your final message.
