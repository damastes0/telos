import os
from copy import deepcopy
from dataclasses import dataclass, field
import shutil
import subprocess

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

from .board import (
    BOARD_PARKED_DIR,
    DEFAULT_PROJECT,
    Board,
    all_boards,
)
from .vcs import Vcs

TELOS_DIR = ".telos"
CONFIG_PATH = ".telos/config.yml"
GLOBAL_CONFIG_PATH = "~/.telos.yml"
PROJECTS_PATH = ".telos/projects.yml"
PROJECTS_DIR = "projects"
PROJECT_DEFAULT = {"repo": "", "branch": "develop", "mode": "rw"}


def project_path(name: str) -> str:
    """The clone dir of project `name`: `projects/<name>`."""
    return os.path.join(PROJECTS_DIR, name)


CONFIG_DEFAULT = {
    "agent": {},
    "env": {},
    "skills": {},
    "archive": {"compact": True, "compact_on_accept": False, "keep": True},
}


@dataclass
class SkillSettings:
    agent: str | None = None
    model: str | None = None


@dataclass
class AgentSettings:
    model: str | None = None
    cli: str | None = None


@dataclass
class ArchiveSettings:
    compact: bool
    compact_on_accept: bool
    keep: bool


@dataclass
class Project:
    repo: str
    branch: str
    mode: str


@dataclass
class Config:
    """Typed view of the loaded config dict (settings plus a `project` map);
    absent keys take defaults."""

    archive: ArchiveSettings
    projects: dict[str, Project]
    default_agent: str | None = None
    agents: dict[str, AgentSettings] = field(default_factory=dict)
    skills: dict[str, SkillSettings] = field(default_factory=dict)
    env: dict[str, str] = field(default_factory=dict)

    def agent_settings(self, name: str) -> AgentSettings:
        return self.agents.get(name, AgentSettings())

    @classmethod
    def from_dict(cls, config: dict) -> "Config":
        def fields_of(kind, values):
            known = kind.__dataclass_fields__
            return kind(**{k: v for k, v in (values or {}).items() if k in known})

        def mappings(section):
            """The mapping entries of `section`; a stanza that is not a
            mapping is ignored."""
            return {
                name: values
                for name, values in config.get(section, {}).items()
                if isinstance(values, dict)
            }

        agent = config.get("agent", {})
        return cls(
            default_agent=agent.get("default"),
            agents={n: fields_of(AgentSettings, v) for n, v in mappings("agent").items()},
            skills={n: fields_of(SkillSettings, v) for n, v in mappings("skills").items()},
            env=dict(config.get("env") or {}),
            archive=fields_of(ArchiveSettings, config.get("archive")),
            projects={
                n: fields_of(Project, v)
                for n, v in mappings("project").items()
            },
        )


def deep_merge(base: dict, over: dict) -> dict:
    """A new dict of `base` with `over` on top: nested dicts merge key by key,
    `over` wins for every other value."""
    merged = deepcopy(dict(base))
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def changed(config: dict, initial: dict) -> dict:
    """The keys of `config` that are new or differ from `initial`, nested
    dicts compared key by key."""
    # a deleted key is not reported: drop_missing() handles deletions
    diff = {}
    for key, value in config.items():
        before = initial.get(key)
        if isinstance(value, dict) and isinstance(before, dict):
            nested = changed(value, before)
            if nested:
                diff[key] = nested
        elif key not in initial or before != value:
            diff[key] = value
    return diff


def drop_missing(target: dict, current: dict) -> None:
    """Delete from `target`, in place, every key that `current` no longer has."""
    for key in [key for key in target if key not in current]:
        del target[key]
    for key, value in target.items():
        if isinstance(value, dict) and isinstance(current[key], dict):
            drop_missing(value, current[key])


def migrate_agent_model(config: dict) -> None:
    """The legacy `agent.model` is the claude model."""
    legacy_model = config["agent"].pop("model", None)
    claude = config["agent"].get("claude")
    claude = claude if isinstance(claude, dict) else {}
    if legacy_model and not claude.get("model"):
        config["agent"]["claude"] = {**claude, "model": legacy_model}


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
        return (
            not name
            or name in self
            or os.path.exists(os.path.join(PROJECTS_DIR, name))
            or os.path.exists(name)
        )

    def add(self, name: str, url: str, branch: str | None, ro: bool = False) -> None:
        if self.taken(name):
            raise ValueError(f"Project name `{name}` is taken")
        # an ro project without a branch keeps the remote HEAD
        branch = branch or (None if ro else PROJECT_DEFAULT["branch"])
        path = os.path.join(PROJECTS_DIR, name)
        os.makedirs(PROJECTS_DIR, exist_ok=True)
        clone = ["git", "clone", *(["-b", branch] if branch else []), url, path]
        subprocess.run(clone, check=True)
        if branch is None:
            branch = Vcs(path).git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        self[name] = {"repo": url, "branch": branch, "mode": "ro" if ro else "rw"}

    def has_extra_rw(self) -> bool:
        """True when a writable project besides `main` exists."""
        return any(
            project["mode"] == "rw"
            for name, project in self.items()
            if name != DEFAULT_PROJECT
        )

    def check_removable(self, name: str) -> None:
        """Raise ValueError unless `name` is a project nothing targets."""
        if name == DEFAULT_PROJECT or name not in self:
            raise ValueError(f"`{name}` is not a removable project")
        # parked is not a stage, so all_boards misses it
        boards = all_boards(self.telos) + [Board("parked", BOARD_PARKED_DIR)]
        targeting = [
            task.name
            for board in boards
            for task in board.tasks()
            if task.project == name
        ]
        if targeting:
            raise ValueError(f"{name} is targeted by: {', '.join(targeting)}")

    def remove(self, name: str) -> None:
        self.check_removable(name)
        del self[name]
        shutil.rmtree(project_path(name), ignore_errors=True)


def config_yaml() -> YAML:
    """Round-trip YAML: keeps the comments and key order of the `.telos/` files."""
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
