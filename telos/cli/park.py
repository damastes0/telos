from ..board import BOARD_PARKED_DIR, Board, Task, all_boards
from ..telos import Telos
from .common import (
    confirm_revisit,
    find_task,
    move_tasks,
    no_selection,
    no_such_task,
    plan_move,
)
from .menu import choose_task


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
    boards = all_boards(telos)

    slug = args.slug or ""
    if not slug:
        tasks = [task for board in boards for task in board.tasks()]
        if (slug := choose_task(tasks=tasks, allow_none=True)) is None:
            no_selection("telos park <slug>")

    found = find_task(boards, slug)
    if found is None:
        no_such_task(slug)
    board, task = found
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
