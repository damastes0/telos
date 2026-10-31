from pathlib import Path
from ..error import fail
from ..telos import Telos
from .common import MERGED_MARKER, archive_task, get_task, merging_task


def cmd_accept(args):
    telos = Telos()
    if args.slug:
        # a manual task was worked on directly in its project: nothing to merge
        task = get_task(telos.board.manual, args.slug)
        if not telos.repo(task.project).is_clean():
            fail(
                f"{task.project}/ has uncommitted changes",
                f"commit the work of {task.name} in {task.project}/, then rerun telos accept {task.name}",
            )
        return 0 if archive_task(telos, task) else 1
    if not (task := merging_task(telos)):
        fail("no task is being merged", "run telos merge <task>")

    repo = telos.repo(task.project)
    if repo.git("commit", "--no-edit").returncode:
        fail(
            f"commit failed in {repo.path}/",
            "resolve and stage the conflicts there, then rerun telos accept",
            why=repo.failure,
        )
    repo.git("branch", "-d", task.name, check=True)
    Path(task.path, MERGED_MARKER).touch()
    return 0 if archive_task(telos, task) else 1


def add_parser(sub):
    parser = sub.add_parser(
        "accept",
        help="commit the merge started by `telos merge` and archive the task",
    )
    parser.add_argument(
        "slug", nargs="?", help="a manual task to archive once you committed its work"
    )
    parser.set_defaults(func=cmd_accept)
