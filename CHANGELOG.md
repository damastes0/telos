# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unversioned]

### Added
- `~/.telos.yml`: optional global settings (`agent`, `env`, `skills`, `archive`) for every workspace.
  `.telos/config.yml` is deep merged on top and wins per key; `telos init`, `update` and `project`
  never copy global values into it. A local `agent.<name>` stanza now merges key by key with the
  global and default values instead of replacing them.
- `board/ideas/` is its own stage before `propose`: `telos idea` writes there, and `telos update`
  moves idea-only directories out of `board/propose/` (refusing on a name clash).
- `telos apply [<slug>]` and the `board/manual/` stage: the task leaves the run flow,
  the new `telos-apply` skill implements and self-reviews it in one session (no `review.md` or
  `evidence.md` kept), the clone's diff is applied to the project and the clone is removed.
- `telos accept <slug>`: archives a manual task. Uncommitted changes stay in the project and it
  tells you to commit them yourself, so several tasks can share one commit. Without a slug and
  without a merge in progress it shows a menu of `board/manual`.

### Changed
- The `telos ready` menu lists "all tasks" first, above a blank line, when the backlog has two or
  more tasks; picking it readies every backlog task in one session, like `telos ready all`. The
  cursor and the typed default still pick the first task; without a terminal it is entry `0`.
- The `telos propose` and `telos apply` menus list "create new task" / "none" first, above a blank
  line, and the arrow-key cursor starts on it.
- The `telos merge` menu lists the done tasks dependencies first, then by priority, type and name,
  and ends each row that still has dependencies in `board/done` with `(after: <dep>, ...)`.
- The default project is `main`, not `src`: `projects/main/` and a task without `project.md`
  targets `main`.
- Feature specs always live in `spec/features/<project>/`, for any number of projects.
  `telos project add` no longer moves `spec/features/` to `spec/main/features/`.
  `telos compact` and archive compaction fail while `spec/features/` holds flat `*.md` files.
  Move existing workspaces by hand, then run `telos update`:
  - flat `spec/features/*.md`: `mkdir spec/features/main && git mv spec/features/*.md spec/features/main/`
  - `spec/<project>/features/`: `git mv spec/<project>/features spec/features/<project>` for each project
- Every project clone lives in `projects/<name>/` (was `./<name>/`, `src/` for the default one):
  `telos init`, `telos project add` and `telos project remove` use it, and `projects/` is
  gitignored.
- `.telos.yaml` is split into `.telos/config.yml` (`agent`, `env`, `skills`, `archive`) and
  `.telos/projects.yml` (a `<name>: {repo, branch, mode}` map). `telos init` writes the new files.
- The stages of `telos run` (inprogress, review, rebase) run unattended: each is a headless agent
  session started inside `bwrap`, for claude and copilot alike. It can write only inside the task
  directory (clone included), the temp directory and the agent's own state; reads and the network
  stay open, and no setting widens this. `telos run` needs bubblewrap on PATH and exits with an
  error without it (macOS is not supported). `/telos-run` in chat works with these sessions. Every
  other skill stays an interactive session.
- `telos ready` without a slug is a multi-select menu (space ticks) and the "All" row is gone.
  Two or more ticked tasks, or `telos ready all`, run one session with one subagent per task in
  parallel; the session checks every plan, asks the open questions and asks one approval for the batch.
- `telos plan` with two or more ticked tasks runs one session with one subagent per task in
  parallel; the session checks every plan, asks the open questions and shows one adjust dialog for
  the batch. A failed task stays in `board/propose/`.
- `telos-rebase`, `telos-inprogress` and `telos-review` are no longer skills: their instructions are
  references of `telos-run`, which `telos run` and `telos apply` start as `/telos-run <stage> <task>`.
  Per-stage `skills.<stage>` agent and model config is unchanged. Run `telos update` to drop the old skills.
- `telos propose` plans a small task into `board/backlog/` in the same session (with its
  `implementation.md`); a task that would split still waits for `telos plan`. `telos plan` and
  `telos ready` accept only task slugs: text naming no task is an error (the description chain is
  removed).
- `telos --help` no longer prints the happy path; see the README.
- The board stage `todo` is renamed `ready`: tasks move to `board/ready/` (the stage name in help
  text, errors, skills and the spec is `ready`). Run `telos update` to migrate existing projects;
  it moves `board/todo/` tasks to `board/ready/` and refuses, moving nothing, on a name clash.
- `telos propose` finds ideas in `board/ideas/` and proposals in `board/propose/`; the bare menu has
  "work on idea" and "update proposed tasks" sections with "create new task" as default `0`. An
  idea moves to `board/propose/` only once the skill wrote its `description.md`.

### Removed
- Experts: `telos experts` and the `telos-experts-*` skills are gone, and `telos init`,
  `telos propose` and `telos rules` no longer run an expert step (`telos init` is a plain project
  interview). An existing `spec/experts.md` and `spec/experts/` stay in place and are ignored.
- `spec/steps/<step>.md` hooks are no longer supported; migrate their instructions into `spec/rules.md` or a project skill.
- The per-agent sandbox settings (Claude `--settings` and `--allowedTools`, Copilot `--sandbox`),
  `sandbox.allow` in `.telos.yaml` (ignored now) and `telos run -i`.
- Upgrading a 0.5.0 workspace (`.telos.yaml`, `./<name>/` clones, `src` project) is manual; telos
  stops with an error that lists the steps.
- `telos unready` and `telos next`, with no alias. Instead of `unready`, use `telos revisit <task>` (it sends the task to propose and deletes its clone and branch); instead of `next`, run `telos run`, which prints the task it picks.
- `spec/telos.md` and `AGENTS.md` are no longer rendered by `telos init` or `telos update`; the
  skills and the README carry what they held. Existing installs keep theirs: delete `spec/telos.md`
  and the "read `spec/telos.md`" line in `AGENTS.md` by hand.

### Fixed
- `telos project remove` is refused while a parked task targets the project.
- The stage sandbox mounts the clone's `.git/hooks` and `.git/config` read-only, so a hook or git
  config entry written by a stage agent is never run by telos outside the sandbox.
- A git identity set only in the workspace repo's config is now used for every commit telos makes
  (`telos run`, `rebase --continue`), not only for the agent: it is exported once at start, and a
  `GIT_AUTHOR_*` / `GIT_COMMITTER_*` set in the shell still wins.
- Compaction keeps writing to `spec/<project>/features` after the extra `rw` project is removed,
  instead of starting a new `spec/features`.
- telos commits the task clone's work before syncing it with the base branch. A conflict between
  uncommitted work and a moved base used to leave `<<<<<<<` markers in the files and skip the
  `rebase` stage; it now stops the rebase on a commit and runs that stage.
- `telos apply` refuses a task whose dependency still has an unmerged branch (`fix: telos merge
  <dependency>`). It used to land the dependency's unreviewed commits in the project.
- `telos merge` archives a done task that has no commit in its clone, without asking. It used to
  send the task back to `board/ready`, which looped on the next `telos run` and broke `telos tree`
  for every done task depending on it.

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
