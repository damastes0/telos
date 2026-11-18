import glob
import os
import shutil
from pathlib import Path
from ..board import BOARD_ARCHIVE_DIR
from ..task import Task
from ..error import report
from ..telos import Telos
from .common import COMPACT_PENDING_MARKER, features_dir, run_compaction


def cmd_compact(args):
    telos = Telos()
    marker_paths = sorted(glob.glob(os.path.join(BOARD_ARCHIVE_DIR, "*", COMPACT_PENDING_MARKER)))
    pending = [Task(os.path.dirname(path)) for path in marker_paths]
    if not pending:
        print("nothing to compact")
        return 0

    by_project: dict[str, list[Task]] = {}
    for task in pending:
        by_project.setdefault(task.project, []).append(task)

    failed = False
    for project, tasks in by_project.items():
        names = ", ".join(task.name for task in tasks)
        if not run_compaction(telos, project, names):
            report(f"compaction of {project} failed ({names})", "telos compact")
            failed = True
            continue
        for task in tasks:
            if telos.settings.archive.keep:
                Path(task.path, COMPACT_PENDING_MARKER).unlink()
            else:
                shutil.rmtree(task.path)
        print(f"compacted {names} into {features_dir(telos, project)}")
    return 1 if failed else 0


def add_parser(sub):
    parser = sub.add_parser(
        "compact",
        help="fold the archived tasks left pending by archive.compact_on_accept: false into the features",
    )
    parser.set_defaults(func=cmd_compact)
