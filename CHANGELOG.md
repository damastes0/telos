# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-18

### Added

- Telos is released under the MIT license.

#### Board
- Tasks move through the `board/` stages ideas, propose, backlog, ready, inprogress, review and
  done; `board/manual/` holds tasks worked by hand, outside that flow. Dropped, parked and
  finished tasks are kept in `board/dropped/`, `board/parked/` and `board/archive/`.
- Each task has a type, a priority, dependencies and one target project.

#### Commands
- Project setup: `telos init`, `telos update`, `telos rules`, `telos spec` and `telos project`
  (list, `add`, `remove`).
- Task definition: `telos idea`, `telos propose` (small tasks go straight into the backlog) and
  `telos plan` (splits a proposal into subtasks); `telos plan` can work several tasks at once.
- One task by hand: `telos apply` implements and reviews it in an interactive session,
  directly in its project, and leaves the changes for you to commit.
- The task pipeline: `telos ready`, `telos run`, `telos unblock`, `telos merge`,
  `telos accept` and `telos reject`.
- `telos run` works active tasks until they are done, each in its own clone on its own branch;
  a done task that conflicts with another unmerged one goes back to ready.
- Archiving: `telos compact` folds finished tasks into the feature specs in
  `spec/features/<project>/`.
- Task management: `telos drop`, `telos park` and `telos revisit`.
- Status: `telos tree`, `telos status`, `telos blocked` and `telos --version`.

#### Agents
- Claude Code and Copilot are both supported, with the agent and model configurable per skill.
- Skills: `telos-init`, `telos-idea`, `telos-propose`, `telos-plan`, `telos-ready`,
  `telos-run`, `telos-apply`, `telos-unblock`, `telos-rules`, `telos-spec` and `telos-compact`.
  `/telos-run <task>` runs a task from the agent chat.
- `telos run` stages are headless sessions in a `bwrap` sandbox: they can write only inside the
  task directory, the temp directory and the agent's own state, and the clone's git hooks and
  config stay read-only. A rebase during `telos apply` runs in the same sandbox. Both need
  bubblewrap, so they work on Linux (including WSL) only.

#### Configuration
- `.telos/config.yml` holds the `agent`, `env`, `skills` and `archive` settings,
  `.telos/projects.yml` the projects; `~/.telos.yml` holds global settings that the workspace
  file overrides per key.
- Several projects per workspace, each cloned into `projects/<name>/`, writable or read-only
  (`--ro`).
- The spec lives in `spec/`: north star, architecture, global rules, per-project rules and
  feature specs.

#### Platforms and errors
- Linux, macOS and Windows through WSL; native Windows is refused.
- Every failure prints an `error:` line, an optional `why:` line and a `fix:` line to stderr and
  exits 1; usage errors, Ctrl-C and a declined confirmation keep their plain message.
