import argparse
import importlib
import importlib.metadata
import os
import subprocess
import sys
from pathlib import Path
from ..config import CONFIG_PATH, PROJECTS_PATH, TELOS_DIR
from ..error import fail

COMMAND_SECTIONS = {
    "project setup": ["init", "update", "rules", "spec", "project"],
    "task definition": ["idea", "propose", "plan"],
    "manual deployment": ["apply"],
    "automated deployment": ["ready", "run", "unblock", "merge", "accept", "reject"],
    "archiving": ["compact"],
    "tasks management": ["drop", "park", "revisit"],
    "status": ["tree", "status", "blocked"],
}


def format_command_sections(sub):
    helps = {action.dest: action.help for action in sub._choices_actions}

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
    parser.add_argument(
        "--version", action="version", version=f"telos {installed_version()}"
    )
    # the default flat command list is hidden; format_command_sections prints it grouped
    sub = parser.add_subparsers(
        dest="command", required=True, help=argparse.SUPPRESS, prog="telos"
    )

    for names in COMMAND_SECTIONS.values():
        for name in names:
            importlib.import_module(f".{name}", __package__).add_parser(sub)

    parser.description = format_command_sections(sub)
    return parser


def main():
    if sys.platform == "win32":
        fail(
            "telos does not run on native Windows",
            "run `wsl --install`, then install and run telos inside WSL",
        )
    parser = build_parser()
    if len(sys.argv) == 1:
        parser.print_help()
        return 2
    first = sys.argv[1]
    known = [name for names in COMMAND_SECTIONS.values() for name in names]
    if not first.startswith("-") and first not in known:
        print(f"error: unknown command '{first}'", file=sys.stderr)
        print(parser.format_help(), file=sys.stderr)
        print("fix: run telos <command>, one of the commands above", file=sys.stderr)
        return 1
    args = parser.parse_args()
    # the telos 0.5.0 config; the new layout wins when both exist
    old_config = ".telos.yaml"
    if Path(old_config).exists() and not Path(CONFIG_PATH).exists():
        fail(
            f"{os.path.join(os.getcwd(), old_config)} is the telos 0.5.0 layout, no longer supported",
            f"move its keys into {CONFIG_PATH} (agent, env, skills, archive) and "
            f"{PROJECTS_PATH} (<name>: {{repo, branch, mode}}, "
            "default project named main), move clones to projects/<name>/, then run telos update",
        )
    if args.command != "init" and not Path(CONFIG_PATH).exists():
        # board/: made before the config existed, so `init` would redo the interview
        if Path("board").exists():
            hint = f"mkdir -p {TELOS_DIR} && touch {CONFIG_PATH} && telos update"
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
        print(
            "fix: run the command above by hand to see why it failed", file=sys.stderr
        )
        return 1
    except Exception as e:
        if os.environ.get("TELOS_DEBUG") == "1":
            raise
        fail(
            f"unexpected {type(e).__name__}: {e}",
            "rerun with TELOS_DEBUG=1 and report the traceback",
        )
