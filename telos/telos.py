import glob
import jinja2
import json
import os
import shutil
import subprocess
import sys
from .agents import AGENTS
from .board import BOARD_DIR, Board, PRIORITIES, SRC_DIR, STAGES, TYPES
from .config import (
    CONFIG_DEFAULT,
    CONFIG_PATH,
    Config,
    PROJECT_DEFAULT,
    Projects,
    SkillSettings,
    config_yaml,
    migrate_agent_model,
    sync_mapping,
)
from .error import fail
from .vcs import Vcs
from copy import deepcopy
from pathlib import Path
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.constructor import DuplicateKeyError
from ruamel.yaml.error import YAMLError
from types import SimpleNamespace


TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "templates")

TEMPLATES = jinja2.Environment(loader=jinja2.FileSystemLoader(TEMPLATES_DIR))


SPEC_DIR = "spec"


# permissions.allow rules `telos update` merges into .claude/settings.json
CLAUDE_ALLOW = [
    f"{tool}({path})"
    for tool in ("Read", "Write", "Edit", "Glob")
    for path in ("board/**", "spec/**")
] + [
    "Bash(ls board/:*)",
    "Bash(mv board/:*)",
    "Bash(rm -r board/ideas/:*)",
    "Bash(rm -r board/propose/:*)",
    "Bash(telos project)",
    "Bash(telos status)",
    "Bash(telos tree)",
    "Bash(telos next)",
]


SKILLS_DIR = os.path.join(".claude", "skills")


