import graphlib
import os
import shutil
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from .error import fail
from .vcs import Vcs

if TYPE_CHECKING:
    from .telos import Telos

BOARD_DIR = "board"
BOARD_ARCHIVE_DIR = os.path.join(BOARD_DIR, "archive")
# not stages: `telos drop` discards tasks into dropped ("won't do"), `telos park`
# shelves them in parked ("maybe later"); only drop, park, revisit and status read them
BOARD_DROPPED_DIR = os.path.join(BOARD_DIR, "dropped")
BOARD_PARKED_DIR = os.path.join(BOARD_DIR, "parked")
STAGE_NAMES = ("ideas", "propose", "backlog", "ready", "inprogress", "review", "done", "manual")
STAGES = {name: os.path.join(BOARD_DIR, name) for name in STAGE_NAMES}

SRC_DIR = "src"

DEFAULT_PROJECT = "main"
# read as DEFAULT_PROJECT until telos update renames it
LEGACY_DEFAULT_PROJECT = "src"

IDEA_FILE = "idea.md"
DESCRIPTION_FILE = "description.md"
DEPENDENCIES_FILE = "dependencies.md"
TYPE_FILE = "type.md"
PRIORITY_FILE = "priority.md"
PROJECT_FILE = "project.md"
REJECT_FILE = "reject.md"
BLOCKED_FILE = "blocked.md"
ARCHIVED_FILE = "archived.md"
PLAN_FILE = "plan.md"
# A task in propose with anything else beside these files has been revisited.
PROPOSAL_FILES = (IDEA_FILE, DESCRIPTION_FILE, TYPE_FILE, PLAN_FILE)
ORIGIN_DIR = "origin"

PRIORITIES = [0, 1, 2, 3]
TYPES = {
    "security": "security issue",
    "bug": "defect",
    "performance": "performance issue",
    "test": "testing",
    "refactor": "refactor",
    "feature": "feature to build",
    "docs": "documentation",
}


class Task:
    def __init__(self, path: str):
        self.path = path

    @cached_property
    def type(self) -> str | None:
        value = self._read(TYPE_FILE).strip()
        return value if value in TYPES else None

    @cached_property
    def priority(self) -> int | None:
        value = self._read(PRIORITY_FILE).strip()
        return int(value) if value.isdigit() and int(value) in PRIORITIES else None

    @cached_property
    def project(self) -> str:
        """The project this task changes; `main` when project.md is missing."""
        value = self._read(PROJECT_FILE).strip() or DEFAULT_PROJECT
        # shortcut: old layout before telos update, drop with the legacy `src` read
        return DEFAULT_PROJECT if value == LEGACY_DEFAULT_PROJECT else value

    def exists(self) -> bool:
        return os.path.isdir(self.path)

    def _read(self, filename: str) -> str:
        path = Path(self.path, filename)
        return path.read_text() if path.is_file() else ""

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def blocked_md(self) -> str:
        return os.path.join(self.path, BLOCKED_FILE)

    @property
    def is_blocked(self) -> bool:
        return os.path.isfile(self.blocked_md)

    @property
    def has_implementation(self) -> bool:
        return Path(self.path, "implementation.md").is_file()

    @property
    def is_proposal(self) -> bool:
        return Path(self.path, DESCRIPTION_FILE).is_file()

    @property
    def is_idea(self) -> bool:
        return Path(self.path, IDEA_FILE).is_file() and not self.is_proposal

    @property
    def proposal_state(self) -> str:
        """`proposed` or `revisited`, for a task in propose."""
        extras = [
            p
            for p in Path(self.path).iterdir()
            if p.name not in PROPOSAL_FILES and not p.name.startswith(".")
        ]
        if extras:
            return "revisited"
        return "proposed"

    @cached_property
    def origin(self) -> str | None:
        """Slug of the proposal this task was planned from, if recorded."""
        path = Path(self.path, ORIGIN_DIR)
        names = (
            sorted(p.name for p in path.iterdir() if p.is_dir())
            if path.is_dir()
            else []
        )
        return names[0] if names else None

    @cached_property
    def dependencies(self) -> list[str]:
        lines = (line.strip() for line in self._read(DEPENDENCIES_FILE).splitlines())
        return [line for line in lines if line]

    def remove_dependency(self, name: str) -> None:
        """Drop `name` from dependencies.md; delete the file once it is empty."""
        if name not in self.dependencies:
            return
        remaining = [d for d in self.dependencies if d != name]
        path = Path(self.path, DEPENDENCIES_FILE)
        if remaining:
            path.write_text("\n".join(remaining) + "\n")
        else:
            path.unlink()
        del self.dependencies

    def add_dependencies(self, names: list[str]) -> None:
        """Append the names not yet listed to dependencies.md."""
        missing = [n for n in names if n not in self.dependencies]
        if not missing:
            return
        with open(os.path.join(self.path, DEPENDENCIES_FILE), "a") as f:
            f.write("".join(f"{n}\n" for n in missing))
        del self.dependencies

    @cached_property
    def src(self) -> "Vcs":
        return Vcs(os.path.join(self.path, SRC_DIR))

    def src_land(self) -> None:
        """Commit the task's src/ work and push it as the task branch - also
        commits the agent made itself, though it is told not to."""
        self.src.commit(self.name)
        if self.src.exists() and self.src.unpushed():
            self.src.push(self.name)


