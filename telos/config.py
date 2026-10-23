import os
import shutil
import subprocess

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

from .board import all_boards
from .vcs import Repo

CONFIG_PATH = ".telos.yaml"
PROJECT_DEFAULT = {"repo": "", "branch": "develop", "mode": "rw"}
CONFIG_DEFAULT = {
    "agent": {},
    "sandbox": {"allow": []},
    "env": {},
    "skills": {},
    "archive": {"compact": True, "compact_on_accept": False, "keep": True},
}


class Projects(dict):
    """The configured projects, `name -> {repo, branch, mode}`, and the
    operations that change them and their clones."""

    def __init__(self, telos: "Telos", projects: dict):
        super().__init__(projects)
        self.telos = telos

    @staticmethod
    def default_name(url: str) -> str:
        return os.path.basename(url.rstrip("/")).removesuffix(".git")

    def taken(self, name: str) -> bool:
        return not name or name in self or os.path.exists(name)

    def add(self, name: str, url: str, branch: str | None, ro: bool = False) -> None:
        if self.taken(name):
            raise ValueError(f"Project name `{name}` is taken")
        # an ro project without a branch keeps the remote HEAD
        branch = branch or (None if ro else PROJECT_DEFAULT["branch"])
        clone = ["git", "clone", *(["-b", branch] if branch else []), url, name]
        subprocess.run(clone, check=True)
        if branch is None:
            branch = Repo(name).git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        self[name] = {"repo": url, "branch": branch, "mode": "ro" if ro else "rw"}

    def has_extra_rw(self) -> bool:
        """True when a writable project besides `src` exists."""
        return any(
            project["mode"] == "rw" for name, project in self.items() if name != "src"
        )

    def check_removable(self, name: str) -> None:
        """Raise ValueError unless `name` is a project nothing targets."""
        if name == "src" or name not in self:
            raise ValueError(f"`{name}` is not a removable project")
        targeting = [
            task.name
            for board in all_boards(self.telos)
            for task in board.tasks()
            if task.project == name
        ]
        if targeting:
            raise ValueError(f"{name} is targeted by: {', '.join(targeting)}")

    def remove(self, name: str) -> None:
        self.check_removable(name)
        del self[name]
        shutil.rmtree(name, ignore_errors=True)


def config_yaml() -> YAML:
    """Round-trip YAML: keeps the comments and key order of `.telos.yaml`."""
    yml = YAML()
    yml.width = 4096
    return yml


def sync_mapping(target, source):
    """Make `target` hold `source`, editing in place so comments and order stay."""
    for key in [key for key in target if key not in source]:
        del target[key]
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(target.get(key), CommentedMap):
            sync_mapping(target[key], value)
        elif key not in target or target[key] != value:
            target[key] = value
