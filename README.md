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
telos run [-i]                    # advance active tasks until all are done
```

`telos init` writes `spec/telos.md`, which explains the workflow in full.

## Agent sandbox

`telos run` starts the agent with the environment it was started with, and
its Bash commands run in the Claude Code sandbox configured in
`.claude/settings.json`. To give the agent read and write access to dirs
outside the project, e.g. a virtualenv, list them in `.telos.yaml` and run
`telos update`:

```yaml
sandbox:
  allow:
    - ~/venv
```

Then activate the venv before running, the agent inherits `PATH` and
`VIRTUAL_ENV`:

```bash
source ~/venv/bin/activate
telos run
```

`telos update` rewrites `.claude/settings.json`; anything else, like network
hosts for `pip install`, goes in `.claude/settings.local.json`, which telos
does not touch and Claude Code merges on top:

```json
{
  "sandbox": {
    "network": {
      "allowedDomains": ["pypi.org", "files.pythonhosted.org"]
    }
  }
}
```

## Test

From the repo root:

```bash
python -m unittest discover -s tests
```
