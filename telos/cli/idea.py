from ..error import fail
from ..telos import Telos
from .reject import editor_text


def cmd_idea(args):
    telos = Telos()
    words = args.description or []

    if words:
        return telos.run_skill("telos-idea", " ".join(words))

    # the idea comes from the user only: an empty editor cancels, the agent never invents one
    if not (text := editor_text()):
        fail("idea cancelled: empty text", 'telos idea "<text>"')

    return telos.run_skill("telos-idea", text)


def add_parser(sub):
    parser = sub.add_parser("idea", help="run the agent on the ideas board prompt")
    parser.add_argument(
        "description",
        nargs="*",
        help="the idea text, passed to the agent as the prompt",
    )
    parser.set_defaults(func=cmd_idea)
