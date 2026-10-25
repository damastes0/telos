import argparse
import importlib.metadata
import os
import subprocess
import sys
from pathlib import Path
from ..config import CONFIG_PATH
from ..error import fail
from . import accept, blocked, compact, drop, experts, idea, init, merge, next, plan
from . import project, propose, ready, reject, revisit, rules, run, status, tree
from . import unblock, unready, update


HAPPY_PATH = "init → idea → propose → plan → ready → run → merge / accept"

COMMAND_SECTIONS = {
    "setup": ["init", "update", "experts"],
    "creation": ["idea", "propose", "rules", "plan"],
    "development": ["ready", "unready", "drop", "revisit"],
    "execution": ["run", "unblock"],
    "status": ["tree", "next", "status", "blocked", "project"],
    "finishing": ["merge", "accept", "reject", "compact"],
}


def format_command_sections(sub):
    helps = {action.dest: action.help for action in sub._choices_actions}
    missing = helps.keys() - {
        name for names in COMMAND_SECTIONS.values() for name in names
    }
    assert not missing, f"commands missing from COMMAND_SECTIONS: {missing}"

    lines = []
    for section, names in COMMAND_SECTIONS.items():
        lines.append(section)
        for name in names:
            lines.append(f"    {name:<20}{helps[name]}")
        lines.append("")
    return "\n".join(lines)


def installed_version():
    try:
        return importlib.metadata.version("telos-board")
    except importlib.metadata.PackageNotFoundError:
        # run from a source checkout (tests), not pip-installed
        return "unknown"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="telos",
        usage="telos [-h] <command> ...",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"telos {installed_version()}")
    # the default flat command list is hidden; format_command_sections prints it grouped
    sub = parser.add_subparsers(
        dest="command", required=True, help=argparse.SUPPRESS, prog="telos"
    )

    init.add_parser(sub)
    update.add_parser(sub)
    rules.add_parser(sub)
    experts.add_parser(sub)
    idea.add_parser(sub)

    propose.add_parser(sub)
    plan.add_parser(sub)
    ready.add_parser(sub)
    unready.add_parser(sub)
    drop.add_parser(sub)
    revisit.add_parser(sub)
    tree.add_parser(sub)
    next.add_parser(sub)
    status.add_parser(sub)
    project.add_parser(sub)

    run.add_parser(sub)
    blocked.add_parser(sub)
    unblock.add_parser(sub)
    merge.add_parser(sub)
    accept.add_parser(sub)
    compact.add_parser(sub)
    reject.add_parser(sub)

    parser.description = (
        f"{HAPPY_PATH}\n\nmore:\n{format_command_sections(sub)}"
    )
    return parser


def main():
    if sys.platform == "win32":
        fail(
            "telos does not run on native Windows",
            "run `wsl --install`, then install and run telos inside WSL",
            "the agent sandbox needs Linux or macOS",
        )
    parser = build_parser()
    if len(sys.argv) == 1:
        parser.print_help()
        return 2
    args = parser.parse_args()
    if args.command != "init" and not Path(CONFIG_PATH).exists():
        # board/ or spec/telos.md: made before the config existed, so `init` would redo the interview
        if Path("board").exists() or Path("spec/telos.md").exists():
            hint = f"touch {CONFIG_PATH} && telos update"
        else:
            hint = "telos init"
        fail(f"not a telos project: no {CONFIG_PATH} in {os.getcwd()}", hint)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    except subprocess.CalledProcessError as e:
        cmd = e.cmd if isinstance(e.cmd, str) else " ".join(map(str, e.cmd))
        print(f"error: {cmd} failed (exit {e.returncode})", file=sys.stderr)
        if e.stderr:
            print(e.stderr, end="", file=sys.stderr)
        print("fix: run the command above by hand to see why it failed", file=sys.stderr)
        return 1
    except Exception as e:
        if os.environ.get("TELOS_DEBUG") == "1":
            raise
        fail(
            f"unexpected {type(e).__name__}: {e}",
            "rerun with TELOS_DEBUG=1 and report the traceback",
        )


if __name__ == "__main__":
    sys.exit(main())
