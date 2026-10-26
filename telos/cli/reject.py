import os
import shlex
import subprocess
import tempfile
from pathlib import Path
from ..error import fail
from ..telos import Telos
from ..board import dependents
from .common import merging_task, send_back_to_ready


def editor_text() -> str:
    """Let the user write free text in $EDITOR (default vi); return it stripped."""
    with tempfile.NamedTemporaryFile(suffix=".md", delete=False) as f:
        path = f.name
    try:
        subprocess.run(shlex.split(os.environ.get("EDITOR") or "vi") + [path], check=True)
        return Path(path).read_text().strip()
    finally:
        os.unlink(path)


def cmd_reject(args):
    telos = Telos()
    if not (task := merging_task(telos)):
        fail("no task is being merged", "run telos merge <task>")

    reason = args.reason or editor_text()
    if not reason:
        print("reject cancelled: empty reason")
        return 1

    telos.repo(task.project).git("merge", "--abort", check=True)
    send_back_to_ready(task, reason)

    # tasks past ready that build on a rejected task would block the board
    # (a dependency in an earlier board), so they are sent back as well
    rejected = {task.name}
    later_boards = [telos.board.inprogress, telos.board.review, telos.board.done]
    for _, other in dependents(rejected, later_boards):
        blockers = rejected.intersection(other.dependencies)
        reason = (
            f"Dependency {', '.join(sorted(blockers))} was rejected at merge. "
            "Revisit this task once it is fixed and done: rebuild on top "
            "of its new work."
        )
        send_back_to_ready(other, reason)
        rejected.add(other.name)
    return 0


def add_parser(sub):
    parser = sub.add_parser(
        "reject",
        help="abort the merge started by `telos merge` and send the task back to ready",
    )
    parser.add_argument(
        "reason",
        nargs="?",
        help="what to fix, saved to the task's reject.md (omitted: opens $EDITOR)",
    )
    parser.set_defaults(func=cmd_reject)
