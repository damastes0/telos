from pathlib import Path
from ..error import fail
from ..telos import Telos
from .common import MERGED_MARKER, archive_task, get_task, merging_task
from .menu import choose_task


def accept_manual(telos: Telos, name: str) -> int:
    """Archive a manual task. It was worked on directly in its project, so
    there is nothing to merge, and committing stays with the user."""
    task = get_task(telos.board.manual, name)
    project = task.project
    repo = telos.repo(project)
    uncommitted = not repo.is_clean()
    if not archive_task(telos, task):
        return 1
    if uncommitted:
        print(
            f"{repo.path}/ has uncommitted changes: commit them yourself "
            "(several tasks can share one commit)"
        )
    return 0


def cmd_accept(args):
    telos = Telos()
    if args.slug:
        return accept_manual(telos, args.slug)

    task = merging_task(telos)
    if not task:
        if not telos.board.manual.tasks():
            fail("no task is being merged", "run telos merge <task>")
        name = choose_task(
            telos.board.manual,
            prompt="Choose a manual task to archive",
            allow_none=True,
            show_project=telos.projects.several_rw,
        )
        return accept_manual(telos, name) if name else 0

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
        help="commit the merge started by `telos merge` and archive the task, "
        "or archive a manual task",
    )
    parser.add_argument(
        "slug",
        nargs="?",
        help="a manual task to archive; omit to accept the merge in progress, "
        "or to pick a manual task when there is none",
    )
    parser.set_defaults(func=cmd_accept)
