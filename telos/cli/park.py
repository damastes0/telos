from ..board import BOARD_PARKED_DIR, Board, all_boards
from ..task import Task
from ..telos import Telos
from .common import confirm_revisit, move_tasks, pick_task, plan_move


def park_task(telos: "Telos", task: Task, board: Board) -> int:
    """Move a task and every task depending on it, from any stage board, to
    board/parked, deleting their src clones and branches."""
    moves = plan_move(telos, "park", task, board, all_boards(telos), BOARD_PARKED_DIR)

    groups = {"tasks to park:": moves}
    if not confirm_revisit(telos, groups, always_ask=False, verb="park"):
        return 1

    move_tasks(telos, moves, BOARD_PARKED_DIR, "parked", delete_branches=True)
    return 0


def cmd_park(args):
    telos = Telos()
    board, task = pick_task(
        all_boards(telos), args.slug or "", "telos park <slug>", telos.projects.several_rw
    )
    return park_task(telos, task, board)


def add_parser(sub):
    parser = sub.add_parser(
        "park",
        help="move a task and every task depending on it to board/parked, to revisit later",
    )
    parser.add_argument(
        "slug",
        nargs="?",
        help="a task slug on any stage board; omit to pick from a list",
    )
    parser.set_defaults(func=cmd_park)
