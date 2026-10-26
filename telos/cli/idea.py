from ..telos import Telos


def cmd_idea(args):
    telos = Telos()
    ideas = telos.board.ideas
    words = args.description or []

    if not words:
        return telos.run_skill("telos-idea")

    return telos.run_skill(
        "telos-idea",
        " ".join(words),
        allowed_dirs=[ideas.path],
        interactive=False,
    )


def add_parser(sub):
    parser = sub.add_parser("idea", help="run the agent on the ideas board prompt")
    parser.add_argument(
        "description",
        nargs="*",
        help="the idea text (if given, runs non-interactively)",
    )
    parser.set_defaults(func=cmd_idea)
