import sys
from pathlib import Path

from ..config_check import ConfigCheck
from ..telos import TEMPLATES_DIR, Telos

RUN_STAGES = ["inprogress", "review", "rebase"]


def cmd_update(args):
    telos = Telos()
    templates = Path(TEMPLATES_DIR, "skills").glob("telos-*")
    skill_names = [path.name.removeprefix("telos-") for path in templates]
    check = ConfigCheck(
        telos.loaded or {},
        telos.settings,
        list(telos.agents),
        skill_names + RUN_STAGES,
    )
    for warning in check.warnings():
        print(warning, file=sys.stderr)
    return telos.update()


def add_parser(sub):
    sub.add_parser("update", help="update telos templates").set_defaults(func=cmd_update)
