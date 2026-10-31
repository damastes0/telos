from pathlib import Path

from ..board import dependencies_met
from ..error import fail
from ..telos import Telos
from .common import check_target, find_task, no_selection, no_such_task, sync_src
from .menu import ask_yes, choose_task
from .run import rebase_task


def land_clone_work(telos: Telos, task) -> bool:
    """Apply what the task's src clone changed onto its project, then drop
    the clone. False, clone kept, when the project's state blocks the patch."""
    base = telos.base_branch(task.project)
    task.src.commit(task.name)
    diff = task.src.git("diff", f"origin/{base}...HEAD").stdout
    if diff:
        repo = telos.repo(task.project)
        # check first: a failed apply must leave the user's working tree untouched
        if repo.git("apply", "--check", input=diff).returncode:
            print(f"{task.name}: the work does not apply to {task.project}/, clone kept")
            return False
        repo.git("apply", input=diff, check=True)
    task.src.remove()
    print(f"{task.name}: work applied to {task.project}/")
    return True


def cmd_apply(args):
    telos = Telos()
    boards = [
        telos.board.backlog,
        telos.board.ready,
        telos.board.inprogress,
        telos.board.review,
        telos.board.manual,
    ]

    slug = args.slug or ""
    if not slug:
        tasks = [task for board in boards for task in board.tasks()]
        if (slug := choose_task(tasks=tasks, allow_none=True)) is None:
            no_selection("telos apply <slug>")

    found = find_task(boards, slug)
    if found is None:
        no_such_task(slug)
    board, task = found

    if problem := check_target(telos, task, "apply"):
        fail(*problem)
    if not dependencies_met(telos, task):
        fail(
            f"cannot apply {task.name}: its dependencies are not done",
            f"plan it with telos ready, and finish: {', '.join(task.dependencies)}",
        )
    others = [t.name for t in telos.board.manual.tasks() if t.name != task.name]
    if others:
        print(f"already applying: {', '.join(others)}")
        if not ask_yes("apply this one too, stacking the changes? [y/N] "):
            print("nothing applied")
            return 1

    if board is not telos.board.manual:
        task = telos.board.manual.move(task)
        print(f"{task.name}: {board.name} -> manual")

    # work already done in a clone (task came from inprogress/review) moves into the project
    if task.src.exists():
        base = telos.base_branch(task.project)
        if not sync_src(telos, task, base):
            rebase_task(telos, task, base)
            if not task.src.contains(f"origin/{base}"):
                print(f"{task.name}: rebasing onto {base} failed, see {task.blocked_md}")
                return 1
        if not land_clone_work(telos, task):
            return 1

    telos.run_skill("telos-apply", task.name)
    # a manual task stays where it is, whatever the agent wrote
    Path(task.path, "next").unlink(missing_ok=True)
    if task.is_blocked:
        print(f"{task.name}: blocked, see {task.blocked_md}")
        return 1

    print(f"when committed: telos accept {task.name}")
    return 0


def add_parser(sub):
    parser = sub.add_parser(
        "apply",
        help="take a task out of the board flow to work on it now, directly in its project",
    )
    parser.add_argument(
        "slug",
        nargs="?",
        help="a task slug in backlog, ready, inprogress, review or manual; omit to pick from a list",
    )
    parser.set_defaults(func=cmd_apply)
