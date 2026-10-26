from ..telos import Telos
from .menu import proposal_menu, select_menu


def cmd_propose(args):
    telos = Telos()
    words = args.description or []

    if words:
        text = " ".join(words)
        existing = telos.board.propose.task(text)
        if existing and existing.is_proposal:
            print(f"revisiting proposal `{text}`")
        elif existing:
            print(f"proposing idea `{text}`")
        else:
            print("new task from description")
        return telos.run_skill("telos-propose", text)

    propose = telos.board.propose
    ordered, labels = proposal_menu(propose.tasks())
    if slug := select_menu(
        [t.name for t in ordered],
        "Choose a task",
        allow_none=True,
        default="None",
        labels=labels,
    ):
        return telos.run_skill("telos-propose", slug)

    return telos.run_skill("telos-propose")


def add_parser(sub):
    parser = sub.add_parser(
        "propose", help="turn an idea into a description and promote it"
    )
    parser.add_argument(
        "description",
        nargs="*",
        help="an existing idea slug, or a fresh idea description; omit to pick from a list",
    )
    parser.set_defaults(func=cmd_propose)
