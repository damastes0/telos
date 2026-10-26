import textwrap
from pathlib import Path
from ..board import Board, Task
from ..telos import Telos
from .common import active_boards


def unblock_hint(blocked_md: str) -> str:
    """The "To unblock" field of a blocked.md, with its continuation lines."""
    lines = []
    for line in Path(blocked_md).read_text().splitlines():
        if line.startswith("- **To unblock:**"):
            lines.append(line)
        elif lines and line.startswith((" ", "\t")):
            lines.append(line)
        elif lines:
            break
    return "\n".join(lines)


def blocked_tasks(telos: "Telos") -> list[tuple[Board, Task]]:
    """Tasks in the active boards that have a blocked.md."""
    return [
        (board, task)
        for board in active_boards(telos)
        for task in board.tasks()
        if task.is_blocked
    ]


def cmd_blocked(args):
    for board, task in blocked_tasks(Telos()):
        print(f"{board.name}  {task.name}")
        if hint := unblock_hint(task.blocked_md):
            print(textwrap.indent(hint, "    "))
    return 0


def add_parser(sub):
    parser = sub.add_parser("blocked", help="list active tasks that have a blocked.md")
    parser.set_defaults(func=cmd_blocked)
