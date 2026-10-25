# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

## [0.4.0] - 2026-10-23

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
