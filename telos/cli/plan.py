from ..error import fail, report
from ..telos import Telos
from .menu import multi_select_menu, proposal_menu
from .common import check_target, get_task, hint_command, no_selection


def cmd_plan(args):
    telos = Telos()

    text = " ".join(args.slug or [])
    propose = telos.board.propose
    if text and telos.board.ideas.task(text):
        fail(f"{text} is a raw idea, not a proposal", hint_command("propose", text))
    if text and not propose.task(text):
        if telos.board.backlog.task(text):
            fail(f"{text} is already planned in board/backlog", f"telos revisit {text}")
        fail(f'no task "{text}" in board/propose', f'telos propose "{text}"')

    slugs = [text] if text else []
    if not slugs:
        proposals = propose.proposals()
        if not proposals:
            print("nothing to plan")
            return 0
        ordered, labels = proposal_menu(proposals, telos.projects.several_rw)
        slugs = multi_select_menu([t.name for t in ordered], "Choose tasks", labels)
        if not slugs:
            no_selection("telos plan <slug>")

    for slug in slugs:
        get_task(propose, slug)
    telos.run_skill("telos-plan", *slugs)
    # the planner writes project.md per subtask: refuse unplannable targets
    bad = False
    for task in telos.board.backlog.tasks():
        if problem := check_target(telos, task, "plan"):
            report(*problem)
            bad = True
    return int(bad)


def add_parser(sub):
    parser = sub.add_parser(
        "plan",
        help="create an execution plan for a proposed task and move it to backlog",
    )
    parser.add_argument(
        "slug",
        nargs="*",
        help="a proposed task slug; omit to pick one or more from a list",
    )
    parser.set_defaults(func=cmd_plan)
