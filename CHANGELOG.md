# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unversioned]

### Added
- `~/.telos.yml`: global settings for every workspace; `.telos/config.yml` overrides them per key.
- `board/ideas/` stage before `propose`; `telos idea` writes there.
- `telos apply` and `board/manual/`: implement and self-review a task in one session, then apply
  its diff to the project.
- `telos accept <slug>` archives a manual task and leaves its changes for you to commit.
- `telos spec [north_star|architecture]` and the `telos-spec` skill: rethink the north star and
  architecture one question at a time, checked against the code, written only from an approved diff.

### Changed
- `.telos.yaml` is split into `.telos/config.yml` and `.telos/projects.yml`.
- Project clones live in `projects/<name>/`; the default project is `main`, not `src`.
- Feature specs always live in `spec/features/<project>/`. Move existing ones by hand, then run
  `telos update`.
- The `todo` stage is renamed `ready`; `telos update` migrates existing boards.
- `telos run` stages run as headless agent sessions in a `bwrap` sandbox; bubblewrap is required
  (macOS is not supported).
- `telos-rebase`, `telos-inprogress` and `telos-review` are now part of the `telos-run` skill.
- `telos propose` plans small tasks straight into the backlog; `telos plan` and `telos ready`
  accept only task slugs.
- `telos plan` and `telos ready` can work several tasks in one session, one subagent per task.
- Menus: "create new task" / "none" / "all tasks" come first; `telos ready` is a multi-select;
  `telos merge` lists tasks in dependency order.
- `telos --help` no longer prints the happy path.

### Removed
- Experts (`telos experts`, `telos-experts-*` skills and the expert steps).
- `spec/steps/<step>.md` hooks; move them into `spec/rules.md` or a project skill.
- Per-agent sandbox settings, `sandbox.allow` and `telos run -i`.
- `telos unready` (use `telos revisit`) and `telos next` (use `telos run`).
- `spec/telos.md` and `AGENTS.md` are no longer rendered.
- Automatic upgrade of 0.5.0 workspaces; telos lists the manual steps.

### Fixed
- `telos project remove` is refused while a parked task targets the project.
- The stage sandbox keeps the clone's git hooks and config read-only.
- A git identity set in the workspace repo is used for every commit telos makes.
- Uncommitted work is committed before syncing with the base branch, so conflicts go to `rebase`
  instead of leaving markers in files.
- `telos apply` refuses a task whose dependency is not merged yet.
- `telos merge` archives a done task with no commits instead of sending it back to `ready`.

## [0.5.0]

### Added
- Native Windows is refused with a clear message; Linux, macOS and Windows through WSL are
  the supported platforms.

### Changed
- Every error is an `error:` line, an optional `why:` line and a `fix:` line on stderr, exit 1.
  Scripts that read errors from stdout now see them on stderr.
- A failed git command exits 1 instead of git's exit code.
- `telos add <description>` stops with `error: plan stopped, task left in board/backlog/<slug>`
  and `fix: telos add <slug>` instead of `stopped:` / `next:`.
- `telos add` is now `telos ready`, `telos done` is `telos merge` and `telos pop` is
  `telos unready`; the skill `telos-add` is `telos-ready`, and its step file is
  `spec/steps/ready.md`.
- `telos --help` leads with the happy path, then lists the other commands under "more".

### Removed
- The commands `telos add`, `telos done` and `telos pop`, and the config key `skills.add`
  (no alias, no fallback). To migrate: rename `skills.add` to `skills.ready` in `.telos.yaml`
  and `spec/steps/add.md` to `spec/steps/ready.md`, then run `telos update`.

## [0.4.0]

### Added
- `telos` is a pip package, `telos-board`; the templates ship as package data.
- `telos --version`.

