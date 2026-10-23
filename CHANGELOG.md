# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
