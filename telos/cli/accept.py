from pathlib import Path
from ..error import fail
from ..telos import Telos
from .common import MERGED_MARKER, archive_task, merging_task


def cmd_accept(args):
    telos = Telos()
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
        "accept", help="commit the merge started by `telos merge` and archive the task"
    )
    parser.set_defaults(func=cmd_accept)
