import contextlib
import jinja2
import os
import shutil
import subprocess
import tempfile
from .agents import AGENTS
from .board import (
    BOARD_ARCHIVE_DIR,
    BOARD_DIR,
    BOARD_DROPPED_DIR,
    BOARD_PARKED_DIR,
    DEFAULT_PROJECT,
    LEGACY_DEFAULT_PROJECT,
    PRIORITIES,
    PROJECT_FILE,
    SRC_DIR,
    STAGES,
    TYPES,
    Board,
    Task,
)
from .config import (
    CONFIG_DEFAULT,
    CONFIG_PATH,
    LEGACY_CONFIG_PATH,
    PROJECTS_DIR,
    PROJECTS_PATH,
    TELOS_DIR,
    Config,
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
        path = Path(file)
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

    def __init__(self, agents: dict | None = None):
        """`agents` (name -> Agent) is the seam tests replace with fakes."""
        self.agents = AGENTS if agents is None else agents
        # the new layout wins over a legacy .telos.yaml, which is then left alone
        self.legacy = not Path(CONFIG_PATH).exists() and Path(LEGACY_CONFIG_PATH).exists()
        self.settings_file = LEGACY_CONFIG_PATH if self.legacy else CONFIG_PATH
        settings_file = self.settings_file
        self.loaded = self.load_yaml(settings_file)
        # a hand-written config may leave out sections or keys: defaults fill them in
        self.config = deepcopy(CONFIG_DEFAULT)
        for section, values in (self.loaded or {}).items():
            if values is not None and not isinstance(values, dict):
                fail(
                    f"{settings_file}: {section} must be a mapping, got {values!r}",
                    f"edit {section} in {settings_file}",
                )
            self.config[section] = {**self.config.get(section, {}), **(values or {})}
        if self.legacy:
            has_legacy_src = LEGACY_DEFAULT_PROJECT in self.config
            legacy_src = self.config.pop(LEGACY_DEFAULT_PROJECT, {})
            projects = self.config.setdefault("project", {})
            # the legacy top-level `src:` is the default project; without it there is no entry to rename
            if has_legacy_src:
                projects.setdefault(LEGACY_DEFAULT_PROJECT, legacy_src)
            projects_file, key = LEGACY_CONFIG_PATH, "project."
            # seeds .telos/projects.yml on save, so its comments carry over
            self.loaded_projects = (self.loaded or {}).get("project")
        else:
            self.loaded_projects = self.load_yaml(PROJECTS_PATH)
            projects = self.config["project"] = dict(self.loaded_projects or {})
            projects_file, key = PROJECTS_PATH, ""
        # shortcut: old layout before telos update, a `src` entry loads as `main`
        self.entry_conflict = LEGACY_DEFAULT_PROJECT in projects and DEFAULT_PROJECT in projects
        self.entry_renamed = LEGACY_DEFAULT_PROJECT in projects
        if self.entry_renamed:
            legacy_entry = projects.pop(LEGACY_DEFAULT_PROJECT)
            projects.setdefault(DEFAULT_PROJECT, legacy_entry)
            raw = self.loaded_projects
            if isinstance(raw, CommentedMap) and LEGACY_DEFAULT_PROJECT in raw and DEFAULT_PROJECT not in raw:
                # renaming the key in place keeps the entry's comments and position
                position = list(raw).index(LEGACY_DEFAULT_PROJECT)
                raw.insert(position, DEFAULT_PROJECT, raw.pop(LEGACY_DEFAULT_PROJECT))
        # the default project always exists
        projects.setdefault(DEFAULT_PROJECT, {})
        # the legacy `agent.model` is the claude model
        migrate_agent_model(self.config)
        for name, values in projects.items():
            if values is not None and not isinstance(values, dict):
                fail(
                    f"{projects_file}: {key}{name} must be a mapping, got {values!r}",
                    f"edit {key}{name} in {projects_file}",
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
                    f"set {key}{name}.mode to rw or ro in {projects_file}",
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

    def check_entry_conflict(self) -> None:
        """Refuse while both a `src` and a `main` project entry exist: saving
        would drop the `src` one."""
        if self.entry_conflict:
            fail(
                f"cannot rename project {LEGACY_DEFAULT_PROJECT} to {DEFAULT_PROJECT}: "
                f"both are in {self.settings_file}",
                f"remove one of the {LEGACY_DEFAULT_PROJECT} or {DEFAULT_PROJECT} entries "
                f"in {self.settings_file}, then run telos update",
            )

    def save(self):
        self.check_entry_conflict()
        config = dict(self.config)
        # agent stanzas with no fields would only add noise to the YAML
        config["agent"] = {
            key: value for key, value in config["agent"].items() if value != {}
        }
        # the projects live in their own file; this also drops a legacy `project`/`src`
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
        if self.legacy:
            # the new files win from now on, so edits to the old one are ignored
            print(f"{LEGACY_CONFIG_PATH} is no longer read, remove it: git rm {LEGACY_CONFIG_PATH}")

    def migrate_config(self) -> None:
        """Split a legacy .telos.yaml into .telos/config.yml and
        .telos/projects.yml; does nothing when the new layout exists."""
        if not self.legacy:
            return
        # the old file is removed below, so save() has nothing stale to warn about
        self.legacy = False
        self.save()
        # only after both new files are written, so a failed write loses nothing
        Path(LEGACY_CONFIG_PATH).unlink()
        print(
            f"moved {LEGACY_CONFIG_PATH} to {CONFIG_PATH} and {PROJECTS_PATH}, commit the move"
        )

    def migrate_projects(self) -> None:
        """Move the old `./<name>` clones into `projects/<name>` and gitignore
        `projects/`; refuses, moving nothing, when a target already exists."""
        # the legacy default clone `./src` goes to projects/src, migrate_main renames it
        names = [*self.projects, LEGACY_DEFAULT_PROJECT]
        moving = [
            name
            for name in dict.fromkeys(names)
            if os.path.isdir(name) and not os.path.islink(name)
        ]
        for name in moving:
            target = os.path.join(PROJECTS_DIR, name)
            if os.path.exists(target):
                fail(
                    f"cannot move {name}/ to {target}/: {target} already exists",
                    f"remove one of {name}/ or {target}/, then run telos update",
                )
        os.makedirs(PROJECTS_DIR, exist_ok=True)
        for name in moving:
            target = os.path.join(PROJECTS_DIR, name)
            old_origin = os.path.abspath(name)
            shutil.move(name, target)
            print(f"moved {name}/ to {target}/")
            self.repoint_task_clones(old_origin, os.path.abspath(target))
        ignore_projects_dir()

    def check_main_targets(self) -> None:
        """Refuse while a target of `migrate_main` already exists; runs before
        any migration writes, so a refusal changes nothing."""
        # the legacy `./src` clone is moved to projects/src first, then renamed
        has_old_clone = os.path.isdir(LEGACY_DEFAULT_PROJECT) and not os.path.islink(LEGACY_DEFAULT_PROJECT)
        old_clone = LEGACY_DEFAULT_PROJECT if has_old_clone else os.path.join(PROJECTS_DIR, LEGACY_DEFAULT_PROJECT)
        new_clone = os.path.join(PROJECTS_DIR, DEFAULT_PROJECT)
        old_features = os.path.join(SPEC_DIR, LEGACY_DEFAULT_PROJECT, "features")
        new_features = os.path.join(SPEC_DIR, DEFAULT_PROJECT, "features")
        for old, new in ((old_clone, new_clone), (old_features, new_features)):
            if os.path.exists(old) and os.path.exists(new):
                fail(
                    f"cannot move {old}/ to {new}/: {new} already exists",
                    f"remove one of {old}/ or {new}/, then run telos update",
                )

    def migrate_main(self) -> None:
        """Rename the default project from `src` to `main`: its config entry,
        its clone, the `project.md` files and its features dir."""
        old_clone = os.path.join(PROJECTS_DIR, LEGACY_DEFAULT_PROJECT)
        new_clone = os.path.join(PROJECTS_DIR, DEFAULT_PROJECT)
        old_features = os.path.join(SPEC_DIR, LEGACY_DEFAULT_PROJECT, "features")
        new_features = os.path.join(SPEC_DIR, DEFAULT_PROJECT, "features")
        if self.entry_renamed:
            self.save()
            print(f"renamed project {LEGACY_DEFAULT_PROJECT} to {DEFAULT_PROJECT} in {PROJECTS_PATH}")
        if os.path.isdir(old_clone):
            shutil.move(old_clone, new_clone)
            print(f"moved {old_clone}/ to {new_clone}/")
            self.repoint_task_clones(os.path.abspath(old_clone), os.path.abspath(new_clone))
        board_dirs = [task_board.path for task_board in vars(self.board).values()]
        board_dirs += [BOARD_PARKED_DIR, BOARD_DROPPED_DIR, BOARD_ARCHIVE_DIR]
        for board_dir in board_dirs:
            for task in Board(os.path.basename(board_dir), board_dir).tasks():
                project_file = Path(task.path, PROJECT_FILE)
                if project_file.is_file() and project_file.read_text().strip() == LEGACY_DEFAULT_PROJECT:
                    project_file.write_text(f"{DEFAULT_PROJECT}\n")
                    print(f"set project of {task.path} to {DEFAULT_PROJECT}")
        if os.path.isdir(old_features):
            os.makedirs(os.path.dirname(new_features), exist_ok=True)
            shutil.move(old_features, new_features)
            # an empty spec/src would only be left behind
            with contextlib.suppress(OSError):
                os.rmdir(os.path.dirname(old_features))
            print(f"moved {old_features}/ to {new_features}/, commit the move")

    def repoint_task_clones(self, old_origin: str, new_origin: str) -> None:
        """Task clones were cloned from the old path: point their origin at the new one."""
        for clone_dir in Path(BOARD_DIR).glob(f"*/*/{SRC_DIR}"):
            clone = Vcs(str(clone_dir))
            if not clone.exists():
                continue
            if clone.git("remote", "get-url", "origin").stdout.strip() == old_origin:
                clone.git("remote", "set-url", "origin", new_origin, check=True)
                print(f"pointed {clone_dir} at {new_origin}")

    def remove_skills(self):
        """Delete telos-* skills; update re-renders the current ones."""
        for skill_dir in Path(SKILLS_DIR).glob("telos-*"):
            if skill_dir.is_dir():
                shutil.rmtree(skill_dir)

    def update(self) -> int:
        # before any migration writes, so a refusal changes nothing
        self.check_entry_conflict()
        self.check_main_targets()
        self.migrate_config()
        self.migrate_projects()
        self.migrate_main()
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
            if output == Path("AGENTS.md") and output.exists():
                text = self.with_telos_line(output.read_text(), text)
            output.write_text(text)
        for path in STAGES.values():
            Path(path).mkdir(parents=True, exist_ok=True)
            Path(path, ".gitkeep").touch()
        return 0

    @staticmethod
    def with_telos_line(existing: str, rendered: str) -> str:
        """The user's AGENTS.md, with the template's telos line appended if missing."""
        marker = f"read `{SPEC_DIR}/telos.md`"
        if marker in existing:
            return existing
        line = next(line for line in rendered.splitlines() if marker in line)
        if not existing.strip():
            return rendered
        if not existing.endswith("\n"):
            existing += "\n"
        return f"{existing}\n{line}\n"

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
                f"set the agent to one of {', '.join(self.agents)} in {self.settings_file}",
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
