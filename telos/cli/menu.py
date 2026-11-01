import os
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from ..board import Board, Task, rank


# ANSI codes for telos run's own status lines, by kind
COLORS = {"start": "1;36", "forward": "32", "back": "33", "stop": "31"}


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
    for i, text in enumerate(shown, 1):
        print(f"  {i}. {text}")
    while True:
        choice = input(f"[1-{len(names)}] (default {default_idx}): ").strip()
        if not choice:
            choice = str(default_idx)
        if choice.isdigit() and 1 <= int(choice) <= len(names):
            idx = int(choice) - 1
            return None if allow_none and idx == len(options) else options[idx]
        print(f"Invalid choice, enter a number between 1 and {len(names)}.")


def menu_order(tasks: list[Task]) -> list[Task]:
    """Tasks in pick-menu order: priority, then type, then name; missing parts last."""
    return sorted(tasks, key=lambda task: (*rank(task), task.name))


def task_details(task: Task) -> str:
    """Priority and type as `P1 feature`; absent parts are left out."""
    details = []
    if task.priority is not None:
        details.append(f"P{task.priority}")
    if task.type:
        details.append(task.type)
    return " ".join(details)


def menu_label(task: Task) -> str:
    """Readable pick-menu entry: `dict_cli  [P1 feature]`; absent parts are left out."""
    name = task.name
    details = task_details(task)
    return f"{name}  [{details}]" if details else name


def proposal_menu(tasks: list[Task]) -> tuple[list[Task], list[str]]:
    """Proposals in menu order, revisited last, with `(state)` labels."""
    states = ["proposed", "revisited"]
    ordered = sorted(menu_order(tasks), key=lambda t: states.index(t.proposal_state))
    labels = [f"{menu_label(t)}  ({t.proposal_state})" for t in ordered]
    return ordered, labels


def sectioned_menu(
    sections: list[tuple[str, list[Task], Callable[[Task], str]]], none_label: str
) -> str | None:
    """Numbered pick over headed sections of (header, tasks, tag of a task):
    the chosen slug, or None for `none_label` (default `0`). Empty sections
    are left out; with no task at all nothing is asked."""
    slugs: list[str] = []
    for header, tasks, tag in sections:
        if not tasks:
            continue
        print(f"{header}:")
        for task in menu_order(tasks):
            slugs.append(task.name)
            print(f"  {len(slugs)}. {menu_label(task)}{tag(task)}")
        print()
    if not slugs:
        return None
    print(f"  0. {none_label}")
    while True:
        choice = input(f"[0-{len(slugs)}] (default 0): ").strip() or "0"
        if choice.isdigit() and int(choice) <= len(slugs):
            return slugs[int(choice) - 1] if int(choice) else None
        print(f"Invalid choice, enter a number between 0 and {len(slugs)}.")


def propose_menu(ideas: list[Task], proposals: list[Task]) -> str | None:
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
    )


def apply_menu(boards: list[Board]) -> str | None:
    """Pick for `telos apply`: a section per board, the board's name as header.
    Returns the chosen slug, or None for "none" (default `0`)."""
    return sectioned_menu(
        [(board.name, board.tasks(), lambda task: "") for board in boards],
        "none",
    )


def choose_task(
    board: Board | None = None,
    *,
    prompt: str = "Choose a task",
    allow_none: bool = False,
    default: str | None = None,
    tasks: list[Task] | None = None,
) -> str | None:
    ordered = menu_order(board.tasks() if tasks is None else tasks)
    return select_menu(
        [task.name for task in ordered],
        prompt,
        allow_none=allow_none,
        default=default,
        labels=[menu_label(task) for task in ordered],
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
