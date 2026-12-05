import glob
import os
from functools import cached_property
from pathlib import Path

from .vcs import Vcs

SRC_DIR = "src"

DEFAULT_PROJECT = "main"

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
        return self.named_project or DEFAULT_PROJECT

    @cached_property
    def named_project(self) -> str | None:
        return self._read(PROJECT_FILE).strip() or None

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

    def set_blocked_aside(self) -> None:
        number = len(glob.glob(os.path.join(self.path, "blocked_*.md")))
        while os.path.exists(self._numbered_blocked_md(number)):
            number += 1
        os.rename(self.blocked_md, self._numbered_blocked_md(number))

    def _numbered_blocked_md(self, number: int) -> str:
        return os.path.join(self.path, f"blocked_{number}.md")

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
