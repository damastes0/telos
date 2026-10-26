import os
from ..error import fail
from ..telos import Telos
from .menu import choose_task
from .common import (
    MERGED_MARKER,
    archive_task,
    check_target,
    get_task,
    send_back_to_ready,
)


def cmd_merge(args):
    telos = Telos()
    name = args.task or choose_task(telos.board.done, allow_none=True)
    if not name:
        return 0
    task = get_task(telos.board.done, name)

    # `telos accept` already merged it and its archiving failed: retry that
    if os.path.exists(os.path.join(task.path, MERGED_MARKER)):
        return 0 if archive_task(telos, task) else 1

    if problem := check_target(telos, task, "finish"):
        fail(*problem)

    repo = telos.repo(task.project)
    base = telos.base_branch(task.project)
    merge = repo.exists()
    if merge and not repo.is_clean():
        fail(
            f"{repo.path} has uncommitted changes or a merge in progress",
            f"commit or discard them in {repo.path}, then rerun telos merge {task.name}",
        )

    # the task clone's origin is the project: this pushes the task branch into it
    task.src_land()

    if merge and not repo.has_branch(task.name):
        # the agent reported the work done but changed nothing in its clone
        send_back_to_ready(
            task,
            "The task reached done without any change in its src clone: "
            "nothing was committed. Implement it in `<task dir>/src`.",
        )
        fail(
            f"task {task.name} reached done with no change in its src clone",
            f"telos run {task.name}",
            why="nothing was committed on its branch; it was moved back to ready",
        )

    # only a task without its branch in src/ may be archived straight away
    if not merge:
        return 0 if archive_task(telos, task) else 1

    # stop before the merge commit, so the result can be reviewed and then
    # accepted or rejected
    repo.git("checkout", base, check=True)
    repo.git("merge", "--no-commit", "--no-ff", task.name)
    if not repo.rev("MERGE_HEAD"):
        # nothing to merge, the branch is already in the base branch
        repo.git("branch", "-d", task.name, check=True)
        return 0 if archive_task(telos, task) else 1

    print(
        f"merging {task.name} into {base} in {repo.path}/ - review it "
        "(e.g. VS Code Source Control), then\n"
        "  telos accept              to commit the merge and archive the task\n"
        '  telos reject "<reason>"   to abort the merge and send the task back to ready'
    )
    return 0


def add_parser(sub):
    parser = sub.add_parser(
        "merge",
        help="start merging a done task's branch into src, or archive it when it has none",
    )
    parser.add_argument(
        "task",
        nargs="?",
        help="a task in the done board; omit to pick from a list",
    )
    parser.set_defaults(func=cmd_merge)
