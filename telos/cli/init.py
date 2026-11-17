import subprocess
from pathlib import Path
from ..board import SRC_DIR
from ..config import CONFIG_PATH, LEGACY_CONFIG_PATH
from ..error import fail
from ..telos import Telos
from .common import add_agents, choose_agents, detect_agents


def cmd_init(args):
    # The file existing is the signal, so an empty config refuses too.
    if Path(CONFIG_PATH).exists() or Path(LEGACY_CONFIG_PATH).exists():
        fail("telos is already initialized here", "run `telos update` to refresh it")
    telos = Telos()
    telos.projects["src"].update(repo=args.repo, branch=args.branch)
    if args.repo:
        subprocess.run(
            ["git", "clone", "-b", args.branch, args.repo, SRC_DIR], check=True
        )
    chosen, default = choose_agents(detect_agents())
    if default:
        telos.config["agent"]["default"] = default
        add_agents(telos, chosen)
    telos.update()
    telos.save()

    telos.run_skill("telos-init")


def add_parser(sub):
    parser = sub.add_parser("init", help="initialize telos in the current directory")
    parser.add_argument(
        "repo",
        nargs="?",
        default="",
        help="repo to clone into src_dir",
    )
    parser.add_argument(
        "branch",
        nargs="?",
        help="branch to clone and use as default",
        default="develop",
    )
    parser.set_defaults(func=cmd_init)