class Board:
    def __init__(self, name: str, path: str):
        self.name = name
        self.path = path

    def move(self, task: Task) -> Task:
        """Move `task` into this board; the moved task."""
        moved = Task(os.path.join(self.path, task.name))
        if moved.exists():
            fail(
                f"cannot move {task.name} to {self.path}: {moved.path} already exists",
                f"rename or remove {moved.path}, then retry",
            )
        os.makedirs(self.path, exist_ok=True)
        shutil.move(task.path, self.path)
        return moved

    def tasks(self) -> list[Task]:
        if not os.path.isdir(self.path):
            return []
        tasks = (
            Task(os.path.join(self.path, d))
            for d in sorted(os.listdir(self.path))
            if not d.startswith(".")
        )
        return [task for task in tasks if task.exists()]

    def task(self, slug: str) -> Task | None:
        # `..`, `a/b` or "" would point at a dir outside this board, e.g. a whole board
        if not slug or "/" in slug or slug.startswith("."):
            return None
        task = Task(os.path.join(self.path, slug))
        return task if task.exists() else None

    def proposals(self) -> list[Task]:
        return [task for task in self.tasks() if task.is_proposal]


def all_boards(telos: "Telos") -> list[Board]:
    """Every stage board, ideas to done (not archive or dropped)."""
    return list(vars(telos.board).values())


def dependencies_tree(*boards: Board) -> dict[str, dict[str, dict[str, str]]]:
    """Map board -> task -> {dependency: board the dependency is in}.
    Boards come in workflow order: a task may depend only on tasks in its own
    board or an earlier one."""
    where = {}
    tree = {}
    for board in boards:
        tasks = board.tasks()
        for task in tasks:
            if task.name in where:
                fail(
                    f"task {task.name} exists in both {where[task.name]} and {board.name}",
                    f"remove one of board/{where[task.name]}/{task.name} or board/{board.name}/{task.name}",
                )
            where[task.name] = board.name

        tree[board.name] = {}
        for task in tasks:
            tree[board.name][task.name] = {}
            for dependency in task.dependencies:
                if dependency not in where:
                    fail(
                        f"dependency {dependency} of task {task.name} is in a later board or missing",
                        f"edit board/{board.name}/{task.name}/dependencies.md",
                    )
                tree[board.name][task.name][dependency] = where[dependency]

    try:
        flat = {
            task: list(deps) for tasks in tree.values() for task, deps in tasks.items()
        }
        graphlib.TopologicalSorter(flat).prepare()
    except graphlib.CycleError as e:
        fail(
            f"dependency cycle: {' -> '.join(e.args[1])}",
            "remove one of these dependencies from its dependencies.md",
        )
    return tree


def dependency_met(telos: "Telos", task: Task, dependency: str) -> bool:
    """Whether `dependency` is done and in `task`'s project. A dependency in
    another project stays listed until archived (merged), so it still blocks."""
    done = telos.board.done.task(dependency)
    return bool(done) and done.project == task.project


def dependencies_met(telos: "Telos", task: Task) -> bool:
    return all(dependency_met(telos, task, d) for d in task.dependencies)


def build_plan(telos: "Telos") -> list[tuple[Board, Task]]:
    """Order the ready active tasks in the sequence `telos run` will execute them."""
    active_boards = [telos.board.review, telos.board.inprogress, telos.board.ready]
    dependencies_tree(telos.board.done, telos.board.manual, *active_boards)

    # task name -> project of the tasks the simulation pretends are done
    simulated = {}

    def is_ready(task):
        return all(
            dependency_met(telos, task, dependency)
            or simulated.get(dependency) == task.project
            for dependency in task.dependencies
        )

    def order(item):
        """Sort key for ready tasks, each part more important than the next:
        1. board: review, inprogress, ready
        2. priority: 0 first
        3. type: order of TYPES
        Tasks with a missing or unknown part go last within that part.
        """
        board, task = item
        return active_boards.index(board), *rank(task)

    # Build the plan by simulating execution: pick the best task whose
    # dependencies are done, pretend it is done too, and repeat.
    pending = [(board, task) for board in active_boards for task in board.tasks()]
    plan = []
    while True:
        ready = [(board, task) for board, task in pending if is_ready(task)]
        if not ready:
            break
        best = min(ready, key=order)
        plan.append(best)
        pending.remove(best)
        simulated[best[1].name] = best[1].project

    return plan


def rank(task: Task) -> tuple[int, int]:
    """Sort key shared by run and menu order: priority (0 first), then type
    in TYPES order; a missing or unknown value goes last."""
    priority_rank = len(PRIORITIES) if task.priority is None else task.priority
    type_rank = list(TYPES).index(task.type) if task.type in TYPES else len(TYPES)
    return priority_rank, type_rank


def dependents(names: set[str], boards: list[Board]) -> list[tuple[Board, Task]]:
    """Tasks in `boards` that depend on `names`, directly or through each
    other, in the order they were found."""
    wanted = set(names)
    found = []
    grew = True
    while grew:
        grew = False
        for board in boards:
            for task in board.tasks():
                if task.name in wanted or not wanted.intersection(task.dependencies):
                    continue
                found.append((board, task))
                wanted.add(task.name)
                grew = True
    return found
