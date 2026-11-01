import textwrap
from pathlib import Path
from ..telos import Telos
from .common import blocked_tasks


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


def cmd_blocked(args):
    for board, task in blocked_tasks(Telos()):
        print(f"{board.name}  {task.name}")
        if hint := unblock_hint(task.blocked_md):
            print(textwrap.indent(hint, "    "))
    return 0


def add_parser(sub):
    parser = sub.add_parser("blocked", help="list active tasks that have a blocked.md")
    parser.set_defaults(func=cmd_blocked)