class Telos:
    def __init__(self, agents: dict | None = None, vcs=Vcs):
        """`agents` (name -> Agent) and `vcs` (path -> Vcs) are the seams tests
        replace with fakes."""
        self.agents = AGENTS if agents is None else agents
        self.vcs = vcs
        path = Path(CONFIG_PATH)
        loaded = None
        if path.exists():
            try:
                loaded = config_yaml().load(path.read_text())
            except DuplicateKeyError as error:
                fail(
                    f"{CONFIG_PATH}: {error.problem} at line {error.problem_mark.line + 1}",
                    f"merge the duplicate entries in {CONFIG_PATH} into one",
                )
            except YAMLError as error:
                fail(
                    f"{CONFIG_PATH} is not valid YAML",
                    f"fix the syntax in {CONFIG_PATH}",
                    why=str(error),
                )
            except OSError as error:
                fail(
                    f"cannot read {CONFIG_PATH}",
                    f"check that {CONFIG_PATH} exists and is readable: chmod u+r {CONFIG_PATH}",
                    why=str(error),
                )
        self.loaded = loaded
        # a hand-written config may leave out sections or keys: defaults fill them in
        self.config = deepcopy(CONFIG_DEFAULT)
        for section, values in (loaded or {}).items():
            self.config[section] = {**self.config.get(section, {}), **(values or {})}
        # the legacy top-level `src:` is the `src` project
        legacy = self.config.pop("src", {})
        projects = self.config.setdefault("project", {})
        projects.setdefault("src", legacy)
        # the legacy `agent.model` is the claude model
        migrate_agent_model(self.config)
        self.projects = Projects(
            self,
            {
                name: {**PROJECT_DEFAULT, **(values or {})}
                for name, values in projects.items()
            }
        )
        for name, project in self.projects.items():
            if project["mode"] not in ("rw", "ro"):
                fail(
                    f"project {name}: mode {project['mode']!r} is not valid",
                    f"set project.{name}.mode to rw or ro in {CONFIG_PATH}",
                )
        self.board = SimpleNamespace(
            **{name: Board(name, path) for name, path in STAGES.items()}
        )
        self.src = self.repo("src")

    def repo(self, name: str) -> "Vcs":
        """The checkout of project `name`: `src/` or `<name>/`."""
        return self.vcs(name)

    @property
    def settings(self) -> Config:
        """The typed view of `self.config`, read by the callers below."""
        return Config.from_dict({**self.config, "project": dict(self.projects)})

    def base_branch(self, project: str) -> str:
        return self.settings.projects[project].branch

    def agent(self, skill: str) -> str:
        """Agent for `skill`: its `skills.<skill>.agent`, else `agent.default`,
        else claude."""
        settings = self.settings
        configured = settings.skills.get(skill, SkillSettings()).agent
        return configured or settings.default_agent or "claude"

    def model(self, skill: str) -> str | None:
        """Model for `skill`: its `skills.<skill>.model`, else the model of its
        agent (`agent.<name>.model`), else None (the agent's own default
        model)."""
        settings = self.settings
        configured = settings.skills.get(skill, SkillSettings()).model
        agent_model = settings.agent_settings(self.agent(skill)).model
        return configured or agent_model

    def save(self):
        config = dict(self.config)
        # agent stanzas with no fields would only add noise to the YAML
        config["agent"] = {
            key: value for key, value in config["agent"].items() if value != {}
        }
        config["project"] = dict(self.projects)
        document = self.loaded if self.loaded is not None else CommentedMap()
        sync_mapping(document, config)
        with open(CONFIG_PATH, "w") as file:
            config_yaml().dump(document, file)

    def remove_skills(self):
        """Delete telos-* skills; update re-renders the current ones."""
        for skill_dir in Path(SKILLS_DIR).glob("telos-*"):
            if skill_dir.is_dir():
                shutil.rmtree(skill_dir)

    def update(self) -> int:
        self.migrate_ideas()
        self.migrate_ready()
        self.remove_skills()
        variables = {
            "src_dir": SRC_DIR,
            "spec_dir": SPEC_DIR,
            "skills_dir": SKILLS_DIR,
            **{f"board_{name}_dir": path for name, path in STAGES.items()},
            "board_dir": BOARD_DIR,
            "priorities": PRIORITIES,
            "types": TYPES,
        }
        for name in TEMPLATES.list_templates(filter_func=lambda n: n.endswith(".j2")):
            output = Path(name[:-3])
            if output.parts[0] == "skills":
                # skill templates live outside .claude/ so agents can edit them
                output = Path(".claude", output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(TEMPLATES.get_template(name).render(**variables))
        for path in STAGES.values():
            Path(path).mkdir(parents=True, exist_ok=True)
            Path(path, ".gitkeep").touch()
        merge_claude_allowlist(".claude/settings.json", CLAUDE_ALLOW)
        return 0

    def migrate_ideas(self) -> None:
        """Move idea-only dirs from board/propose to board/ideas; refuses, moving
        nothing, when a name is already in board/ideas."""
        ideas = self.board.ideas
        moving = [task for task in self.board.propose.tasks() if task.is_idea]
        for task in moving:
            if ideas.task(task.name):
                fail(
                    f"cannot move idea {task.name} to {ideas.path}: {ideas.path}/{task.name} already exists",
                    f"rename or remove one of {task.path} or {ideas.path}/{task.name}, then run telos update",
                )
        for task in moving:
            ideas.move(task)

    def migrate_ready(self) -> None:
        """Move the tasks of the old board/todo stage to board/ready and remove
        the old dir; refuses, moving nothing, when a name is already in
        board/ready or the old dir holds anything besides tasks and .gitkeep."""
        old = Path(BOARD_DIR, "todo")
        if not old.is_dir():
            return
        ready = self.board.ready
        moving = Board("todo", str(old)).tasks()
        names = {task.name for task in moving}
        extra = [name for name in os.listdir(old) if name != ".gitkeep" and name not in names]
        if extra:
            fail(
                f"cannot remove {old}: it holds {', '.join(sorted(extra))}",
                "move or remove them, then run telos update",
            )
        for task in moving:
            if ready.task(task.name):
                fail(
                    f"cannot move {task.name} to {ready.path}: {ready.path}/{task.name} already exists",
                    f"rename or remove one of {task.path} or {ready.path}/{task.name}, then run telos update",
                )
        for task in moving:
            ready.move(task)
        Path(old, ".gitkeep").unlink(missing_ok=True)
        old.rmdir()

    def run_skill(
        self,
        name: str,
        *args: str,
        allowed_dirs: list[str] = None,
        interactive: bool = True,
    ) -> None:
        """Run skill `name` in its agent. The agent and model are configured under
        the skill name without the `telos-` prefix, falling back as in
        `Telos.agent` and `Telos.model`."""
        prompt = " ".join([f"/{name}", *filter(None, args)])
        skill = name.removeprefix("telos-")
        agent = self.agent(skill)
        if agent not in self.agents:
            fail(
                f"unknown agent {agent} for {name}",
                f"set the agent to one of {', '.join(self.agents)} in {CONFIG_PATH}",
            )
        # task runs (allowed_dirs) get a sandbox limiting writes only;
        # interactive runs get no sandbox
        cwd = sandbox = None
        if allowed_dirs:
            extra_allow = self.sandbox_allow()
            cwd, settings, dirs = task_sandbox(allowed_dirs, extra_allow)
            sandbox = (settings, dirs, extra_allow)
        headless = not interactive or not sys.stdin.isatty()
        cmd = self.agents[agent].argv(
            prompt, self.model(skill), headless, sandbox, os.getcwd()
        )
        cli = self.settings.agent_settings(agent).cli
        if cli:
            cmd[0] = cli
        subprocess.run(cmd, check=True, env=self.skill_env(), cwd=cwd)

    def sandbox_allow(self) -> list[str]:
        """Extra writable dirs, `sandbox.allow` in .telos.yaml."""
        return [os.path.expanduser(d) for d in self.settings.sandbox_allow]

    def skill_env(self) -> dict[str, str]:
        """os.environ plus the git author/committer read here: the agent's
        sandbox may hide the global git config, so its `git rebase --continue`
        could not commit. The `env:` config entries are added too; the shell wins."""
        env = dict(os.environ)
        for key, value in self.settings.env.items():
            env.setdefault(key, os.path.expanduser(str(value)))
        project = self.repo(".")
        for key, role in (("name", "NAME"), ("email", "EMAIL")):
            value = project.config(f"user.{key}")
            if value:
                env.setdefault(f"GIT_AUTHOR_{role}", value)
                env.setdefault(f"GIT_COMMITTER_{role}", value)
        return env


def merge_claude_allowlist(path: str, rules: list[str]) -> None:
    """Append the missing `rules` to `permissions.allow` in the settings file at
    `path`, creating it if needed. Invalid JSON is left unchanged with a warning."""
    file = Path(path)
    try:
        settings = json.loads(file.read_text()) if file.exists() else {}
        allow = settings.setdefault("permissions", {}).setdefault("allow", [])
        missing = [rule for rule in rules if rule not in allow]
        if not missing:
            return
        allow.extend(missing)
    except (json.JSONDecodeError, AttributeError, TypeError):
        print(f"Warning: {path} is not a usable settings file, left unchanged", file=sys.stderr)
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(settings, indent=2) + "\n")


