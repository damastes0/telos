# Telos

Let an AI coding agent (Claude Code or Copilot) work through your backlog, without letting it
loose on your system or your branch.

> **Status: 0.1.0, experimental.** Telos is used by its author on their own projects. Expect
> breaking changes between 0.x versions; the [CHANGELOG](CHANGELOG.md) lists a migration line for
> each one. Unattended runs (`telos run`) need Linux or WSL.

## Why telos

### Why it was built

Prompting an agent ad hoc goes wrong in familiar ways: it drifts off scope, forgets what you
decided last session, and hands you changes nobody planned or reviewed. Keeping the work in an
issue tracker instead means copying it into the agent by hand.

Spec-driven tools help, but most of them keep the spec and the plan inside the code repository,
and assume a product lives in one repository. Real products rarely do: a change to one feature
often touches the web app, the backend and the API at once.

Telos puts a task board and a spec, kept in their own git repository, between you and the agent.
It plans work across every repository of your product and lets the agent build it one reviewed
task at a time.

### Why use it

**A guided start, for new and existing projects**

- **Init sets the direction.** `telos init` walks you through the project one question at a
  time. It collects the goals, discusses the architecture, and sets the rules for developing and
  maintaining the project. It writes them to `spec/` and then seeds up to five ideas you can
  turn into your first tasks right away.
- **Not only for green-field projects.** Add telos to a project at any point in its life. During
  init the agent reads the existing code for its stack, structure and conventions, asks you to
  confirm what it found, and records the current state. Then you keep working on the project
  with telos from where it is.
- **Easy to leave.** Telos adds nothing to your project repository: no config, no spec, no board.
  All of it lives outside the project, in the workspace. To stop using telos, stop running it.
  Your repository holds only the code you accepted.

**One board for the whole product**

- **Many projects, one board.** Add every repository of your product with `telos project add`.
  A single proposal can describe a change that spans the web page, the backend and the API.
- **Planning splits work per project.** `telos plan` turns that proposal into one task per
  project, each changing exactly one repository, and orders them so the task that provides an
  API or contract lands first.
- **Read-only reference projects.** Add a repository with `--ro` to give the agent its code as
  context, such as a shared library or another team's service. Telos never changes a read-only
  project, at any stage.

**Planning that stays out of your code**

- **The spec is not in your repository.** The board, the spec and the plans live in the
  workspace, its own git repository. Your project repositories hold only code, and your team
  shares the plans through git as usual.
- **North star, architecture and rules shape every task.** `spec/north_star.md` says what the
  product is for and what it will not do, `spec/architecture.md` how it is built, and
  `spec/rules.md` plus `spec/projects/<name>.md` the rules for all projects or one. Each
  proposal, plan and review is checked against them, and `telos spec` and `telos rules` keep
  them current.
- **Memory that outlasts a session.** Finished tasks are folded into the feature specs in
  `spec/features/<project>/`, so the next task starts from the current, code-verified
  requirements instead of a pile of old task histories.

**Structured tasks, not prompts**

- **Every task is fully described.** Each has a description, a type (`feature`, `bug`,
  `security`, `performance`, `refactor`, `test` or `docs`), a priority from 0 to 3, its target
  project, its dependencies and its implementation steps.
- **A dependency tree between tasks.** Tasks run in dependency order, a task builds on the
  branch of the one it depends on, and `telos tree` shows the whole tree. Dropping, parking or
  revisiting a task carries its dependents with it.
- **Ideas for later.** `telos idea` drops a thought into `board/ideas/` in seconds, without
  discussion. Shape it into a task with `telos propose` when you are ready.
- **Plan, build, review.** You shape and plan a task with the agent first. Then one session
  implements it and a fresh one reviews it.

**Two ways to build**

- **Unattended, in a sandbox.** `telos run` works the queue on its own, each task in its own
  clone and branch, with every agent session locked in a [sandbox](#sandbox).
- **Directly in your repository.** `telos apply` implements and reviews one planned task right in
  your project checkout, with you in the session, and leaves the changes uncommitted. If you do
  not want unattended runs, use telos like any other spec-driven tool and still get the board,
  the plans and the spec.

**You stay in control**

- **You decide what lands.** A task built by `telos run` reaches your branch only when you merge
  and accept it, after reading the final diff.
- **Conflicts surface early.** A finished task that clashes with another unmerged one goes back
  into the queue instead of surprising you at merge time.
- **Just files in git.** No server, no issue tracker, no telemetry. The board is markdown you can
  read, diff and share with your team.
- **Your agent, your models.** Use Claude Code, Copilot or both, and pick the model for each step.

## Install

You need Python 3.11+, git, and `claude` or `copilot` on your `PATH`.

| Platform | Planning and `telos apply` | Unattended `telos run` |
|---|---|---|
| Linux | yes | yes, with bubblewrap |
| Windows through WSL | yes | yes, with bubblewrap |
| macOS | yes, but a rebase during `apply` fails | no |
| Native Windows | no | no |

`telos run`, and a rebase during `telos apply`, need bubblewrap (Debian/Ubuntu:
`sudo apt install bubblewrap`).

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

## How it works

A task is a directory of markdown files that moves through the board stages:

```text
ideas → propose → backlog → ready → inprogress → review → done → archive
                     ↑          ↘ manual (telos apply)  ↘ parked, dropped
                     └──────────────┘ telos ready <task>
```

To hand a task you started with `telos apply` to `telos run`, use `telos ready <task>`. It moves
the task to backlog and then readies it like any other. The uncommitted changes in your project
are left alone and do not reach the task's clone: commit, stash or discard them before
`telos merge`.

The workspace holds everything telos needs; your project repositories hold only code:

```text
workspace/
├── .telos/config.yml       # agents, models, env, archive settings
├── .telos/projects.yml     # the projects and their branches
├── .claude/skills/         # the telos skills, refreshed by `telos update`
├── spec/                   # north star, architecture, rules, feature specs
├── board/<stage>/<task>/   # description.md, implementation.md, review and blocked notes
└── projects/<name>/        # a clone of each project repository
```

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
telos ready [<slug> | all]        # check backlog tasks (or one manual task) and queue them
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

The agent runs there without permission prompts (`--dangerously-skip-permissions` for Claude
Code, `--allow-all` for Copilot), so the sandbox is the only guard.

**Risk:** the sandbox limits writes, not reads or network. An unattended agent can read any file
your user can, such as `~/.ssh` or `~/.aws`, and send it over the network. Run `telos run` as a
user without secrets you cannot afford to expose.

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

## License

MIT, see [LICENSE](LICENSE).
