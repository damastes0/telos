# Telos

Let an AI coding agent (Claude Code or Copilot) work through your backlog, without letting it
loose on your system or your branch.

## Why telos

Prompting an agent ad hoc goes wrong in familiar ways: it drifts off scope, forgets what you
decided last session, and hands you changes nobody planned or reviewed. Telos puts a task board,
kept in git, between you and the agent.

- **Sandboxed unattended runs.** `telos run` locks each agent session in a
  [sandbox](#sandbox), so it cannot change files all over your system while you are away.
- **You decide what lands.** `telos run` builds each task in its own clone, on its own branch.
  It reaches your branch only when you merge and accept it.
- **Plan, build, review.** You shape and plan a task with the agent first. Then one session
  implements it and a fresh one reviews it.
- **Conflicts surface early.** A finished task that clashes with another unmerged one goes back
  into the queue instead of surprising you at merge time.
- **Memory that outlasts a session.** Your goals, architecture, rules and feature specs live in
  `spec/`, and finished tasks are folded back into them.
- **Just files in git.** No server, no issue tracker, no telemetry. The board is markdown you can
  read, diff and share with your team.
- **Your agent, your models.** Use Claude Code, Copilot or both, and pick the model for each step.

## Install

You need Python 3.11+, git, and `claude` or `copilot` on your `PATH`. Telos runs on Linux, macOS
and Windows through WSL. `telos run`, and a rebase during `telos apply`, also need bubblewrap, so
they do not work on macOS (Debian/Ubuntu: `sudo apt install bubblewrap`).

From a checkout of this repository:

```bash
pip install .     # or: pipx install .
telos --version
```

## Quick start

Run telos in a new directory, your *workspace*. Your code is cloned into `projects/main/`.

```bash
telos init <repo> [<branch>]      # set up the workspace; the branch defaults to develop
telos idea "add a dark mode"      # capture an idea
telos propose                     # sharpen it into a task description
telos plan                        # turn it into steps (small tasks are planned by propose)
telos ready                       # check the plan and queue it
telos run                         # the agent builds and reviews it, unattended
telos merge                       # start the merge and read the diff
telos accept                      # commit it, or: telos reject "<reason>"
```

Urgent task? `telos apply` builds a planned task right away, with you in the session.

## Commands

Run them from the workspace. Leave out a task name or text, and most commands open a menu or your
`$EDITOR`. `telos <command> -h` shows help.

```bash
# set up
telos init [<repo> [<branch>]]    # create config, spec and skills; optionally clone <repo>
telos update                      # refresh the skills, for example after upgrading telos
telos project                     # list projects
telos project add <url> [<branch>] [--ro] [--name <name>]   # add a repo; --ro: read-only
telos project remove <name>       # delete a project's clone and config entry
telos rules [<project>]           # discuss and edit the global or per-project rules
telos spec [north_star|architecture]   # rethink the goals and the architecture

# define tasks
telos idea [<text>]               # capture an idea
telos propose [<slug> | <text>]   # describe a task; small ones are planned right away
telos plan [<slug>]               # plan proposed tasks into the backlog, splitting big ones

# build and ship
telos ready [<slug> | all]        # check backlog tasks and queue them
telos run [-f] [<task>]           # work the queue unattended; -f retries blocked tasks
/telos-run <task>                 # the same for one task, from the agent chat
telos blocked                     # list blocked tasks and how to unblock them
telos unblock [<task>]            # fix a blocked task together with the agent
telos merge [<task>]              # start merging a finished task
telos accept [<slug>]             # commit the merge, or archive an applied task
telos reject [<reason>]           # abort the merge and send the task back to ready
telos apply [<slug>]              # build a planned task now; changes stay uncommitted
telos compact                     # fold finished tasks into the feature specs

# manage and inspect
telos tree                        # show tasks and their dependencies
telos status                      # count tasks per stage and check the projects
telos drop [<slug>]               # won't do: drop a task and its dependents, with their clones
telos park [<slug>]               # maybe later: shelve it and its dependents, deleting their code
telos revisit [<slug>]            # rethink: send it and its dependents back, deleting their code
telos                             # print help
telos --version                   # print the installed version
```

A task's code is its clone and branch. `park` and `revisit` ask before they delete any. `drop`
asks only when other tasks depend on the one you drop. In menus, use ↑/↓, space to tick, enter to
confirm and esc to cancel.

## Sandbox

Each unattended session, started by `telos run` or by `telos apply` when it has to rebase a task,
can **write** only to:

- its task directory, including the task's clone of your code,
- the temp directory,
- the agent's own state (`~/.claude` and `~/.claude.json`, or `~/.copilot`).

Everything else is read-only, and so are the git hooks and git config of the task's clone, because
telos runs git there outside the sandbox. Reading files and using the network are not restricted.

Known limits: the sandbox does not protect the agent's global settings, hooks and skills, which
live in its writable state. An agent could also get around the read-only git hooks and config by
replacing the clone's whole `.git` directory.

If a tool needs to write elsewhere, such as a package cache, point it into the temp directory with
an `env:` entry, or the task stops as blocked.

All other sessions, such as `propose`, `plan` or the build in `apply`, are interactive and not
sandboxed.

## Configuration

Settings live in `.telos/config.yml`. Put the ones you want in every workspace in `~/.telos.yml`.
A key in the workspace file wins over the global one. `telos init` writes the `archive` defaults
into the workspace file, so delete a key there to let your global value apply.

```yaml
agent:
  default: claude             # or copilot
  claude: {model: opus}
skills:
  ready: {agent: copilot}     # another agent or model for one step
  compact: {model: sonnet}
env:                          # for your tests and tools; a shell export wins
  CACHE_DIR: /tmp/cache
archive:
  compact: true               # fold finished tasks into the feature specs
  compact_on_accept: false    # true: do it at once instead of on `telos compact`
  keep: true                  # false: delete finished task directories
```

## Develop

```bash
python -m unittest discover -s tests
```

See [CHANGELOG.md](CHANGELOG.md) for what each release contains.
