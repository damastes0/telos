import os
import shutil
from ..board import (
    ARCHIVED_FILE,
    BOARD_ARCHIVE_DIR,
    BOARD_PARKED_DIR,
    Board,
    ORIGIN_DIR,
    Task,
    dependents,
)
from ..error import fail
from pathlib import Path
from ..telos import Telos
from .menu import ask_yes, menu_label, menu_order, select_menu
from .common import (
    check_not_in,
    find_task,
    merging_task,
    move_tasks,
    next_hint,
    no_such_task,
    plan_move,
)


def revisit_boards(telos: "Telos") -> list[Board]:
    """Boards a task can be revisited from, in stage order."""
    board = telos.board
    return [board.backlog, board.ready, board.inprogress, board.review, board.done]


def siblings(telos: "Telos", task: Task) -> list[tuple[Board, Task]]:
    """The tasks planned from the same proposal as `task` (itself included),
    followed by the tasks depending on any of them."""
    boards = revisit_boards(telos)
    found = [
        (board, other)
        for board in boards
        for other in board.tasks()
        if other.origin == task.origin
    ]
    found += dependents({other.name for _, other in found}, boards)
    unique = {other.name: (board, other) for board, other in found}
    return list(unique.values())


def confirm_revisit(
    telos: "Telos",
    groups: dict[str, list[tuple[Board, Task]]],
    always_ask: bool,
    verb: str = "revisit",
) -> bool:
    """List the tasks in `groups` (heading -> tasks) and the src clones and
    branches moving them (`verb`: revisit or park) deletes, then ask y/N.
    Without `always_ask`, a lone task with nothing to delete is not asked about."""
    moves = [move for group in groups.values() for move in group]
    clones = [task.src.path for _, task in moves if os.path.isdir(task.src.path)]
    branches = []
    for _, task in moves:
        repo = telos.repo(task.project)
        if repo.exists() and repo.has_branch(task.name):
            branches.append((repo.path, task.name))
    if not always_ask and len(moves) == 1 and not clones and not branches:
        return True

    for heading, group in groups.items():
        if group:
            print(heading)
            for board, task in group:
                print(f"  {task.name} ({board.name})")
    if clones:
        print("clones to delete:")
        for clone in clones:
            print(f"  {clone}")
    if branches:
        print("branches to delete:")
        for path, name in branches:
            print(f"  {name} (in {path})")
    print("their code changes are lost")
    if ask_yes(f"{verb}? [y/N]: "):
        return True
    print("nothing moved")
    return False


def revisit_origin(telos: "Telos", task: Task) -> int:
    """Move every subtask of the proposal `task` was planned from back to
    propose as that one proposal, deleting their src clones and branches."""
    propose = telos.board.propose
    origin = task.origin
    found = siblings(telos, task)
    merged = [(b, t) for b, t in found if t.origin == origin]
    separate = [(b, t) for b, t in found if t.origin != origin]

    in_done = [t.name for b, t in merged if b is telos.board.done]
    if in_done:
        fail(
            f"cannot revisit {task.name}: tasks of {origin} are done: {', '.join(in_done)}",
            f"run telos merge {in_done[0]}",
        )

    names = [origin] + [t.name for _, t in separate]
    check_not_in("revisit", task, names, propose.path)

    merging = merging_task(telos)
    if merging and merging.name in [t.name for _, t in found]:
        fail(
            f"cannot revisit {task.name}: {merging.name} is being merged in "
            f"{merging.project}/",
            'run telos reject "<reason>" first',
        )

    groups = {
        f"tasks to merge into propose/{origin}:": merged,
        "tasks to move to propose on their own:": separate,
    }
    if not confirm_revisit(telos, groups, always_ask=True):
        return 0

    target = os.path.join(propose.path, origin)
    subtasks = os.path.join(target, "subtasks")
    shutil.copytree(
        os.path.join(task.path, ORIGIN_DIR, origin), target, dirs_exist_ok=True
    )
    for _, merged_task in merged:
        shutil.rmtree(os.path.join(merged_task.path, ORIGIN_DIR))
    move_tasks(telos, merged, subtasks, f"propose/{origin}", delete_branches=True)

    shipped = sorted(
        archived.name
        for archived in Board("archive", BOARD_ARCHIVE_DIR).tasks()
        if archived.origin == origin
    )
    if shipped:
        Path(target, ARCHIVED_FILE).write_text("\n".join(shipped) + "\n")

    move_tasks(telos, separate, propose.path, propose.name, delete_branches=True)
    print(next_hint("propose", origin))
    return 0


def revisit_task(telos: "Telos", task: Task, board: Board) -> int:
    """Move a task and every task depending on it back to propose, deleting
    their src clones and branches."""
    if task.origin:
        return revisit_origin(telos, task)

    propose = telos.board.propose
    moves = plan_move(
        telos, "revisit", task, board, revisit_boards(telos), propose.path
    )

    groups = {"tasks to move to propose:": moves}
    if not confirm_revisit(telos, groups, always_ask=False):
        return 0

    move_tasks(telos, moves, propose.path, propose.name, delete_branches=True)
    print(next_hint("propose", task.name))
    return 0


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
                f"{menu_label(t)}  ({'parked' if b is parked else b.name})"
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
