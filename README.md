# Telos

A board-driven workflow for projects run with an AI coding agent (Claude Code).
Tasks move through `board/` stages: ideas → prepare → backlog → todo →
inprogress → review → done.

## Install

Needs Python 3.11+, `jinja2` and `pyyaml`. Put `src/cli/telos` on your `PATH`.

## Use

```bash
telos init [<repo> [<branch>]]   # write config, spec and skills; optionally clone <repo> into src/
telos update                      # re-render templates
telos idea [ls|show|new|suggest] # capture ideas; `suggest` = agent's own telos_* ideas
telos prepare [<slug>]            # sharpen an idea into board/prepare
telos backlog [<slug>]            # plan a prepared task into board/backlog
telos todo [<slug>]               # write implementation steps into board/todo
telos tree                        # show task dependencies across boards
telos plan                        # show the execution order of active tasks
telos next                        # show the next task `telos run` will pick
telos run [-i]                    # advance the next task one stage
```

`telos init` writes `spec/telos.md`, which explains the workflow in full.

## Test

```bash
python src/cli/test_telos.py
```
