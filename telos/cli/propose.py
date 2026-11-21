from ..error import fail
from ..telos import Telos
from .menu import editor_text, propose_menu


def cmd_propose(args):
    telos = Telos()
    board = telos.board
    words = args.description or []

    if words:
        slug = " ".join(words)
        if board.ideas.task(slug):
            print(f"proposing idea `{slug}`")
        elif board.propose.task(slug):
            print(f"revisiting proposal `{slug}`")
        else:
            print("new task from description")
    else:
        slug = propose_menu(
            board.ideas.tasks(), board.propose.proposals(), telos.projects.several_rw
        )

    if slug is None:
        # the description comes from the user only: an empty editor cancels, the agent never invents one
        if not (text := editor_text()):
            fail("propose cancelled: empty description", 'telos propose "<text>"')
        return telos.run_skill("telos-propose", text)
    result = telos.run_skill("telos-propose", slug)

    # only a sharpened idea (description.md written) leaves board/ideas
    idea = board.ideas.task(slug)
    if idea and idea.is_proposal:
        board.propose.move(idea)
    return result


def add_parser(sub):
    parser = sub.add_parser(
        "propose", help="turn an idea into a description and promote it"
    )
    parser.add_argument(
        "description",
        nargs="*",
        help="an idea or proposal slug, or a fresh idea description; omit to pick from a list",
    )
    parser.set_defaults(func=cmd_propose)
