from ..board import BOARD_DROPPED_DIR, BOARD_PARKED_DIR, Board, Task, all_boards
from ..telos import Telos
from .menu import ask_yes, choose_task
from .common import find_task, move_tasks, no_selection, no_such_task, plan_move


def droppable_boards(telos: "Telos") -> list[Board]:
    """Every stage board plus parked: a parked task can be dropped too."""
    return all_boards(telos) + [Board("parked", BOARD_PARKED_DIR)]


def drop_task(telos: "Telos", task: Task, board: Board) -> int:
    """Move a task and every task depending on it, from any board, to board/dropped."""
    boards = droppable_boards(telos)
    moves = plan_move(telos, "drop", task, board, boards, BOARD_DROPPED_DIR)

    if len(moves) > 1:
        print(f"{task.name} has dependents that will be dropped too:")
        for dependent_board, dependent in moves[1:]:
            print(f"  {dependent.name} ({dependent_board.name})")
        if not ask_yes("drop them all? [y/N] "):
            print("nothing dropped")
            return 1

    move_tasks(telos, moves, BOARD_DROPPED_DIR, "dropped")
    return 0


def cmd_drop(args):
    telos = Telos()
    boards = droppable_boards(telos)

    slug = args.slug or ""
    if not slug:
        tasks = [task for board in boards for task in board.tasks()]
        if (slug := choose_task(tasks=tasks, allow_none=True)) is None:
            no_selection("telos drop <slug>")

    found = find_task(boards, slug)
    if found is None:
        no_such_task(slug)
    board, task = found
    return drop_task(telos, task, board)


def add_parser(sub):
    parser = sub.add_parser(
        "drop",
        help="move a task and every task depending on it to board/dropped",
    )
    parser.add_argument(
        "slug",
        nargs="?",
        help="a task slug on any board; omit to pick from a list",
    )
    parser.set_defaults(func=cmd_drop)
