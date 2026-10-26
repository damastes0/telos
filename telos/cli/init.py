import subprocess
from ..board import SRC_DIR
from ..telos import Telos
from .common import add_agents, choose_agents, detect_agents


def cmd_init(args):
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
