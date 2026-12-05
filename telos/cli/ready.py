from ..error import fail
from ..task import Task
from ..telos import Telos
from .menu import menu_label, menu_order, multi_select_menu
from .common import check_target, get_task, settle_steps


class ManualHandover:
    def __init__(self, telos: Telos, task: Task):
        self.telos = telos
        self.task = task
        self.project = task.project

    def run(self) -> int:
        if problem := check_target(self.telos, self.task, "ready"):
            fail(*problem)
        if self.task.is_blocked:
            self.task.set_blocked_aside()
        self.telos.board.backlog.move(self.task)
        print(f"{self.task.name}: manual -> backlog")
        self._report_changes_left_alone()
        return self.telos.run_skill("telos-ready", self.task.name)

    def _report_changes_left_alone(self) -> None:
        repo = self.telos.repo(self.project)
        if repo.exists() and not repo.is_clean():
            print(
                f"uncommitted changes from the manual run were left alone in {repo.path}/: "
                "commit, stash or discard them before telos merge"
            )


def cmd_ready(args):
    telos = Telos()
    text = " ".join(args.slug or [])

    handover = None
    if text and text != "all" and not telos.board.backlog.task(text):
        if task := telos.board.manual.task(text):
            handover = ManualHandover(telos, task)

    steps = []
    for name, project in telos.settings.projects.items():
        if project.mode == "rw":
            allow_dirty = handover is not None and handover.project == name
            steps += settle_steps(telos, name, allow_ready=True, allow_dirty=allow_dirty)
    if steps:
        fail(
            "cannot move a new task to ready: not everything is done, merged and clean",
            "; ".join(steps),
        )
    if handover:
        return handover.run()

    def run_add(slugs):
        backlog = telos.board.backlog
        if slugs == ["all"]:
            named = backlog.tasks()
            if not named:
                return 0
        else:
            named = [get_task(backlog, slug) for slug in slugs]
        for task in named:
            if problem := check_target(telos, task, "ready"):
                fail(*problem)
        return telos.run_skill("telos-ready", *slugs)

    if text and text != "all" and not telos.board.backlog.task(text):
        stem = text.lower().removesuffix("s")
        near = [
            task.name
            for task in telos.board.backlog.tasks()
            if task.name.lower().removesuffix("s") == stem
        ]
        if len(near) == 1:
            fail(f"no backlog task {text}", f"run telos ready {near[0]}")
        fail(f'no task "{text}" in board/backlog', f'telos propose "{text}"')
    if text:
        return run_add([text])

    tasks = menu_order(telos.board.backlog.tasks())
    if not tasks:
        return 0
    show_project = telos.projects.several_rw
    labels = [menu_label(task, show_project) for task in tasks]
    slugs = multi_select_menu(
        [task.name for task in tasks], "Choose tasks", labels, all_label="all tasks"
    )
    if not slugs:
        return 0
    return run_add(slugs)


def add_parser(sub):
    parser = sub.add_parser(
        "ready",
        help="check the plan and dependencies of a backlog or manual task and move it to ready",
    )
    parser.add_argument(
        "slug",
        nargs="*",
        help="a backlog or manual task slug, or all (backlog only); "
        "omit to pick backlog tasks from a list",
    )
    parser.set_defaults(func=cmd_ready)
