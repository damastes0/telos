# Telos

A board-driven workflow for projects run with an AI coding agent (Claude Code).
Tasks move through `board/` stages: ideas → propose → backlog → ready →
inprogress → review → done.

Menus on a terminal use keys: ↑/↓ move, space ticks (`telos plan`, `telos ready`), enter confirms, esc or q cancels; without a terminal they take a typed number.

The happy path: `init → idea → propose → plan → ready → run → merge / accept`.
Every other command is listed under [Use](#use).

## Install

Needs Python 3.11+, Linux or macOS (Windows through WSL; native Windows is refused) and an
agent binary (`claude`) on your `PATH`. `telos run` also needs `bwrap` (bubblewrap) on your
`PATH`, so it works on Linux only; see [Agent sessions](#agent-sessions).

```bash
pip install telos-board
```

From a checkout, run `pip install .`. Check the install with `telos --version`.

Upgrading? See [CHANGELOG.md](CHANGELOG.md) for what changed.

## Use

```bash
telos                             # print help
telos --version                   # print the installed version
telos init [<repo> [<branch>]]    # write config, spec and skills; optionally clone <repo> into projects/main/ and gitignore projects/ (branch defaults to develop); refuses when `.telos/config.yml` already exists, use `telos update` instead
telos update                      # re-render templates
telos idea [<text>]               # capture an idea; no arg: opens $EDITOR for the text (empty text cancels), <text>: used as given
telos propose                     # menu: 0 (default, listed first) opens $EDITOR for the new task's description (empty text cancels); below it, work on an idea (board/ideas) or update a proposed task
telos propose <slug>              # propose an idea (moved to board/propose once it has a description.md) or revisit a proposal
telos propose <text...>           # text: propose a new idea from that description (one word is accepted too); a small task is planned straight into board/backlog with its implementation.md, a task that would split waits for `telos plan`; a needed rule change is shown as a diff and written to `spec/rules.md` or `spec/projects/<project>.md` once you approve, a north star or architecture change is recorded in the task's `description.md` and written when the task is compacted (see `compact`)
telos plan [<slug>]               # plan a proposed task into board/backlog; text that names no task in board/propose fails; no arg: pick one or more from a menu (space ticks); two or more ticked tasks are planned in one session with one subagent per task; rule and spec changes are handled as in `propose`
telos ready [<slug> | all]        # check the plan and dependencies of a backlog task and move it to board/ready; text that names no task in board/backlog fails; no arg: pick one or more from a menu (space ticks); with two or more backlog tasks the menu lists "all tasks" first, above a blank line, which picks every backlog task (the cursor still starts on the first task; typed `0` without a terminal); two or more ticked tasks, or all, are checked in one session with one subagent per task and one approval for the batch
telos drop [<slug>]               # move a task (also a parked one) and every task depending on it to board/dropped ("won't do"), after a y/N prompt
telos park [<slug>]               # move a task and every task depending on it to board/parked ("maybe later"), deleting their src clones and branches (y/N first); gone from tree, plan, run and the stage menus
telos revisit [<slug>]            # move a task (also a parked one: to board/propose, or board/ideas when it has no description.md) and the tasks depending on it back to board/propose, deleting their src clones and branches (y/N first); subtasks of one proposal merge back into it
telos tree                        # show task dependencies across done/manual/review/inprogress/ready/backlog/propose/ideas (propose tasks tagged proposed/revisited); with two or more `rw` projects, tree and menu rows name the task's project, e.g. `slug  [P1 feature api]`
telos status                      # count tasks per stage (and parked) and check every rw project
telos rules                       # agent session on the global rules in spec/rules.md; it may also edit any rw project's spec/projects/<name>.md
telos rules <project>             # agent session on one rw project's rules in spec/projects/<project>.md (created on approval when missing); an unknown or ro project exits 1; agents working a task follow spec/rules.md plus its project's file
telos spec                        # agent session that rethinks spec/north_star.md and spec/architecture.md: one question at a time, architecture statements checked against the rw projects' code, open tasks' `spec:` lines offered for folding in now, files written only from a diff you approve; never touches rules (a needed rule change ends with `next: telos rules`)
telos spec <file>                 # the same session on one file: north_star or architecture (created on approval when missing); any other value exits 1
telos project                     # list projects: name, repo, branch, mode
telos project add <url> [<branch>] [--ro] [--name <name>]   # clone a project into projects/<name>/; --ro pins the branch or tag; --name sets the name and never prompts (exits 1 if taken)
telos project remove <name>       # delete a project's clone and config entry, refused while a task targets it
telos run [-f] [task]           # advance active tasks until all are done; -f retries blocked tasks; task runs only that task until it is done; with nothing active, hints at the next step; a task without `implementation.md` is not worked on, it goes back to propose (or stays, with a `telos revisit` hint, when that needs a confirmation)
/telos-run <task>                 # agent chat: runs `telos run <task>` and reports the next step
telos blocked                     # list active tasks with a blocked.md and how to unblock them
telos unblock [task]              # run an agent session on one blocked task (picked from a list if omitted) to diagnose and fix it, so you can step in; the stage stays
telos merge [<task>]              # start merging a done task's branch into its project (archive it if it has none; a task with no commit has none); no arg: pick from a menu that lists the done tasks dependencies first (then priority, type, name) and ends each row that has unmerged done dependencies with `(after: <dep>, ...)`
telos apply [<slug>]              # take a backlog/ready/inprogress/review task and run it now in board/manual: the agent implements it, the result is applied to the project (dependencies must be done and merged: an unmerged dependency branch is refused, run `telos merge <dependency>` first; a task without `implementation.md` is moved back to propose, run `telos plan` first); changes made during the session are written back into `description.md`; at the end the agent asks "adjustments, or archive?" and archiving is done for you (changes stay uncommitted); or run `telos accept <slug>` later
telos accept [<slug>]             # commit the merge started by `telos merge` and archive the task (by default it is archived with a `compact_pending` marker, to be folded into `spec/features/<project>/` by `telos compact`; see `archive` in `.telos/config.yml`; with `archive.compact_on_accept: true` its requirements are compacted immediately, including the proposed north star, architecture and rules updates); with a slug, or without one when no merge is in progress (it shows a menu of `board/manual`), it archives a manual task: uncommitted changes stay in the project and it tells you to commit them yourself, so several tasks can share one commit
telos compact                     # fold the archived tasks pending (the default, `archive.compact_on_accept: false`) into `spec/features/<project>/`, one skill run per project; it also applies the north star and architecture changes the tasks recorded, and proposes fixes for north star, architecture and rules drift in the areas they touched, shown as a diff and written only after you approve
telos reject [<reason>]           # abort that merge and send the task back to ready; no reason opens $EDITOR
```

Every command except `init` needs a `.telos/config.yml` in the current directory (an empty one is fine) and exits 1 without it; `-h` always works.
Settings (`agent`, `env`, `skills`, `archive`) live in `.telos/config.yml`, the projects in `.telos/projects.yml`.
An optional `~/.telos.yml` holds the same settings for all your workspaces: telos reads it first, then `.telos/config.yml`, deep merged, the local file winning per key.
A key written in the local file shadows the global one, for example the `archive` defaults that `telos init` writes; delete the local key to let the global value apply.
telos never copies global values into `.telos/config.yml`.
Projects are per workspace only: `~/.telos.yml` must not have `project`.

## Task files

A task is a directory `board/<stage>/<slug>`: lowercase, words separated by `_`,
unique across all boards and the archive (`all` is reserved). The name never
changes while the task moves. Next to `description.md` it holds, one value per
file with a trailing newline:

- `type.md` (from propose on): one of `security`, `bug`, `performance`, `test`,
  `refactor`, `feature`, `docs`.
- `priority.md` (from backlog on): `0`, `1`, `2` or `3`; 0 is highest.
- `dependencies.md`: plain slugs of the tasks it depends on, one per line.
- `project.md`: the one project the task changes; missing means `main`.
- `origin/<origin_slug>/`: a copy of the proposal's `description.md`, `type.md`
  and `idea.md` (if it had one), written by `telos plan` into every subtask of a
  plan with two or more subtasks; a re-plan overwrites it.

The archive, agent and per-skill settings in `.telos/config.yml`:

```yaml
archive:
  compact: true   # false: archive without compacting (never writes compact_pending)
  compact_on_accept: false  # true: `telos accept`/`merge` run the compaction agent at once; false: archive and let `telos compact` fold the pending tasks in later
  keep: true      # false: delete the task directory instead of moving it to board/archive
agent:
  default: claude        # agent for skills without an override; claude when omitted
  claude: {model: opus}
  copilot: {model: sonnet, cli: copilot}   # cli: executable, defaults to the agent name
skills:
  compact: {model: sonnet}
  ready: {agent: copilot}
```

A skill's agent is `skills.<name>.agent`, else `agent.default`, else claude. Its
model is `skills.<name>.model`, else `agent.<agent>.model`, else the agent's own default.

## Agent sessions

`telos run` works unattended. Each stage (inprogress, review, rebase) is a
headless agent session (`claude -p`, `copilot -p`) that asks nothing and ends
by itself, then telos moves the task. The rebase that `telos apply` starts
for a task with a clone runs the same way.

Before a task is left in done, telos test-merges its branch (`git merge-tree`, no
working tree change) against every other done task not yet merged into the base.
On a conflict it adds those tasks to the task's `dependencies.md`, appends a note
naming them and the conflicting files to `reject.md`, and moves the task to ready
instead, where it waits for them to be merged.

A stage session can write only inside its task directory (`board/<stage>/<task>`,
with the task's `src` clone in it), the temp directory and the state of the
agent that runs the stage (`~/.claude` and `~/.claude.json` for claude,
`~/.copilot` for copilot). Everything else is
read-only; reads and the network stay open. telos enforces this by starting
the agent inside `bwrap`, so `telos run` needs bubblewrap on PATH
(Debian/Ubuntu: `sudo apt install bubblewrap`) and exits with an error
without it. macOS has no `bwrap`, so `telos run` does not work there.

The clone's `.git/hooks` and `.git/config` are read-only too, because telos
runs git in the clone outside the sandbox after the stage.

Known limits: the agent's state directory holds its global settings, hooks
and skills, and a stage session can write them. The sandbox does not protect
those files. An agent can also still replace the whole `.git` directory of
the clone.

There is no setting that widens the writable paths. A tool that writes
somewhere else (a package cache, a shared virtualenv) fails inside a stage:
point it into the task directory or the temp directory with an `env:` entry
(below), or the task stops with a `blocked.md`.

Every other skill (`propose`, `plan`, `ready`, `apply`, `unblock`, ...) runs
as an interactive agent session in the project root, without these limits:
the agent opens and you end it.

## Environment variables

A task's tests that need an environment variable can get it two ways:
export it in the shell (or `VAR=... telos run x`), or put it under `env:` in
`.telos/config.yml`:

```yaml
env:
  WEBCORE_PATH: ~/src/site-template/src/webcore
```

The shell wins over the config value. `.telos/config.yml` is committed, so prefer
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