### Changed
- Install with `pip install telos-board` instead of symlinking `telos/cli/telos` onto `PATH`.
  To migrate: install the package, remove the old `telos` symlink from your `PATH`
  (for example `rm ~/.local/bin/telos`), then run `telos update` in each workspace.
  Workspace files and `.telos.yaml` are unchanged.

### Removed
- The extensionless script `telos/cli/telos` (now the module `telos/cli.py`).

## [0.3.0]

### Added
- `telos experts` command group: `list` and `fire` (no agent involved), `hire`, `hr`
  (a keep / fire / promote / demote verdict per expert) and `speak` (talk to one expert and
  optionally save an idea or approved edits).
- `telos rules` (and `/telos-rules`): discuss and maintain the project rules.
- `telos compact`: fold every pending archived task into the feature docs, one skill run per project.
- `telos status` shows how many tasks are archived and how many await compaction.
- `telos tree` tags every proposal with `(idea)`, `(proposed)` or `(revisited)`.
- `telos init` writes structured expert persona files, and seeds up to 5 ideas in `board/propose/`.
- The propose skill runs a gap pass and writes an `## Affects` section for changes to existing behaviour.

### Changed
- `telos init` is a BA-led interview that asks one question at a time, after a short intro.
- `archive.compact_on_accept` defaults to `false`: `telos accept` and `telos done` archive
  the task right away and tell you to run `telos compact`.
- Every command except `init` refuses to run outside a telos project, with
  `not a telos project: no .telos.yaml in <cwd>; run telos init to create one`.
- Skill templates moved out of a `.claude` directory, so task agents can edit them without a prompt.

### Removed
- `telos expert`, replaced by `telos experts`.

## [0.2.0]

### Added
- `telos project` command and per-project config: tasks target one project, projects have
  their own feature specs, dependencies can cross projects, and planning can split a proposal
  across projects. `telos project add --name <name>` never prompts.
- Multiple agents: configure several agents and assign one per skill.
- `env:` section in `.telos.yaml`: its variables are set for every agent run (a shell export still wins).
- `telos tree` marks blocked tasks with `(blocked)`.
- `telos add` stacks tasks that change the same file, and `telos run` catches merge conflicts
  before a task reaches done.
- Free-text input (`telos propose` with no argument) goes through the agent session and your editor.
- Skill questions use a highlighted `❓` menu with lettered options and one `➡️ *recommended*` choice.

### Changed
- `telos run` takes one task to done before starting the next.
- Task runs are sandboxed: writes outside the task dir, `$TMPDIR` and `sandbox.allow` dirs fail.
- Review reads the test evidence in `evidence.md` instead of running tests.
- Skills use file tools and single shell commands, so common board operations need no permission prompt.
- `telos propose` and `telos plan` write first and ask afterwards, and next hints show alternatives.
- `telos add <name>` stops and suggests the match when `<name>` nearly matches a backlog task;
  it proceeds when the only unmerged branch belongs to a todo task; the menu drops "All" with one task.
- `.telos.yaml` keeps its comments and key order when telos rewrites it.
- `agent.model` is the default model for skills without their own `skills.<name>.model`.
- Task names in menus, lists and trees are the exact slug.
- The inner `src/` directory is now `telos/`.

### Fixed
- Duplicate keys in `.telos.yaml` are rejected with the line number.
- A revisited proposal is no longer confused by hidden entries in its directory.

## [0.1.0]

First release.

- Board-driven workflow: propose → backlog → todo → inprogress → review → done.
- `telos init`, `telos update`, `telos idea`, `telos propose`, `telos plan`, `telos add`.
- `telos run` advances active tasks, each in its own clone of `src` on its own branch.
- `telos tree`, `telos next`, `telos status`, `telos blocked` and `telos unblock`.
- `telos drop`, `telos pop` and `telos revisit` move tasks back or out of the way.
- `telos done`, `telos accept` and `telos reject` merge a finished task, with its requirements
  compacted into `spec/features/`.
- Per-step customisation through `spec/steps/<step>.md`.
