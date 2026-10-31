from ..board import dependencies_met
from ..error import fail
from ..telos import Telos
from .common import check_target, find_task, no_selection, no_such_task
from .menu import ask_yes, choose_task


def carry_clone_work(telos: Telos, task) -> None:
    """Replay what the task's src clone changed onto its project, then drop
    the clone. Work that does not apply is discarded: the task restarts."""
    if not task.src.exists():
        return
    base = telos.base_branch(task.project)
    task.src.commit(task.name)
    task.src.git("fetch", "--prune", "origin")
    diff = task.src.git("diff", f"origin/{base}...HEAD").stdout
    if diff:
        repo = telos.repo(task.project)
        # check first: a failed apply must leave the user's working tree untouched
        if repo.git("apply", "--check", input=diff).returncode:
            print(f"{task.name}: earlier work does not apply, discarded")
        else:
            repo.git("apply", input=diff, check=True)
            print(f"{task.name}: earlier work applied to {task.project}/")
    task.src.remove()


def cmd_apply(args):
    telos = Telos()
    boards = [telos.board.backlog, telos.board.ready, telos.board.inprogress, telos.board.review]

    slug = args.slug or ""
    if not slug:
        tasks = [task for board in boards for task in board.tasks()]
        if (slug := choose_task(tasks=tasks, allow_none=True)) is None:
            no_selection("telos apply <slug>")

    found = find_task(boards, slug)
    if found is None:
        no_such_task(slug)
    board, task = found

    if problem := check_target(telos, task, "apply"):
        fail(*problem)
    if not dependencies_met(telos, task):
        fail(
            f"cannot apply {task.name}: its dependencies are not done",
            f"plan it with telos ready, and finish: {', '.join(task.dependencies)}",
        )
    running = telos.board.manual.tasks()
    if running:
        names = ", ".join(t.name for t in running)
        print(f"already applying: {names}")
        if not ask_yes("apply this one too, stacking the changes? [y/N] "):
            print("nothing applied")
            return 1

    carry_clone_work(telos, task)
    moved = telos.board.manual.move(task)
    print(f"{task.name}: {board.name} -> manual")
    print(f"work on it directly in {moved.project}/, following {moved.path}/implementation.md")
    print(f"when done and committed: telos accept {task.name}")
    return 0


def add_parser(sub):
    parser = sub.add_parser(
        "apply",
        help="take a task out of the board flow to work on it now, directly in its project",
    )
    parser.add_argument(
        "slug",
        nargs="?",
        help="a task slug in backlog, ready, inprogress or review; omit to pick from a list",
    )
    parser.set_defaults(func=cmd_apply)
