from ..error import fail, report
from .common import (
    Telos,
    chain_to_plan,
    check_target,
    get_task,
    hint_command,
    no_selection,
    proposal_menu,
    select_menu,
)


def cmd_plan(args):
    telos = Telos()

    text = " ".join(args.slug or [])
    propose = telos.board.propose
    if text and not propose.task(text):
        return 0 if chain_to_plan(telos, text) else 1

    slug = text
    if not slug:
        ordered, labels = proposal_menu(propose.proposals())
        slug = select_menu(
            [t.name for t in ordered], "Choose a task", allow_none=True, labels=labels
        )
        if slug is None:
            no_selection("telos plan <slug>")

    if get_task(propose, slug).is_idea:
        fail(
            f"{slug} is a raw idea, not a proposal",
            hint_command("propose", slug),
        )
    code = telos.run_skill("telos-plan", slug)
    # the planner writes project.md per subtask: refuse unplannable targets
    bad = False
    for task in telos.board.backlog.tasks():
        if problem := check_target(telos, task, "plan"):
            report(*problem)
            bad = True
    return code or int(bad)


def add_parser(sub):
    parser = sub.add_parser(
        "plan",
        help="create an execution plan for a proposed task and move it to backlog",
    )
    parser.add_argument(
        "slug",
        nargs="*",
        help="a proposed task slug, or a task description; " "omit to pick from a list",
    )
    parser.set_defaults(func=cmd_plan)
