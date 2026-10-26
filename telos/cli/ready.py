from ..error import fail, report
from ..telos import Telos
from .menu import menu_label, menu_order, select_menu
from .common import (
    chain_to_plan,
    check_target,
    get_task,
    run_skill_for_new_tasks,
    settle_steps,
)


def cmd_ready(args):
    telos = Telos()

    if steps := settle_steps(telos, allow_ready=True):
        fail(
            "cannot move a new task to ready: not everything is done, merged and clean",
            "; ".join(steps),
        )

    def run_add(slug):
        backlog = telos.board.backlog
        named = backlog.tasks() if slug == "all" else [get_task(backlog, slug)]
        for task in named:
            if problem := check_target(telos, task, "ready"):
                fail(*problem)
        return telos.run_skill("telos-ready", slug)

    text = " ".join(args.slug or [])
    if text and not telos.board.backlog.task(text):
        stem = text.lower().removesuffix("s")
        near = [
            task.name
            for task in telos.board.backlog.tasks()
            if task.name.lower().removesuffix("s") == stem
        ]
        if len(near) == 1:
            fail(f"no backlog task {text}", f"run telos ready {near[0]}")
        return add_from_description(telos, text)
    if text:
        return run_add(text)

    tasks = menu_order(telos.board.backlog.tasks())
    if not tasks:
        return 0
    options = [task.name for task in tasks]
    labels = [menu_label(task) for task in tasks]
    if len(tasks) > 1:
        options, labels = ["All", *options], ["All", *labels]
    pick = select_menu(options, "Choose a task", labels=labels, allow_none=True)
    if pick is None:
        return 0
    return run_add("all" if pick == "All" else pick)


def add_from_description(telos: "Telos", description: str) -> int:
    """Chain propose, plan and ready for a new task described in words."""
    board = telos.board
    backlogged = chain_to_plan(telos, description)
    if not backlogged:
        return 1

    for slug in backlogged:
        if not board.backlog.task(slug):
            continue  # already moved as a dependency of an earlier task
        if problem := check_target(telos, board.backlog.task(slug), "ready"):
            report(*problem)
            report(f"plan stopped, task left in board/backlog/{slug}", f"telos ready {slug}")
            return 1
        planned = run_skill_for_new_tasks(telos, board.ready, "telos-ready", slug)
        if not planned:
            report(f"plan stopped, task left in board/backlog/{slug}", f"telos ready {slug}")
            return 1
    return 0


def add_parser(sub):
    parser = sub.add_parser(
        "ready", help="write implementation steps for a backlog task and move it to ready"
    )
    parser.add_argument(
        "slug",
        nargs="*",
        help="a backlog task slug, or a task description; omit to pick from a list",
    )
    parser.set_defaults(func=cmd_ready)
