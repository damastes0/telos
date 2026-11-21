from pathlib import Path
from typing import NoReturn

from ..board import dependencies_met
from ..error import fail
from ..telos import Telos
from .common import (
    archive_task,
    check_target,
    find_task,
    no_selection,
    no_such_task,
    rebase_task,
    revisit_boards,
    revisit_task,
    start_branch,
    sync_src,
)
from .menu import apply_menu, ask_yes


def land_clone_work(telos: Telos, task) -> bool:
    """Apply what the task's src clone changed onto its project, then drop
    the clone. False, clone kept, when the project's state blocks the patch."""
    base = telos.base_branch(task.project)
    task.src.commit(task.name)
    diff = task.src.git("diff", "--binary", f"origin/{base}...HEAD").stdout
    repo = telos.repo(task.project)
    if diff:
        # check first: a failed apply must leave the user's working tree untouched
        if repo.git("apply", "--check", input=diff).returncode:
            print(f"{task.name}: the work does not apply to {repo.path}/, clone kept")
            return False
        repo.git("apply", input=diff, check=True)
    task.src.remove()
    print(f"{task.name}: work applied to {repo.path}/")
    return True


def refuse_without_implementation(telos: Telos, board, task) -> NoReturn:
    """Send a task without implementation.md back to propose (unless the user
    declines, or it is already in manual) and exit 1: it must be planned first."""
    what = f"{task.name} has no implementation.md"
    fix = f"telos plan {task.name}"
    if board is not telos.board.manual:
        revisit_task(telos, task, board)
        if find_task(revisit_boards(telos), task.name) is None:
            what += ", it was moved back to propose"
    fail(what, fix)


def cmd_apply(args):
    telos = Telos()
    boards = [
        telos.board.review,
        telos.board.inprogress,
        telos.board.ready,
        telos.board.backlog,
        telos.board.manual,
    ]

    slug = args.slug or ""
    if not slug:
        if (slug := apply_menu(boards, telos.projects.several_rw)) is None:
            no_selection("telos apply <slug>")

    found = find_task(boards, slug)
    if found is None:
        if telos.board.propose.task(slug):
            fail(
                f"cannot apply {slug}: it is a proposal, not planned yet",
                f"plan it first: telos plan {slug}",
            )
        if telos.board.ideas.task(slug):
            fail(
                f"cannot apply {slug}: it is an idea, not described yet",
                f"propose it first: telos propose {slug}",
            )
        no_such_task(slug)
    board, task = found

    if problem := check_target(telos, task, "apply"):
        fail(*problem)
    if not dependencies_met(telos, task):
        fail(
            f"cannot apply {task.name}: its dependencies are not done",
            f"plan it with telos ready, and finish: {', '.join(task.dependencies)}",
        )
    if start_branch(telos, task) != telos.base_branch(task.project):
        # applying would put the dependency's unreviewed commits into the project
        repo = telos.repo(task.project)
        unmerged = [d for d in task.dependencies if repo.has_branch(d)]
        fail(
            f"cannot apply {task.name}: {', '.join(unmerged)} is not merged yet",
            f"telos merge {unmerged[0]}",
        )
    if not task.has_implementation:
        refuse_without_implementation(telos, board, task)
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
    # a manual task stays where it is, unless the user asked to archive it
    next_file = Path(task.path, "next")
    archive_requested = next_file.exists() and next_file.read_text().strip() == "archive"
    next_file.unlink(missing_ok=True)
    if task.is_blocked:
        print(f"{task.name}: blocked, see {task.blocked_md}")
        return 1

    if archive_requested:
        # no clean-tree check: the project's changes stay uncommitted
        return 0 if archive_task(telos, task) else 1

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
