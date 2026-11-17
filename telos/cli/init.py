import os
import subprocess
from pathlib import Path
from ..board import DEFAULT_PROJECT
from ..config import CONFIG_PATH, LEGACY_CONFIG_PATH, PROJECTS_DIR
from ..error import fail
from ..telos import Telos, ignore_projects_dir
from .common import add_agents, choose_agents, detect_agents


def cmd_init(args):
    # The file existing is the signal, so an empty config refuses too.
    if Path(CONFIG_PATH).exists() or Path(LEGACY_CONFIG_PATH).exists():
        fail("telos is already initialized here", "run `telos update` to refresh it")
    telos = Telos()
    telos.projects[DEFAULT_PROJECT].update(repo=args.repo, branch=args.branch)
    if args.repo:
        clone = os.path.join(PROJECTS_DIR, DEFAULT_PROJECT)
        os.makedirs(PROJECTS_DIR, exist_ok=True)
        subprocess.run(["git", "clone", "-b", args.branch, args.repo, clone], check=True)
    ignore_projects_dir()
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
        help="repo to clone into projects/main",
    )
    parser.add_argument(
        "branch",
        nargs="?",
        help="branch to clone and use as default",
        default="develop",
    )
    parser.set_defaults(func=cmd_init)
