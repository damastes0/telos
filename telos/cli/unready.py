from ..board import Task, dependents
from ..error import fail
from ..telos import Telos
from .menu import choose_task
from .common import active_boards, check_not_in, get_task, no_selection


def pop_task(telos: "Telos", task: Task) -> int:
    """Move a todo task and the todo tasks depending on it back to backlog."""
    found = dependents({task.name}, active_boards(telos))

    past_todo = [
        (board, other) for board, other in found if board is not telos.board.todo
    ]
    if past_todo:
        blockers = ", ".join(f"{other.name} ({board.name})" for board, other in past_todo)
        fail(
            f"cannot unready {task.name}: {blockers} depend on it and are past todo",
            f"telos drop {past_todo[0][1].name}",
            why="moving it back would strand tasks that already started",
        )

    backlog = telos.board.backlog
    moves = [other for _, other in found] + [task]
    check_not_in("unready", task, [moved.name for moved in moves], backlog.path)

    for moved in moves:
        backlog.move(moved)
        print(f"{moved.name}: todo -> {backlog.name}")
    return 0


def cmd_unready(args):
    telos = Telos()

    slug = args.slug or ""
    if not slug and (slug := choose_task(telos.board.todo, allow_none=True)) is None:
        no_selection("telos unready <slug>")

    return pop_task(telos, get_task(telos.board.todo, slug))


def add_parser(sub):
    parser = sub.add_parser(
        "unready",
        help="move a todo task and the todo tasks depending on it back to backlog",
    )
    parser.add_argument(
        "slug", nargs="?", help="a todo task slug; omit to pick from a list"
    )
    parser.set_defaults(func=cmd_unready)
