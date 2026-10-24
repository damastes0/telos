import os
import shutil
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from .error import fail
from .vcs import Repo

if TYPE_CHECKING:
    from .cli import Telos

BOARD_DIR = "board"
BOARD_ARCHIVE_DIR = os.path.join(BOARD_DIR, "archive")
# not a stage: `telos drop` parks tasks here and nothing else reads it
BOARD_DROPPED_DIR = os.path.join(BOARD_DIR, "dropped")
STAGE_NAMES = ("propose", "backlog", "todo", "inprogress", "review", "done")
STAGES = {name: os.path.join(BOARD_DIR, name) for name in STAGE_NAMES}

SRC_DIR = "src"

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
        """The project this task changes; `src` when project.md is missing."""
        return self._read(PROJECT_FILE).strip() or "src"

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
    def is_proposal(self) -> bool:
        return Path(self.path, DESCRIPTION_FILE).is_file()

    @property
    def is_idea(self) -> bool:
        return Path(self.path, IDEA_FILE).is_file() and not self.is_proposal

    @property
    def proposal_state(self) -> str:
        """`idea`, `proposed` or `revisited`, for a task in propose."""
        if not self.is_proposal:
            return "idea"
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
        return [
            line.strip() for line in self._read(DEPENDENCIES_FILE).splitlines() if line
        ]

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
    def src(self) -> "Repo":
        return Repo(os.path.join(self.path, SRC_DIR))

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

    def ideas(self) -> list[Task]:
        return [task for task in self.tasks() if task.is_idea]

    def proposals(self) -> list[Task]:
        return [task for task in self.tasks() if task.is_proposal]


def all_boards(telos: "Telos") -> list[Board]:
    """Every stage board, propose to done (not archive or dropped)."""
    return list(vars(telos.board).values())
