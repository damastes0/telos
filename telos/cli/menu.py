import os
import select
import shlex
import subprocess
import sys
import tempfile
import termios
import tty
from collections.abc import Callable
from pathlib import Path
from ..board import Board, rank
from ..task import Task


# ANSI codes for telos run's own status lines, by kind
COLORS = {"start": "1;36", "forward": "32", "back": "33", "stop": "31"}


KEYS = {
    b"\x1b[A": "up", b"\x1b[B": "down",
    b"\x1bOA": "up", b"\x1bOB": "down",  # application-mode arrows
    b" ": "space",
    b"\r": "enter", b"\n": "enter",
}
CANCEL_KEYS = (b"\x1b", b"q", b"\x03")  # esc, q, Ctrl+C (raw mode gives no SIGINT)


def is_tty() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def read_key() -> str:
    """One key press as up, down, space, enter, cancel or other. The terminal
    is raw only while the key is read, and restored even on an exception."""
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        data = os.read(fd, 1)
        # an arrow key is three bytes; a lone esc has nothing after it
        if data == b"\x1b" and select.select([fd], [], [], 0.05)[0]:
            data += os.read(fd, 2)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
    if data in CANCEL_KEYS:
        return "cancel"
    return KEYS.get(data, "other")


def pick_rows(
    rows: list[tuple[str, bool]], start: int = 0, multi: bool = False
) -> list[int] | None:
    """Key-driven pick over `rows` of (text, selectable); headers are the
    unselectable rows. Returns the chosen row indexes, or None on cancel.
    With `multi`, space ticks rows and enter returns the ticked ones in order
    (the cursor row when none is ticked); otherwise enter returns the cursor row."""
    selectable = [i for i, (_, ok) in enumerate(rows) if ok]
    pos = selectable.index(start) if start in selectable else 0
    ticked: set[int] = set()
    hint = "↑/↓ move, enter confirm, esc cancel"
    if multi:
        hint = "↑/↓ move, space tick, enter confirm, esc cancel"
    drawn = 0  # shortcut: a row wider than the terminal wraps and leaves stale lines, truncate rows if it matters
    while True:
        if drawn:
            print(f"\033[{drawn}A\033[J", end="")
        lines = []
        for i, (text, ok) in enumerate(rows):
            if not ok:
                lines.append(f"{text}:")
                continue
            box = ("[x] " if i in ticked else "[ ] ") if multi else ""
            line = f"{box}{text}"
            lines.append(f"\033[7m> {line}\033[0m" if i == selectable[pos] else f"  {line}")
        lines.append(hint)
        print("\n".join(lines), flush=True)
        drawn = len(lines)
        key = read_key()
        if key == "cancel":
            return None
        if key == "enter":
            return sorted(ticked) if ticked else [selectable[pos]]
        if key == "up":
            pos = (pos - 1) % len(selectable)
        elif key == "down":
            pos = (pos + 1) % len(selectable)
        elif key == "space" and multi:
            ticked ^= {selectable[pos]}


def select_menu(
    options: list[str],
    prompt: str = "Choose one",
    allow_none: bool = False,
    default: str | None = None,
    labels: list[str] | None = None,
) -> str | None:
    """Numbered pick from `options`; with allow_none the last entry is None.

    `labels`, when given, are printed instead of `options` (same order); the
    return value is still an entry of `options`.
    """
    if not options:
        return None
    if len(options) == 1 and not allow_none:
        return options[0]

    none_entry = ["None"] if allow_none else []
    names = options + none_entry
    shown = (labels or options) + none_entry
    # `default` is an option name, or "None" for the None entry (needs allow_none)
    default_idx = names.index(default) + 1 if default in names else 1
    print(prompt)
    if is_tty():
        picked = pick_rows([(text, True) for text in shown], default_idx - 1)
        if picked is None or (allow_none and picked[0] == len(options)):
            return None
        return options[picked[0]]
    for i, text in enumerate(shown, 1):
        print(f"  {i}. {text}")
    while True:
        try:
            choice = input(f"[1-{len(names)}] (default {default_idx}): ").strip()
        except EOFError:  # closed stdin picks nothing
            return None
        if not choice:
            choice = str(default_idx)
        if choice.isdigit() and 1 <= int(choice) <= len(names):
            idx = int(choice) - 1
            return None if allow_none and idx == len(options) else options[idx]
        print(f"Invalid choice, enter a number between 1 and {len(names)}.")


def multi_select_menu(
    options: list[str], prompt: str = "Choose", labels: list[str] | None = None
) -> list[str]:
    """Pick several of `options` (ticked ones in menu order, the cursor entry
    when none is ticked); [] on cancel. Without a terminal: a single numbered pick."""
    if not is_tty():
        pick = select_menu(options, prompt, allow_none=True, labels=labels)
        return [] if pick is None else [pick]
    print(prompt)
    picked = pick_rows([(text, True) for text in labels or options], multi=True)
    return [] if picked is None else [options[i] for i in picked]


def menu_order(tasks: list[Task]) -> list[Task]:
    """Tasks in pick-menu order: priority, then type, then name; missing parts last."""
    return sorted(tasks, key=lambda task: (*rank(task), task.name))


