import jinja2
import os
import shutil
import subprocess
import tempfile
from .agents import AGENTS
from .board import (
    BOARD_DIR,
    DEFAULT_PROJECT,
    PRIORITIES,
    SRC_DIR,
    STAGES,
    TYPES,
    Board,
    Task,
)
from .config import (
    CONFIG_DEFAULT,
    CONFIG_PATH,
    GLOBAL_CONFIG_PATH,
    PROJECTS_DIR,
    PROJECTS_PATH,
    TELOS_DIR,
    Config,
    changed,
    deep_merge,
    drop_missing,
    PROJECT_DEFAULT,
    Projects,
    SkillSettings,
    config_yaml,
    migrate_agent_model,
    project_path,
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


SKILLS_DIR = os.path.join(".claude", "skills")


class Telos:
    @staticmethod
    def load_yaml(file: str):
        """The round-trip document of YAML file `file`: None when it is
        missing or empty; fails unless the top level is a mapping."""
        path = Path(file).expanduser()
        if not path.exists():
            return None
        try:
            loaded = config_yaml().load(path.read_text())
        except DuplicateKeyError as error:
            fail(
                f"{file}: {error.problem} at line {error.problem_mark.line + 1}",
                f"merge the duplicate entries in {file} into one",
            )
        except YAMLError as error:
            fail(
                f"{file} is not valid YAML",
                f"fix the syntax in {file}",
                why=str(error),
            )
        except OSError as error:
            fail(
                f"cannot read {file}",
                f"check that {file} exists and is readable: chmod u+r {file}",
                why=str(error),
            )
        if loaded is not None and not isinstance(loaded, dict):
            fail(
                f"{file}: top level must be a mapping, got {loaded!r}",
                f"edit the top level of {file}",
            )
        return loaded

    @staticmethod
    def config_sections(file: str, loaded) -> dict:
        """The sections of config document `loaded` from `file`, an empty
        section as {}; fails unless each section is a mapping."""
        sections = {}
        for section, values in (loaded or {}).items():
            if values is not None and not isinstance(values, dict):
                fail(
                    f"{file}: {section} must be a mapping, got {values!r}",
                    f"edit {section} in {file}",
                )
            sections[section] = values or {}
        return sections

    def __init__(self, agents: dict | None = None):
        """`agents` (name -> Agent) is the seam tests replace with fakes."""
        self.agents = AGENTS if agents is None else agents
        self.loaded = self.load_yaml(CONFIG_PATH)
        local = self.config_sections(CONFIG_PATH, self.loaded)
        user = self.config_sections(GLOBAL_CONFIG_PATH, self.load_yaml(GLOBAL_CONFIG_PATH))
        if "project" in user:
            fail(
                f"{GLOBAL_CONFIG_PATH}: project is not allowed, projects are per workspace",
                f"delete project from {GLOBAL_CONFIG_PATH} and add the projects with telos project add",
            )
        # the legacy `agent.model` is the claude model of its own file, so a
        # local legacy model still beats a global agent.claude.model
        user = deep_merge({"agent": {}}, user)
        local = deep_merge({"agent": {}}, local)
        migrate_agent_model(user)
        migrate_agent_model(local)
        # defaults < ~/.telos.yml < .telos/config.yml, local wins per leaf key
        self.config = deep_merge(deep_merge(CONFIG_DEFAULT, user), local)
        # what save() writes back: the local file, defaults filled in, no global values
        self.local_config = deep_merge(CONFIG_DEFAULT, local)
        self.initial_config = deepcopy(self.config)
        self.loaded_projects = self.load_yaml(PROJECTS_PATH)
        projects = self.config["project"] = dict(self.loaded_projects or {})
        # the default project always exists
        projects.setdefault(DEFAULT_PROJECT, {})
        for name, values in projects.items():
            if values is not None and not isinstance(values, dict):
                fail(
                    f"{PROJECTS_PATH}: {name} must be a mapping, got {values!r}",
                    f"edit {name} in {PROJECTS_PATH}",
                )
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
                    f"set {name}.mode to rw or ro in {PROJECTS_PATH}",
                )
        self.board = SimpleNamespace(
            **{name: Board(name, path) for name, path in STAGES.items()}
        )
        self.export_git_identity()

    def export_git_identity(self) -> None:
        """Put the workspace repo's git identity in os.environ, so every git
        commit telos or its agent runs finds an author. The shell wins."""
        workspace = Vcs(".")
        for key, role in (("name", "NAME"), ("email", "EMAIL")):
            value = workspace.config(f"user.{key}")
            if value:
                os.environ.setdefault(f"GIT_AUTHOR_{role}", value)
                os.environ.setdefault(f"GIT_COMMITTER_{role}", value)

    def repo(self, name: str) -> "Vcs":
        """The checkout of project `name`: `projects/<name>/`."""
        return Vcs(project_path(name))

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
        # only what a command changed goes on top: global values stay out, and so
        # does a value a command sets to what it already is (from ~/.telos.yml)
        config = deep_merge(self.local_config, changed(self.config, self.initial_config))
        drop_missing(config, self.config)
        # agent stanzas with no fields would only add noise to the YAML
        config["agent"] = {
            key: value for key, value in config["agent"].items() if value != {}
        }
        # the projects live in their own file
        config.pop("project", None)
        document = self.loaded if self.loaded is not None else CommentedMap()
        sync_mapping(document, config)
        if not isinstance(self.loaded_projects, CommentedMap):
            self.loaded_projects = CommentedMap()
        sync_mapping(self.loaded_projects, dict(self.projects))
        Path(TELOS_DIR).mkdir(exist_ok=True)
        for path, content in ((CONFIG_PATH, document), (PROJECTS_PATH, self.loaded_projects)):
            with open(path, "w") as file:
                config_yaml().dump(content, file)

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
            # the default project's clone in the workspace
            "src_dir": os.path.join(PROJECTS_DIR, DEFAULT_PROJECT),
            # the clone inside a task dir
            "clone_dir": SRC_DIR,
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
            text = TEMPLATES.get_template(name).render(**variables)
            output.write_text(text)
        for path in STAGES.values():
            Path(path).mkdir(parents=True, exist_ok=True)
            Path(path, ".gitkeep").touch()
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
        config: str | None = None,
        task_dir: str | None = None,
    ) -> None:
        """Run skill `name` in its agent from the project root. The agent and
        model are configured under `config`, else the skill name without the
        `telos-` prefix, falling back as in `Telos.agent` and `Telos.model`.

        The session is interactive. With `task_dir` it is unattended instead:
        headless, and able to write only inside that directory."""
        prompt = " ".join([f"/{name}", *filter(None, args)])
        skill = config or name.removeprefix("telos-")
        agent_name = self.agent(skill)
        if agent_name not in self.agents:
            fail(
                f"unknown agent {agent_name} for {name}",
                f"set the agent to one of {', '.join(self.agents)} in {CONFIG_PATH}",
            )
        agent = self.agents[agent_name]
        headless = task_dir is not None
        cmd = agent.argv(prompt, self.model(skill), os.getcwd(), headless)
        cli = self.settings.agent_settings(agent_name).cli
        if cli:
            cmd[0] = cli
        stdin = None
        if headless:
            cmd = sandbox_prefix(task_dir, agent.state_paths) + cmd
            # nobody types: an open stdin pipe must not keep the session waiting
            stdin = subprocess.DEVNULL
        subprocess.run(cmd, check=True, env=self.skill_env(), stdin=stdin)

    def run_stage(self, stage: str, task: Task, *args: str) -> None:
        """Run a `telos run` stage (inprogress, review, rebase) on `task` as the
        `telos-run` skill, configured under the stage name. The session is
        unattended and can write only inside the task's directory."""
        self.run_skill(
            "telos-run",
            stage,
            task.name,
            *args,
            config=stage,
            task_dir=task.path,
        )

    def skill_env(self) -> dict[str, str]:
        """os.environ plus the `env:` config entries; the shell wins."""
        env = dict(os.environ)
        for key, value in self.settings.env.items():
            env.setdefault(key, os.path.expanduser(str(value)))
        return env


