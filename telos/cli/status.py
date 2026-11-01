import os
from ..board import BOARD_ARCHIVE_DIR, BOARD_PARKED_DIR, Board
from ..telos import Telos
from .common import COMPACT_PENDING_MARKER, active_boards, settle_steps


def cmd_status(args):
    telos = Telos()
    b = telos.board

    def count(board):
        return len(board.tasks())

    active = active_boards(telos)
    active_details = ", ".join(f"{board.name} {count(board)}" for board in active)

    print(f"ideas        {count(b.ideas)}")
    print(f"proposal     {len(b.propose.proposals())}")
    print(f"backlog      {count(b.backlog)}")
    print(f"active       {sum(map(count, active))} ({active_details})")
    print(f"manual       {count(b.manual)}")
    print(f"done         {count(b.done)}")

    archived = Board("archive", BOARD_ARCHIVE_DIR).tasks()
    pending = sum(1 for task in archived if os.path.exists(os.path.join(task.path, COMPACT_PENDING_MARKER)))
    pending_note = f" ({pending} pending compaction)" if pending else ""
    print(f"archived     {len(archived)}{pending_note}")

    print(f"parked       {len(Board('parked', BOARD_PARKED_DIR).tasks())}")

    for name, project in telos.settings.projects.items():
        if project.mode != "rw":
            continue
        if steps := settle_steps(telos, name):
            print(f"{name:<12} needs attention:")
            for step in steps:
                print(f"               - {step}")
        else:
            print(f"{name:<12} clean")
    return 0


def add_parser(sub):
    parser = sub.add_parser(
        "status", help="count tasks per stage and check every rw project"
    )
    parser.set_defaults(func=cmd_status)
