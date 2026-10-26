import os
from ..board import BLOCKED_FILE, BOARD_DIR
from ..error import fail
from .blocked import blocked_tasks
from ..telos import Telos
from .menu import choose_task
from .common import active_boards, find_task, start_branch, sync_src


def cmd_unblock(args):
    telos = Telos()
    name = args.task
    if not name:
        blocked = blocked_tasks(telos)
        if not blocked:
            print("no blocked tasks")
            return 0
        name = choose_task(
            tasks=[task for _, task in blocked],
            prompt="Choose a task to unblock",
            allow_none=True,
        )
        if name is None:
            return 0
    found = find_task(active_boards(telos), name)
    if found is None:
        fail(
            f"task {name} is not in ready, inprogress or review",
            "list the blocked tasks with telos blocked",
        )
    _, task = found
    if not task.is_blocked:
        fail(
            f"task {task.name} is not blocked: it has no {BLOCKED_FILE}",
            "list the blocked tasks with telos blocked",
        )

    base = start_branch(telos, task) or telos.base_branch(task.project)
    # a rebase left in progress is the agent's to diagnose
    sync_src(telos, task, base)

    telos.run_skill(
        "telos-unblock",
        task.name,
        allowed_dirs=[os.path.join(BOARD_DIR, "*", task.name)],
    )
    return 0


def add_parser(sub):
    parser = sub.add_parser(
        "unblock",
        help="run an interactive agent session on one blocked task to diagnose and fix it",
    )
    parser.add_argument(
        "task",
        nargs="?",
        help="a blocked task in ready, inprogress or review; omit to pick from a list",
    )
    parser.set_defaults(func=cmd_unblock)
