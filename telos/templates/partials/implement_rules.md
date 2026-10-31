Never start a command with an environment-variable assignment (`VAR=x cmd`,
`env VAR=x cmd`): such commands need approval.
The `env:` entries from `.telos.yaml` are already set in your environment;
run the command bare.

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