def task_details(task: Task, show_project: bool = False) -> str:
    """Priority, type and project as `P1 feature api`; absent parts are left out."""
    details = []
    if task.priority is not None:
        details.append(f"P{task.priority}")
    if task.type:
        details.append(task.type)
    if show_project and task.named_project:
        details.append(task.named_project)
    return " ".join(details)


def menu_label(task: Task, show_project: bool = False) -> str:
    """Readable pick-menu entry: `dict_cli  [P1 feature api]`; absent parts are left out."""
    name = task.name
    details = task_details(task, show_project)
    return f"{name}  [{details}]" if details else name


def proposal_menu(
    tasks: list[Task], show_project: bool = False
) -> tuple[list[Task], list[str]]:
    """Proposals in menu order, revisited last, with `(state)` labels."""
    states = ["proposed", "revisited"]
    ordered = sorted(menu_order(tasks), key=lambda t: states.index(t.proposal_state))
    labels = [f"{menu_label(t, show_project)}  ({t.proposal_state})" for t in ordered]
    return ordered, labels


def sectioned_menu(
    sections: list[tuple[str, list[Task], Callable[[Task], str]]],
    none_label: str,
    show_project: bool = False,
) -> str | None:
    """Numbered pick over headed sections of (header, tasks, tag of a task):
    the chosen slug, or None for `none_label` (default `0`). Empty sections
    are left out; with no task at all nothing is asked."""
    slugs: list[str] = []
    rows: list[tuple[str, bool]] = []  # (text, selectable), headers unselectable
    row_slug: dict[int, str] = {}  # row index -> slug
    for header, tasks, tag in sections:
        if not tasks:
            continue
        rows.append((header, False))
        for task in menu_order(tasks):
            slugs.append(task.name)
            row_slug[len(rows)] = task.name
            rows.append((f"{menu_label(task, show_project)}{tag(task)}", True))
    if not slugs:
        return None
    if is_tty():
        rows.append((none_label, True))
        picked = pick_rows(rows)
        return None if picked is None else row_slug.get(picked[0])
    number = 0
    for text, selectable in rows:
        if selectable:
            number += 1
            print(f"  {number}. {text}")
        else:
            print(f"\n{text}:" if number else f"{text}:")
    print()
    print(f"  0. {none_label}")
    while True:
        try:
            choice = input(f"[0-{len(slugs)}] (default 0): ").strip() or "0"
        except EOFError:  # closed stdin is the same as picking 0
            return None
        if choice.isdigit() and int(choice) <= len(slugs):
            return slugs[int(choice) - 1] if int(choice) else None
        print(f"Invalid choice, enter a number between 0 and {len(slugs)}.")


def propose_menu(
    ideas: list[Task], proposals: list[Task], show_project: bool = False
) -> str | None:
    """Two-section pick for `telos propose`: the chosen slug, or None for
    "create new task" (default `0`). Empty sections are left out; with both
    empty nothing is asked."""
    def revisited_tag(task: Task) -> str:
        return "  (revisited)" if task.proposal_state == "revisited" else ""

    return sectioned_menu(
        [
            ("work on idea", ideas, lambda task: ""),
            ("update proposed tasks", proposals, revisited_tag),
        ],
        "create new task",
        show_project,
    )


def apply_menu(boards: list[Board], show_project: bool = False) -> str | None:
    """Pick for `telos apply`: a section per board, the board's name as header.
    Returns the chosen slug, or None for "none" (default `0`)."""
    return sectioned_menu(
        [(board.name, board.tasks(), lambda task: "") for board in boards],
        "none",
        show_project,
    )


def choose_task(
    board: Board | None = None,
    *,
    prompt: str = "Choose a task",
    allow_none: bool = False,
    default: str | None = None,
    tasks: list[Task] | None = None,
    show_project: bool = False,
) -> str | None:
    ordered = menu_order(board.tasks() if tasks is None else tasks)
    return select_menu(
        [task.name for task in ordered],
        prompt,
        allow_none=allow_none,
        default=default,
        labels=[menu_label(task, show_project) for task in ordered],
    )


def ask_yes(prompt: str) -> bool:
    """A y/N question; closed stdin counts as no."""
    try:
        answer = input(prompt)
    except EOFError:
        answer = ""
    return answer.strip().lower() in ("y", "yes")


def say(kind: str, text: str) -> None:
    """Print a telos status line, colored by `kind` on a terminal. Flushed:
    the agent writes to the same terminal from a subprocess."""
    if sys.stdout.isatty() and not os.environ.get("NO_COLOR"):
        text = f"\033[{COLORS[kind]}m{text}\033[0m"
    print(text, flush=True)


def editor_text() -> str:
    """Let the user write free text in $EDITOR (default vi); return it stripped."""
    with tempfile.NamedTemporaryFile(suffix=".md", delete=False) as f:
        path = f.name
    try:
        subprocess.run(shlex.split(os.environ.get("EDITOR") or "vi") + [path], check=True)
        return Path(path).read_text().strip()
    finally:
        os.unlink(path)
