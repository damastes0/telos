from ..telos import Telos


def cmd_idea(args):
    telos = Telos()
    words = args.description or []

    if not words:
        return telos.run_skill("telos-idea")

    return telos.run_skill("telos-idea", " ".join(words))


def add_parser(sub):
    parser = sub.add_parser("idea", help="run the agent on the ideas board prompt")
    parser.add_argument(
        "description",
        nargs="*",
        help="the idea text, passed to the agent as the prompt",
    )
    parser.set_defaults(func=cmd_idea)
