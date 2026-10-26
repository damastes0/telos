import argparse

from ..board import IDEA_FILE
from ..error import fail
from ..telos import Telos
from .menu import choose_task
from .common import get_task, no_selection


def cmd_idea(args):
    telos = Telos()
    ideas = telos.board.ideas
    words = args.description or []
    cmd, rest = (words[0], words[1:]) if words else (None, [])

    if cmd == "ls":
        for task in ideas.tasks():
            print(task.name)
        return 0

    if cmd == "show":
        if len(rest) > 1:
            fail("telos idea show takes one slug", "run telos idea show <slug>")
        slug = (
            rest[0]
            if rest
            else choose_task(ideas)
            or no_selection("telos idea show <slug>")
        )
        task = get_task(ideas, slug)
        if not (idea := task._read(IDEA_FILE)):
            fail(
                f"{task.name} has no {IDEA_FILE}",
                f"run telos idea ls, or telos propose {task.name}",
            )
        print(idea)
        return 0

    if not words:
        return telos.run_skill("telos-idea")

    return telos.run_skill(
        "telos-idea",
        " ".join(words),
        allowed_dirs=[ideas.path],
        interactive=False,
    )


def add_parser(sub):
    parser = sub.add_parser(
        "idea",
        help="run the agent on the ideas board prompt",
        usage="""\
telos idea [<text>...]
   or: telos idea ls
   or: telos idea show [<slug>]
   or: telos idea suggest""",
        description="""\
telos idea [<text>]               capture an idea; no arg: interactive, <text>: non-interactive
telos idea ls                     list raw ideas (board/ideas)
telos idea show [<slug>]          print an idea; no slug: pick from a menu
telos idea suggest                let the agent propose its own telos_* ideas""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "description",
        nargs="*",
        help="the idea text",
    )
    parser.set_defaults(func=cmd_idea)
