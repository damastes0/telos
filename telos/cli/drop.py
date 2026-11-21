from ..board import BOARD_DROPPED_DIR, BOARD_PARKED_DIR, Board, all_boards
from ..task import Task
from ..telos import Telos
from .menu import ask_yes
from .common import move_tasks, pick_task, plan_move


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
    board, task = pick_task(
        droppable_boards(telos), args.slug or "", "telos drop <slug>", telos.projects.several_rw
    )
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