def ignore_projects_dir() -> None:
    """Add `projects/` to .gitignore, creating the file when missing."""
    path = Path(".gitignore")
    text = path.read_text() if path.exists() else ""
    entry = f"{PROJECTS_DIR}/"
    if entry in text.splitlines():
        return
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(f"{text}{entry}\n")


def sandbox_prefix(task_dir: str, state_paths: list[str]) -> list[str]:
    """The bwrap argv to put in front of an agent argv: the whole filesystem is
    read-only, except the task dir, the temp dir and the agent's own
    `state_paths`. Reads and the network stay open."""
    if not shutil.which("bwrap"):
        fail(
            f"cannot run the stage for {task_dir}: bwrap is not installed",
            "install bubblewrap (Debian/Ubuntu: sudo apt install bubblewrap); "
            "macOS is not supported",
            why="telos limits the writes of a stage to its task directory with bwrap",
        )
    writable = [tempfile.gettempdir(), task_dir]
    for path in state_paths:
        path = os.path.expanduser(path)
        # an agent that never ran here has no state yet
        if os.path.exists(path):
            writable.append(path)

    # the read-only root comes first: the writable binds are mounted over it
    cmd = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
    for path in writable:
        # realpath: bwrap must get the directory itself, not a symlink to it
        path = os.path.realpath(path)
        cmd += ["--bind", path, path]
    # telos runs git in the clone outside the sandbox: hooks and config must stay
    # unwritable, and these binds must come after the writable task dir bind.
    # shortcut: the agent can still replace the whole .git directory.
    git_dir = os.path.join(task_dir, SRC_DIR, ".git")
    for name in ("config", "hooks"):
        path = os.path.join(git_dir, name)
        if os.path.exists(path):
            path = os.path.realpath(path)
            cmd += ["--ro-bind", path, path]
    # --new-session: the agent cannot push keystrokes into the user's terminal
    return cmd + ["--new-session", "--die-with-parent", "--"]
