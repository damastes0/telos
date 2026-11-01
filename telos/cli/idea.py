from ..error import fail
from ..telos import Telos
from .menu import editor_text


def cmd_idea(args):
    if args.description:
        text = " ".join(args.description).strip()
    else:
        text = editor_text()

    if text:
        return Telos().run_skill("telos-idea", text)

    fail("idea cancelled: empty text", 'telos idea "<text>"')


def add_parser(sub):
    parser = sub.add_parser("idea", help="run the agent on the ideas board prompt")
    parser.add_argument(
        "description",
        nargs="*",
        help="the idea text, passed to the agent as the prompt",
    )
    parser.set_defaults(func=cmd_idea)
