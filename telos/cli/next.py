from ..telos import Telos
from ..board import build_plan


def cmd_next(args):
    if not (plan := build_plan(Telos())):
        print("no tasks available for execution")
    else:
        next_board, next_task = plan[0]
        print(f"{next_board.name}: {next_task.name}")
    return 0


def add_parser(sub):
    parser = sub.add_parser("next", help="show the next task to run")
    parser.set_defaults(func=cmd_next)
