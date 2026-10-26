# Telos

A board-driven workflow for projects run with an AI coding agent (Claude Code).
Tasks move through `board/` stages: ideas → propose → backlog → todo →
inprogress → review → done.

The happy path: `init → idea → propose → plan → ready → run → merge / accept`.
Every other command is listed under [Use](#use).

## Install

Needs Python 3.11+, Linux or macOS (Windows through WSL; native Windows is refused) and an
agent binary (`claude`) on your `PATH`:

```bash
pip install telos-board
```

From a checkout, run `pip install .`. Check the install with `telos --version`.

Upgrading? See [CHANGELOG.md](CHANGELOG.md) for what changed.

## Use

```bash
telos                             # print help
telos --version                   # print the installed version
telos init [<repo> [<branch>]]    # write config, spec and skills; optionally clone <repo> into src/ (branch defaults to develop)
telos update                      # re-render templates
telos experts [hire|fire|hr]      # list project experts, or hire, fire or review them
telos experts speak [<expert>]    # talk to one expert; no arg: pick from a menu
telos idea [<text>]               # capture an idea; no arg: interactive, <text>: non-interactive
telos idea ls                     # list raw ideas (board/ideas)
telos idea show [<slug>]          # print an idea; no slug: pick from a menu
telos idea suggest                # let the agent propose its own telos_* ideas
telos propose                     # menu: work on an idea (board/ideas) or update a proposed task, 0 (default) creates a new task
telos propose <slug>              # propose an idea (moved to board/propose once it has a description.md) or revisit a proposal
telos propose <text...>           # text: propose a new idea from that description (one word is accepted too)
telos plan [<slug>|<text...>]     # plan a proposed task into board/backlog; two or more words: propose it first; one word that names no task fails; no arg: pick from a menu
telos ready [<slug>|<text...>]    # write implementation steps into board/todo; two or more words: propose and plan it first; one word that names no task fails; no arg: pick from a menu, "All" (offered only with two or more backlog tasks) promotes every backlog task one by one
telos unready [<slug>]            # move a todo task and the todo tasks depending on it back to board/backlog; refused while a dependent is in inprogress/review
telos drop [<slug>]               # move a task and every task depending on it to board/dropped, after a y/N prompt
telos revisit [<slug>]            # move a task and the tasks depending on it back to board/propose, deleting their src clones and branches (y/N first); subtasks of one proposal merge back into it
telos tree                        # show task dependencies across done/review/inprogress/todo/backlog/propose/ideas (propose tasks tagged proposed/revisited)
telos next                        # show the next task `telos run` will pick
telos status                      # count tasks per stage and check every rw project
telos project                     # list projects: name, repo, branch, mode
telos project add <url> [<branch>] [--ro] [--name <name>]   # clone a project into ./<name>/; --ro pins the branch or tag; --name sets the name and never prompts (exits 1 if taken)
telos project remove <name>       # delete a project's clone and config entry, refused while a task targets it
telos run [-i] [-f] [task]        # advance active tasks until all are done; -i runs the agent interactively; -f retries blocked tasks; task runs only that task until it is done; with nothing active, hints at the next step
/telos-run <task>                 # agent chat: runs `telos run <task>` and reports the next step
telos blocked                     # list active tasks with a blocked.md and how to unblock them
telos unblock [task]              # run an interactive agent session on one blocked task (picked from a list if omitted) to diagnose and fix it, so you can step in; the stage stays
telos merge [<task>]              # start merging a done task's branch into src (archive it if it has none)
telos accept                      # commit the merge started by `telos merge` and archive the task (by default it is archived with a `compact_pending` marker, to be folded into `spec/features/` by `telos compact`; see `archive` in `.telos.yaml`; with `archive.compact_on_accept: true` its requirements are compacted immediately)
telos compact                     # fold the archived tasks pending (the default, `archive.compact_on_accept: false`) into `spec/features/`, one skill run per project
telos reject [<reason>]           # abort that merge and send the task back to todo; no reason opens $EDITOR
```

Every command except `init` needs a `.telos.yaml` in the current directory (an empty one is fine) and exits 1 without it; `-h` always works.

`telos init` writes `spec/telos.md`, which explains the workflow in full.

## Customizing steps

A project can add instructions to a step by creating `spec/steps/<step>.md`.
The file is optional and applied *after* the built-in instructions: it adds to
them, never replaces or skips them.

| File                            | Applies to                                   |
|---------------------------------|----------------------------------------------|
| `spec/steps/idea.md`            | `telos idea`                                 |
| `spec/steps/propose.md`         | `telos propose`                              |
| `spec/steps/plan.md`            | `telos plan`                                 |
| `spec/steps/ready.md`           | `telos ready`                                |
| `spec/steps/run.md`             | every `telos run` stage                      |
| `spec/steps/run_todo.md`        | `telos run` on a todo task (→ inprogress)    |
| `spec/steps/run_inprogress.md`  | `telos run` on an inprogress task (→ review) |
| `spec/steps/run_review.md`      | `telos run` on a review task (→ done / back) |

For `telos run`, `run.md` is applied first, then the stage-specific file.

## Agent sandbox

A non-interactive `telos run` agent has network access and can run any
command and read anywhere, but its Bash commands can write only in the task
dir, `$TMPDIR` and the dirs listed under `sandbox.allow` in `.telos.yaml`,
e.g. a virtualenv:

```yaml
sandbox:
  allow:
    - ~/venv
```

Activate the venv before running, the agent inherits `PATH` and
`VIRTUAL_ENV`:

```bash
source ~/venv/bin/activate
telos run
```

Interactive sessions are not sandboxed. `telos update` merges a fixed
board/spec allowlist into `permissions.allow` of `.claude/settings.json`: it
adds only missing entries, and leaves a file with invalid JSON untouched with a
warning.

## Environment variables

A task's tests that need an environment variable can get it two ways:
export it in the shell (or `VAR=... telos run x`), or put it under `env:` in
`.telos.yaml`:

```yaml
env:
  WEBCORE_PATH: ~/src/site-template/src/webcore
```

The shell wins over the config value. `.telos.yaml` is committed, so prefer
`~/` paths over absolute home paths.

## Errors

Every failure prints to stderr an `error:` line naming the file, task or key, an
optional `why:` line and a last `fix:` line with the command or edit that
recovers, then exits 1:

```
error: task nope does not exist
fix: list the tasks with telos tree
```

Usage errors, Ctrl-C and answering no to a confirmation (`nothing removed`,
`nothing dropped`, `reject cancelled`) keep their plain message.
`TELOS_DEBUG=1 telos ...` re-raises unexpected errors with the full traceback.

## Test

From the repo root:

```bash
python -m unittest discover -s tests
```
