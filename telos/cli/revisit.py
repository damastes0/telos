import os
from ..board import BOARD_ARCHIVE_DIR, BOARD_PARKED_DIR, Board, dependents
from ..task import Task
from ..error import fail
from ..telos import Telos
from .menu import menu_label, menu_order, select_menu
from .common import (
    check_not_in,
    find_task,
    move_tasks,
    next_hint,
    no_such_task,
    revisit_boards,
    revisit_task,
)


def revisit_parked(telos: "Telos", task: Task, parked: Board) -> int:
    """Move a parked task and its parked dependents out of parked: one with a
    description.md to propose, one without (an idea) to ideas."""
    moves = [(parked, task)] + dependents({task.name}, [parked])
    targets = [
        (telos.board.propose, [m for m in moves if m[1].is_proposal]),
        (telos.board.ideas, [m for m in moves if not m[1].is_proposal]),
    ]
    for board, group in targets:
        check_not_in("revisit", task, [t.name for _, t in group], board.path)

    for board, group in targets:
        move_tasks(telos, group, board.path, board.name)
    print(next_hint("propose", task.name))
    return 0


def cmd_revisit(args):
    telos = Telos()
    propose = telos.board.propose
    boards = revisit_boards(telos)
    parked = Board("parked", BOARD_PARKED_DIR)

    slug = args.slug
    if not slug:
        show_project = telos.projects.several_rw
        entries = []
        for board in boards + [parked]:
            entries += [(board, t) for t in menu_order(board.tasks())]
        if not entries:
            print("nothing to revisit")
            return 0
        slug = select_menu(
            [t.name for _, t in entries],
            "Choose a task to revisit",
            allow_none=True,
            labels=[
                f"{menu_label(t, show_project)}  ({'parked' if b is parked else b.name})"
                for b, t in entries
            ],
        )
        if slug is None:
            return 0

    if propose.task(slug):
        print(f"{slug} is already in propose")
        print(next_hint("propose", slug))
        return 0
    if found := find_task(boards, slug):
        board, task = found
        return revisit_task(telos, task, board)
    if task := parked.task(slug):
        return revisit_parked(telos, task, parked)
    if os.path.isdir(os.path.join(BOARD_ARCHIVE_DIR, slug)):
        fail(
            f"task {slug} is archived and cannot be revisited",
            "create a new task with telos idea",
        )
    no_such_task(slug)


def add_parser(sub):
    parser = sub.add_parser(
        "revisit",
        help="move a task (or a parked one) and the tasks depending on it back to propose",
    )
    parser.add_argument(
        "slug", nargs="?", help="a task slug; omit to pick from a list"
    )
    parser.set_defaults(func=cmd_revisit)