def task_sandbox(
    allowed_dirs: list[str], extra_allow: list[str]
) -> tuple[str, dict, list[str]]:
    """(cwd, claude settings, resolved dirs) for a task run: network open, any
    command, reads anywhere, writes only in `allowed_dirs` plus `extra_allow`.

    - sandbox allowWrite does not accept globs, so they are resolved here, and
      the resolved dirs are returned for the agent argv too;
    The sandbox always allows writing to cwd, so cwd is the first dir."""
    dirs = []
    for pattern in allowed_dirs:
        dirs += [d for d in sorted(glob.glob(os.path.abspath(pattern))) if os.path.isdir(d)]
    if not dirs:
        fail(
            f"no existing directory for {', '.join(allowed_dirs)}",
            f"create it with mkdir -p {allowed_dirs[0]}",
        )
    extra = [d for d in extra_allow if d not in dirs]
    settings = {
        "sandbox": {
            "enabled": True,
            "autoAllowBashIfSandboxed": True,
            "allowUnsandboxedCommands": False,
            # shortcut: bare "*" opening the network is unverified (claude is
            # not installed where this was built), check on a real run.
            "network": {"allowedDomains": ["*"]},
            "filesystem": {"allowWrite": dirs[1:] + extra},
        }
    }
    return dirs[0], settings, dirs
