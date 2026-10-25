import argparse
import glob
import graphlib
import importlib.metadata
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
import jinja2
from ruamel.yaml.constructor import DuplicateKeyError
from ruamel.yaml.error import YAMLError
from ruamel.yaml.comments import CommentedMap
from collections import Counter
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import NoReturn

from .agents import AGENTS
from .error import fail, report
from .board import (
    ARCHIVED_FILE,
    BLOCKED_FILE,
    BOARD_ARCHIVE_DIR,
    BOARD_DIR,
    BOARD_DROPPED_DIR,
    DEPENDENCIES_FILE,
    DESCRIPTION_FILE,
    IDEA_FILE,
    ORIGIN_DIR,
    PRIORITIES,
    PRIORITY_FILE,
    PROJECT_FILE,
    REJECT_FILE,
    SRC_DIR,
    STAGES,
    TYPE_FILE,
    TYPES,
    Board,
    Task,
    all_boards,
)
from .config import (
    CONFIG_DEFAULT,
    CONFIG_PATH,
    PROJECT_DEFAULT,
    Config,
    Projects,
    SkillSettings,
    config_yaml,
    migrate_agent_model,
    sync_mapping,
)
from .vcs import Repo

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
    "Bash(rm -r board/propose/:*)",
    "Bash(telos project)",
    "Bash(telos status)",
    "Bash(telos tree)",
    "Bash(telos next)",
]

# agent sessions one task may use per `telos run`: ~3 inprogress/review rounds
MAX_TASK_RUNS = 6

# ANSI codes for telos run's own status lines, by kind
COLORS = {"start": "1;36", "forward": "32", "back": "33", "stop": "31"}

# commands that also exist as chat skills, named in `next:` hints
SKILL_COMMANDS = {"propose", "plan", "ready", "run", "unblock"}
# written by `telos accept` once the branch is merged: `telos merge` then only archives
MERGED_MARKER = "merged"
# an archived task whose requirements `telos compact` has yet to fold in
COMPACT_PENDING_MARKER = "compact_pending"
SKILLS_DIR = os.path.join(".claude", "skills")


def hint_command(cmd, arg):
    hint = f"telos {cmd} {arg}"
    if cmd in SKILL_COMMANDS:
        hint += f"  (or /telos-{cmd} {arg} in chat)"
    return hint


def next_hint(cmd, arg):
    return f"next: {hint_command(cmd, arg)}"


def select_menu(
    options: list[str],
    prompt: str = "Choose one",
    allow_none: bool = False,
    default: str | None = None,
    labels: list[str] | None = None,
) -> str | None:
    """Numbered pick from `options`; with allow_none the last entry is None.

    `labels`, when given, are printed instead of `options` (same order); the
    return value is still an entry of `options`.
    """
    if not options:
        return None
    if len(options) == 1 and not allow_none:
        return options[0]

    none_entry = ["None"] if allow_none else []
    names = options + none_entry
    shown = (labels or options) + none_entry
    # `default` is an option name, or "None" for the None entry (needs allow_none)
    default_idx = names.index(default) + 1 if default in names else 1
    print(prompt)
    for i, text in enumerate(shown, 1):
        print(f"  {i}. {text}")
    while True:
        choice = input(f"[1-{len(names)}] (default {default_idx}): ").strip()
        if not choice:
            choice = str(default_idx)
        if choice.isdigit() and 1 <= int(choice) <= len(names):
            idx = int(choice) - 1
            return None if allow_none and idx == len(options) else options[idx]
        print(f"Invalid choice, enter a number between 1 and {len(names)}.")


class Telos:
    def __init__(self, agents: dict | None = None, vcs=Repo):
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
        # existing callers read the src project through config["src"]
        self.config["src"] = self.projects["src"]
        self.board = SimpleNamespace(
            **{name: Board(name, path) for name, path in STAGES.items()}
        )
        self.src = self.repo("src")

    def repo(self, name: str) -> "Repo":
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
        config = {key: value for key, value in self.config.items() if key != "src"}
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


def build_plan(telos: "Telos") -> list[tuple[Board, Task]]:
    """Order the ready active tasks in the sequence `telos run` will execute them."""
    active_boards = [telos.board.review, telos.board.inprogress, telos.board.todo]
    dependencies_tree(telos.board.done, *active_boards)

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
        1. board: review, inprogress, todo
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


def no_such_task(slug: str) -> NoReturn:
    fail(f"task {slug} does not exist", "list the tasks with telos tree")


def no_selection(retry: str) -> NoReturn:
    fail("no task selected", f"run {retry}")


def get_task(board: Board, slug: str) -> Task:
    if (task := board.task(slug)) is None:
        no_such_task(slug)
    return task


def find_task(boards: list[Board], slug: str) -> tuple[Board, Task] | None:
    """The first of `boards` holding task `slug`, with the task."""
    for board in boards:
        if task := board.task(slug):
            return board, task
    return None


def rank(task: Task) -> tuple[int, int]:
    """Sort key shared by run and menu order: priority (0 first), then type
    in TYPES order; a missing or unknown value goes last."""
    priority_rank = len(PRIORITIES) if task.priority is None else task.priority
    type_rank = list(TYPES).index(task.type) if task.type in TYPES else len(TYPES)
    return priority_rank, type_rank


def menu_order(tasks: list[Task]) -> list[Task]:
    """Tasks in pick-menu order: priority, then type, then name; missing parts last."""
    return sorted(tasks, key=lambda task: (*rank(task), task.name))


def task_details(task: Task) -> str:
    """Priority and type as `P1 feature`; absent parts are left out."""
    details = []
    if task.priority is not None:
        details.append(f"P{task.priority}")
    if task.type:
        details.append(task.type)
    return " ".join(details)


def menu_label(task: Task) -> str:
    """Readable pick-menu entry: `dict_cli  [P1 feature]`; absent parts are left out."""
    name = task.name
    details = task_details(task)
    return f"{name}  [{details}]" if details else name


def proposal_menu(tasks: list[Task]) -> tuple[list[Task], list[str]]:
    """Proposals in menu order, idea first and revisited last, with `(state)` labels."""
    states = ["idea", "proposed", "revisited"]
    ordered = sorted(menu_order(tasks), key=lambda t: states.index(t.proposal_state))
    labels = [f"{menu_label(t)}  ({t.proposal_state})" for t in ordered]
    return ordered, labels


def choose_task(
    board: Board | None = None,
    *,
    prompt: str = "Choose a task",
    allow_none: bool = False,
    default: str | None = None,
    tasks: list[Task] | None = None,
) -> str | None:
    ordered = menu_order(board.tasks() if tasks is None else tasks)
    return select_menu(
        [task.name for task in ordered],
        prompt,
        allow_none=allow_none,
        default=default,
        labels=[menu_label(task) for task in ordered],
    )


def print_dependency_tree(
    dependencies_tree: dict[str, dict[str, dict[str, str]]],
    tasks: dict[str, Task],
) -> None:
    def sorted_slugs(slugs):
        return [task.name for task in menu_order([tasks[slug] for slug in slugs])]

    def print_tree(board_name, task_name, shown_board, prefix):
        details = task_details(tasks[task_name])
        details = f"  [{details}]" if details else ""
        board = f" [{board_name}]" if board_name != shown_board else ""
        blocked = " (blocked)" if tasks[task_name].is_blocked else ""
        state = f" ({tasks[task_name].proposal_state})" if board_name == "propose" else ""
        print(f"{prefix}{task_name}{details}{board}{blocked}{state}")
        deps = dependencies_tree.get(board_name, {}).get(task_name, {})
        for dep in sorted_slugs(deps):
            print_tree(deps[dep], dep, shown_board, prefix + "    ")

    first = True
    for board_name, board_tasks in dependencies_tree.items():
        if not board_tasks:
            continue
        if not first:
            print()
        first = False
        print(board_name)
        depended_on = {d for deps in board_tasks.values() for d in deps}
        top_level = [name for name in board_tasks if name not in depended_on]
        for task_name in sorted_slugs(top_level):
            print_tree(board_name, task_name, board_name, "    ")


def detect_agents() -> list[str]:
    """Registered agent CLIs found on PATH."""
    return [agent for agent in AGENTS if shutil.which(agent)]


def choose_agents(detected: list[str]) -> tuple[list[str], str | None]:
    """The agents to configure and the default one; asks when several are found."""
    if len(detected) < 2:
        return detected, (detected[0] if detected else None)
    names = ", ".join(detected)
    answer = input(f"Agents to add ({names}) [all]: ").replace(",", " ").split()
    chosen = [agent for agent in detected if agent in answer] or detected
    default = chosen[0]
    if len(chosen) > 1:
        reply = input(f"Default agent ({', '.join(chosen)}) [{default}]: ").strip()
        default = reply if reply in chosen else default
    return chosen, default


def add_agents(telos: "Telos", agents: list[str]) -> None:
    """Give each agent an `agent.<name>` stanza (naming its CLI) unless it has one."""
    for agent in agents:
        if not telos.config["agent"].get(agent):
            telos.config["agent"][agent] = {"cli": agent}


def cmd_init(args):
    telos = Telos()
    telos.projects["src"].update(repo=args.repo, branch=args.branch)
    if args.repo:
        subprocess.run(
            ["git", "clone", "-b", args.branch, args.repo, SRC_DIR], check=True
        )
    chosen, default = choose_agents(detect_agents())
    if default:
        telos.config["agent"]["default"] = default
        add_agents(telos, chosen)
    telos.update()
    telos.save()

    telos.run_skill("telos-init")


def cmd_rules(args):
    return Telos().run_skill("telos-rules")


def read_experts() -> dict[str, str]:
    """Experts of spec/experts.md as {name: line}, in file order."""
    path = os.path.join(SPEC_DIR, "experts.md")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        lines = [line.rstrip("\n") for line in f if line.strip()]
    return {line.split(":", 1)[0].strip(): line for line in lines}


def cmd_experts(args):
    if args.action == "hire":
        return Telos().run_skill("telos-experts-hire")
    if args.action == "hr":
        return Telos().run_skill("telos-experts-hr")
    experts = read_experts()
    if args.action == "speak":
        name = args.expert
        if name is None:
            if not experts:
                fail("no experts yet", "run telos experts hire")
            name = select_menu(list(experts), "Choose an expert to talk to", allow_none=True)
            if name is None:
                return 0
        elif name not in experts:
            if not experts:
                fail(f"no expert {name}", "run telos experts hire")
            fail(
                f"no expert {name}",
                f"telos experts speak {next(iter(experts))}",
                why=f"experts: {', '.join(experts)}",
            )
        Telos().run_skill("telos-experts-speak", name)
        return 0
    if args.action != "fire":
        for line in experts.values():
            name, directory = line.split(":", 1)
            print(f"{name.strip()}: {directory.strip()}")
        return 0

    options = list(experts)
    if len(options) > 1:
        options = ["All", *options]
    pick = select_menu(options, "Choose an expert to fire", allow_none=True)
    if pick is None:
        return 0
    fired = list(experts) if pick == "All" else [pick]
    kept = [line for name, line in experts.items() if name not in fired]
    # the spec/experts/<expert>/ directories are kept
    with open(os.path.join(SPEC_DIR, "experts.md"), "w") as f:
        f.write("".join(f"{line}\n" for line in kept))
    print(f"fired {', '.join(fired)}; their directories are kept")
    return 0


def cmd_project(args):
    telos = Telos()
    if args.action == "add":
        name = args.name or telos.projects.default_name(args.url)
        if args.name and telos.projects.taken(name):
            fail(f"project name {name} is taken", f"telos project add {args.url} --name <other-name>")
        while telos.projects.taken(name):
            name = input(f"Project name `{name}` is taken, enter another: ").strip()
        first_extra_rw = not args.ro and not telos.projects.has_extra_rw()
        telos.projects.add(name, args.url, args.branch, ro=args.ro)
        telos.save()
        if first_extra_rw:
            split_features(telos)
        print(f"added project {name} ({telos.projects[name]['mode']})")
    elif args.action == "remove":
        try:
            telos.projects.check_removable(args.name)
        except ValueError as error:
            message = str(error)
            _, _, targeting = message.partition(" is targeted by: ")
            if targeting:
                fail(message, f"telos drop {targeting.split(', ')[0]}")
            fail(message, "list the projects with telos project")
        if not ask_yes(f"Remove project {args.name} and delete ./{args.name}/? [y/N] "):
            print("nothing removed")
            return 1
        telos.projects.remove(args.name)
        telos.save()
    else:
        for name, project in telos.settings.projects.items():
            print(f"{name}  {project.repo}  {project.branch}  {project.mode}")
    return 0


def features_dir(telos: "Telos", project: str) -> str:
    """spec/<project>/features once a second rw project exists, else spec/features."""
    if telos.projects.has_extra_rw():
        return os.path.join(SPEC_DIR, project, "features")
    return os.path.join(SPEC_DIR, "features")


def split_features(telos: "Telos") -> None:
    """Move spec/features to spec/src/features when the first extra rw project is added."""
    old = os.path.join(SPEC_DIR, "features")
    new = os.path.join(SPEC_DIR, "src", "features")
    if not os.path.isdir(old) or os.path.exists(new):
        return
    os.makedirs(os.path.dirname(new), exist_ok=True)
    shutil.move(old, new)
    print(f"moved {old}/ to {new}/, commit the move")


def cmd_update(args):
    telos = Telos()
    detected = detect_agents()
    # agents installed since init are added; an existing default is kept
    add_agents(telos, detected)
    if detected and not telos.config["agent"].get("default"):
        telos.config["agent"]["default"] = detected[0]
    telos.save()
    return telos.update()


def cmd_idea(args):
    telos = Telos()
    propose = telos.board.propose
    words = args.description or []
    cmd, rest = (words[0], words[1:]) if words else (None, [])

    if cmd == "ls":
        for task in propose.tasks():
            if task.is_idea:
                print(task.name)
        return 0

    if cmd == "show":
        if len(rest) > 1:
            fail("telos idea show takes one slug", "run telos idea show <slug>")
        slug = (
            rest[0]
            if rest
            else choose_task(propose, tasks=propose.ideas())
            or no_selection("telos idea show <slug>")
        )
        task = get_task(propose, slug)
        if not (idea := task._read(IDEA_FILE)):
            fail(
                f"{task.name} has no {IDEA_FILE}",
                f"run telos idea ls, or telos propose {task.name}",
            )
        print(idea)
        return 0

    if not words:
        return telos.run_skill("telos-idea")

    return telos.run_skill(
        "telos-idea",
        " ".join(words),
        allowed_dirs=[propose.path],
        interactive=False,
    )


def cmd_propose(args):
    telos = Telos()
    words = args.description or []

    if words:
        text = " ".join(words)
        existing = telos.board.propose.task(text)
        if existing and existing.is_proposal:
            print(f"revisiting proposal `{text}`")
        elif existing:
            print(f"proposing idea `{text}`")
        else:
            print("new task from description")
        return telos.run_skill("telos-propose", text)

    propose = telos.board.propose
    ordered, labels = proposal_menu(propose.tasks())
    if slug := select_menu(
        [t.name for t in ordered],
        "Choose a task",
        allow_none=True,
        default="None",
        labels=labels,
    ):
        return telos.run_skill("telos-propose", slug)

    return telos.run_skill("telos-propose")


def run_skill_for_new_tasks(
    telos: "Telos", board, skill: str, *args, listing=Board.tasks
) -> list[str]:
    """Run a skill; return the tasks `listing(board)` shows that are new."""
    before = {task.name for task in listing(board)}
    telos.run_skill(skill, *args)
    return [task.name for task in listing(board) if task.name not in before]


def chain_to_plan(telos: "Telos", description: str) -> list[str]:
    """Propose a task from `description`, then plan it into the backlog.

    Returns the new backlog task names; empty when a stage produced nothing.
    """
    board = telos.board
    proposed = run_skill_for_new_tasks(
        telos,
        board.propose,
        "telos-propose",
        description,
        listing=Board.proposals,
    )
    if not proposed:
        report(
            "propose stopped, no task created",
            hint_command("propose", f'"{description}"'),
        )
        return []

    planned = []
    for slug in proposed:
        new = run_skill_for_new_tasks(telos, board.backlog, "telos-plan", slug)
        if not new:
            report(
                f"plan stopped, task left in board/propose/{slug}",
                hint_command("plan", slug),
            )
            return planned
        planned.extend(new)
    return planned


def cmd_plan(args):
    telos = Telos()

    text = " ".join(args.slug or [])
    propose = telos.board.propose
    if text and not propose.task(text):
        return 0 if chain_to_plan(telos, text) else 1

    slug = text
    if not slug:
        ordered, labels = proposal_menu(propose.proposals())
        slug = select_menu(
            [t.name for t in ordered], "Choose a task", allow_none=True, labels=labels
        )
        if slug is None:
            no_selection("telos plan <slug>")

    if get_task(propose, slug).is_idea:
        fail(
            f"{slug} is a raw idea, not a proposal",
            hint_command("propose", slug),
        )
    code = telos.run_skill("telos-plan", slug)
    # the planner writes project.md per subtask: refuse unplannable targets
    bad = False
    for task in telos.board.backlog.tasks():
        if problem := check_target(telos, task, "plan"):
            report(*problem)
            bad = True
    return code or int(bad)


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


def check_not_in(verb: str, task: Task, names: list[str], target: str) -> None:
    """Fail when any of `names` already exists in `target`: the reason `task`
    cannot be moved there."""
    taken = [name for name in names if os.path.exists(os.path.join(target, name))]
    if taken:
        fail(
            f"cannot {verb} {task.name}: {', '.join(taken)} already in {target}",
            f"rename or remove {os.path.join(target, taken[0])}, then retry",
        )


def pop_task(telos: "Telos", task: Task) -> int:
    """Move a todo task and the todo tasks depending on it back to backlog."""
    found = dependents({task.name}, active_boards(telos))

    past_todo = [
        (board, other) for board, other in found if board is not telos.board.todo
    ]
    if past_todo:
        blockers = ", ".join(f"{other.name} ({board.name})" for board, other in past_todo)
        fail(
            f"cannot unready {task.name}: {blockers} depend on it and are past todo",
            f"telos drop {past_todo[0][1].name}",
            why="moving it back would strand tasks that already started",
        )

    backlog = telos.board.backlog
    moves = [other for _, other in found] + [task]
    check_not_in("unready", task, [moved.name for moved in moves], backlog.path)

    for moved in moves:
        backlog.move(moved)
        print(f"{moved.name}: todo -> {backlog.name}")
    return 0


def cmd_unready(args):
    telos = Telos()

    slug = args.slug or ""
    if not slug and (slug := choose_task(telos.board.todo, allow_none=True)) is None:
        no_selection("telos unready <slug>")

    return pop_task(telos, get_task(telos.board.todo, slug))


def plan_move(
    telos: "Telos",
    verb: str,
    task: Task,
    board: Board,
    boards: list[Board],
    target: str,
) -> list[tuple[Board, Task]]:
    """The task and its dependents to move to `target`; fails when one is being
    merged or already lives in `target`."""
    moves = [(board, task)] + dependents({task.name}, boards)
    names = [moved.name for _, moved in moves]

    merging = merging_task(telos)
    if merging and merging.name in names:
        fail(
            f"cannot {verb} {task.name}: {merging.name} is being merged in "
            f"{merging.project}/",
            'run telos reject "<reason>" first',
        )

    check_not_in(verb, task, names, target)
    return moves


def ask_yes(prompt: str) -> bool:
    """A y/N question; closed stdin counts as no."""
    try:
        answer = input(prompt)
    except EOFError:
        answer = ""
    return answer.strip().lower() in ("y", "yes")


def move_tasks(
    telos: "Telos",
    moves: list[tuple[Board, Task]],
    target: str,
    label: str,
    delete_branches: bool = False,
) -> None:
    """Remove each task's src clone (and branch), then move it to `target`."""
    target_board = Board(label, target)
    for from_board, moved in moves:
        moved.src.remove()
        repo = telos.repo(moved.project)
        if delete_branches and repo.exists() and repo.has_branch(moved.name):
            repo.git("branch", "-D", moved.name, check=True)
        target_board.move(moved)
        print(f"{moved.name}: {from_board.name} -> {label}")


def drop_task(telos: "Telos", task: Task, board: Board) -> int:
    """Move a task and every task depending on it, from any board, to board/dropped."""
    moves = plan_move(telos, "drop", task, board, all_boards(telos), BOARD_DROPPED_DIR)

    if len(moves) > 1:
        print(f"{task.name} has dependents that will be dropped too:")
        for dependent_board, dependent in moves[1:]:
            print(f"  {dependent.name} ({dependent_board.name})")
        if not ask_yes("drop them all? [y/N] "):
            print("nothing dropped")
            return 1

    move_tasks(telos, moves, BOARD_DROPPED_DIR, "dropped")
    return 0


def cmd_drop(args):
    telos = Telos()
    boards = all_boards(telos)

    slug = args.slug or ""
    if not slug:
        tasks = [task for board in boards for task in board.tasks()]
        if (slug := choose_task(tasks=tasks, allow_none=True)) is None:
            no_selection("telos drop <slug>")

    found = find_task(boards, slug)
    if found is None:
        no_such_task(slug)
    board, task = found
    return drop_task(telos, task, board)


def revisit_boards(telos: "Telos") -> list[Board]:
    """Boards a task can be revisited from, in stage order."""
    board = telos.board
    return [board.backlog, board.todo, board.inprogress, board.review, board.done]


def siblings(telos: "Telos", task: Task) -> list[tuple[Board, Task]]:
    """The tasks planned from the same proposal as `task` (itself included),
    followed by the tasks depending on any of them."""
    boards = revisit_boards(telos)
    found = [
        (board, other)
        for board in boards
        for other in board.tasks()
        if other.origin == task.origin
    ]
    found += dependents({other.name for _, other in found}, boards)
    unique = {other.name: (board, other) for board, other in found}
    return list(unique.values())


def confirm_revisit(
    telos: "Telos", groups: dict[str, list[tuple[Board, Task]]], always_ask: bool
) -> bool:
    """List the tasks in `groups` (heading -> tasks) and the src clones and
    branches revisiting them deletes, then ask y/N. Without `always_ask`, a
    lone task with nothing to delete is not asked about."""
    moves = [move for group in groups.values() for move in group]
    clones = [task.src.path for _, task in moves if os.path.isdir(task.src.path)]
    branches = []
    for _, task in moves:
        repo = telos.repo(task.project)
        if repo.exists() and repo.has_branch(task.name):
            branches.append((repo.path, task.name))
    if not always_ask and len(moves) == 1 and not clones and not branches:
        return True

    for heading, group in groups.items():
        if group:
            print(heading)
            for board, task in group:
                print(f"  {task.name} ({board.name})")
    if clones:
        print("clones to delete:")
        for clone in clones:
            print(f"  {clone}")
    if branches:
        print("branches to delete:")
        for path, name in branches:
            print(f"  {name} (in {path})")
    print("their code changes are lost")
    if ask_yes("revisit? [y/N]: "):
        return True
    print("nothing moved")
    return False


def revisit_origin(telos: "Telos", task: Task) -> int:
    """Move every subtask of the proposal `task` was planned from back to
    propose as that one proposal, deleting their src clones and branches."""
    propose = telos.board.propose
    origin = task.origin
    found = siblings(telos, task)
    merged = [(b, t) for b, t in found if t.origin == origin]
    separate = [(b, t) for b, t in found if t.origin != origin]

    in_done = [t.name for b, t in merged if b is telos.board.done]
    if in_done:
        fail(
            f"cannot revisit {task.name}: tasks of {origin} are done: {', '.join(in_done)}",
            f"run telos merge {in_done[0]}",
        )

    names = [origin] + [t.name for _, t in separate]
    check_not_in("revisit", task, names, propose.path)

    merging = merging_task(telos)
    if merging and merging.name in [t.name for _, t in found]:
        fail(
            f"cannot revisit {task.name}: {merging.name} is being merged in "
            f"{merging.project}/",
            'run telos reject "<reason>" first',
        )

    groups = {
        f"tasks to merge into propose/{origin}:": merged,
        "tasks to move to propose on their own:": separate,
    }
    if not confirm_revisit(telos, groups, always_ask=True):
        return 0

    target = os.path.join(propose.path, origin)
    subtasks = os.path.join(target, "subtasks")
    shutil.copytree(
        os.path.join(task.path, ORIGIN_DIR, origin), target, dirs_exist_ok=True
    )
    for _, merged_task in merged:
        shutil.rmtree(os.path.join(merged_task.path, ORIGIN_DIR))
    move_tasks(telos, merged, subtasks, f"propose/{origin}", delete_branches=True)

    shipped = sorted(
        archived.name
        for archived in Board("archive", BOARD_ARCHIVE_DIR).tasks()
        if archived.origin == origin
    )
    if shipped:
        Path(target, ARCHIVED_FILE).write_text("\n".join(shipped) + "\n")

    move_tasks(telos, separate, propose.path, propose.name, delete_branches=True)
    print(next_hint("propose", origin))
    return 0


def revisit_task(telos: "Telos", task: Task, board: Board) -> int:
    """Move a task and every task depending on it back to propose, deleting
    their src clones and branches."""
    if task.origin:
        return revisit_origin(telos, task)

    propose = telos.board.propose
    moves = plan_move(
        telos, "revisit", task, board, revisit_boards(telos), propose.path
    )

    groups = {"tasks to move to propose:": moves}
    if not confirm_revisit(telos, groups, always_ask=False):
        return 0

    move_tasks(telos, moves, propose.path, propose.name, delete_branches=True)
    print(next_hint("propose", task.name))
    return 0


def cmd_revisit(args):
    telos = Telos()
    propose = telos.board.propose
    boards = revisit_boards(telos)

    slug = args.slug
    if not slug:
        entries = []
        for board in boards:
            entries += [(board, t) for t in menu_order(board.tasks())]
        if not entries:
            print("nothing to revisit")
            return 0
        slug = select_menu(
            [t.name for _, t in entries],
            "Choose a task to revisit",
            allow_none=True,
            labels=[f"{menu_label(t)}  ({b.name})" for b, t in entries],
        )
        if slug is None:
            return 0

    if propose.task(slug):
        print(f"{slug} is already in propose")
        print(next_hint("propose", slug))
        return 0
    if found := find_task(boards, slug):
        board, task = found
        return revisit_task(telos, task, board)
    if os.path.isdir(os.path.join(BOARD_ARCHIVE_DIR, slug)):
        fail(
            f"task {slug} is archived and cannot be revisited",
            "create a new task with telos idea",
        )
    no_such_task(slug)


def settle_steps(
    telos: "Telos", project: str = "src", allow_todo: bool = False
) -> list[str]:
    """What the user has to do before a project's clone is settled, one hint
    per issue."""
    base = telos.base_branch(project)
    repo = telos.repo(project)
    if not repo.exists():
        return []

    steps = []
    # merges only happen in src, so another project is never mid-merge
    merging = merging_task(telos) if project == "src" else None
    if merging:
        steps.append(
            f"{merging.name} is being merged in {repo.path}/: run `telos accept` "
            'or `telos reject "<reason>"`'
        )
    elif not repo.is_clean():
        steps.append(f"commit or discard the uncommitted changes in {repo.path}/")

    active = active_boards(telos)
    for branch in repo.unmerged_branches(base):
        if merging and merging.name == branch:
            continue
        # a todo task just waits, `telos-ready` stacks the new task on it
        if allow_todo and telos.board.todo.task(branch):
            continue
        if telos.board.done.task(branch):
            steps.append(f"branch {branch}: run `telos merge {branch}`")
        elif any(board.task(branch) for board in active):
            steps.append(
                f"branch {branch}: task is still active, run `telos run` "
                f"until it is done, then `telos merge {branch}`"
            )
        else:
            steps.append(
                f"branch {branch}: no task on the board, merge it or delete it "
                f"in {repo.path}/ (git branch -D {branch})"
            )
    return steps


def cmd_ready(args):
    telos = Telos()

    if steps := settle_steps(telos, allow_todo=True):
        fail(
            "cannot move a new task to todo: not everything is done, merged and clean",
            "; ".join(steps),
        )

    def run_add(slug):
        backlog = telos.board.backlog
        named = backlog.tasks() if slug == "all" else [get_task(backlog, slug)]
        for task in named:
            if problem := check_target(telos, task, "ready"):
                fail(*problem)
        return telos.run_skill("telos-ready", slug)

    text = " ".join(args.slug or [])
    if text and not telos.board.backlog.task(text):
        stem = text.lower().removesuffix("s")
        near = [
            task.name
            for task in telos.board.backlog.tasks()
            if task.name.lower().removesuffix("s") == stem
        ]
        if len(near) == 1:
            fail(f"no backlog task {text}", f"run telos ready {near[0]}")
        return add_from_description(telos, text)
    if text:
        return run_add(text)

    tasks = menu_order(telos.board.backlog.tasks())
    if not tasks:
        return 0
    options = [task.name for task in tasks]
    labels = [menu_label(task) for task in tasks]
    if len(tasks) > 1:
        options, labels = ["All", *options], ["All", *labels]
    pick = select_menu(options, "Choose a task", labels=labels, allow_none=True)
    if pick is None:
        return 0
    return run_add("all" if pick == "All" else pick)


def add_from_description(telos: "Telos", description: str) -> int:
    """Chain propose, plan and ready for a new task described in words."""
    board = telos.board
    backlogged = chain_to_plan(telos, description)
    if not backlogged:
        return 1

    for slug in backlogged:
        if not board.backlog.task(slug):
            continue  # already moved as a dependency of an earlier task
        if problem := check_target(telos, board.backlog.task(slug), "ready"):
            report(*problem)
            report(f"plan stopped, task left in board/backlog/{slug}", f"telos ready {slug}")
            return 1
        planned = run_skill_for_new_tasks(telos, board.todo, "telos-ready", slug)
        if not planned:
            report(f"plan stopped, task left in board/backlog/{slug}", f"telos ready {slug}")
            return 1
    return 0


def cmd_tree(args):
    b = Telos().board
    boards = [b.done, b.review, b.inprogress, b.todo, b.backlog, b.propose]
    tasks = {task.name: task for board in boards for task in board.tasks()}
    print_dependency_tree(dependencies_tree(*boards), tasks)
    return 0


def cmd_next(args):
    if not (plan := build_plan(Telos())):
        print("no tasks available for execution")
    else:
        next_board, next_task = plan[0]
        print(f"{next_board.name}: {next_task.name}")
    return 0


def cmd_status(args):
    telos = Telos()
    b = telos.board

    def count(board):
        return len(board.tasks())

    active = active_boards(telos)
    active_details = ", ".join(f"{board.name} {count(board)}" for board in active)

    print(f"ideas        {len(b.propose.ideas())}")
    print(f"proposal     {len(b.propose.proposals())}")
    print(f"backlog      {count(b.backlog)}")
    print(f"active       {sum(map(count, active))} ({active_details})")
    print(f"done         {count(b.done)}")

    archived = Board("archive", BOARD_ARCHIVE_DIR).tasks()
    pending = sum(1 for task in archived if os.path.exists(os.path.join(task.path, COMPACT_PENDING_MARKER)))
    pending_note = f" ({pending} pending compaction)" if pending else ""
    print(f"archived     {len(archived)}{pending_note}")

    for name, project in telos.settings.projects.items():
        if project.mode != "rw":
            continue
        if steps := settle_steps(telos, name):
            print(f"{name:<12} needs attention:")
            for step in steps:
                print(f"               - {step}")
        else:
            print(f"{name:<12} clean")
    return 0


def check_target(telos: "Telos", task: Task, verb: str) -> tuple[str, str] | None:
    """The (what, fix) of why `task` cannot `verb` - its project is unknown or
    read-only - or None when it targets a writable project."""
    project = telos.settings.projects.get(task.project)
    fix = f"edit {task.path}/project.md"
    if project is None:
        return f"cannot {verb} {task.name}: project {task.project} is unknown", fix
    if project.mode != "rw":
        return f"cannot {verb} {task.name}: project {task.project} is read-only", fix
    return None


def dependency_met(telos: "Telos", task: Task, dependency: str) -> bool:
    """Whether `dependency` is done and in `task`'s project. A dependency in
    another project stays listed until archived (merged), so it still blocks."""
    done = telos.board.done.task(dependency)
    return bool(done) and done.project == task.project


def start_branch(telos: "Telos", task: Task) -> str | None:
    """The src branch a todo task starts from, or None while it must wait.
    Every dependency has to be done, and at most one of them may have left
    an unmerged branch in src/ - the task then builds on top of it."""
    if not all(dependency_met(telos, task, d) for d in task.dependencies):
        return None

    repo = telos.repo(task.project)
    branches = [d for d in task.dependencies if repo.has_branch(d)]
    if len(branches) > 1:
        return None
    if branches:
        return branches[0]
    return telos.base_branch(task.project)


def conflicting_done_tasks(telos: "Telos", task: Task) -> dict[str, list[str]]:
    """Done tasks whose unmerged branch conflicts with the task's branch,
    mapped to the conflicted files. Test-merges only: no working tree change."""
    repo = telos.repo(task.project)
    if not (repo.exists() and repo.has_branch(task.name)):
        return {}

    conflicts = {}
    for name in sorted(repo.unmerged_branches(telos.base_branch(task.project))):
        other = telos.board.done.task(name)
        if (
            not other
            or other.project != task.project
            or name == task.name
            or name in task.dependencies
            or task.name in other.dependencies
        ):
            continue
        result = repo.git(
            "merge-tree",
            "--write-tree",
            "--name-only",
            "--no-messages",
            task.name,
            name,
        )
        if result.returncode == 1:
            # line 0 is the tree id
            conflicts[name] = sorted(result.stdout.splitlines()[1:])
        elif result.returncode:
            raise subprocess.CalledProcessError(
                result.returncode, result.args, result.stdout, result.stderr
            )
    return conflicts


def say(kind: str, text: str) -> None:
    """Print a telos status line, colored by `kind` on a terminal. Flushed:
    the agent writes to the same terminal from a subprocess."""
    if sys.stdout.isatty() and not os.environ.get("NO_COLOR"):
        text = f"\033[{COLORS[kind]}m{text}\033[0m"
    print(text, flush=True)


def rebase_task(
    telos: "Telos", task: Task, base: str, interactive: bool, task_dir: str
) -> None:
    """Finish the task's conflicted rebase onto `base`. Base code wins: the
    agent adapts each conflicted commit and stages it, telos continues the
    rebase (the agent's sandbox may not be allowed to). Conflicts the agent
    left unresolved mean it gave up: the task starts over on the base."""
    src = task.src
    while src.rebasing():
        say("start", f"rebasing {task.name} onto {base}")
        telos.run_skill(
            "telos-rebase",
            task.name,
            base,
            interactive=interactive,
            allowed_dirs=[task_dir],
        )
        if not src.rebasing():
            return
        if src.conflicted():
            say("stop", f"restarting {task.name}: its changes conflict with {base}")
            src.git("rebase", "--abort", check=True)
            # --force: the abort re-applies refresh()'s autostash, and the
            # restart discards that uncommitted work anyway
            src.git(
                "checkout",
                "--force",
                "--no-track",
                "-B",
                task.name,
                f"origin/{base}",
                check=True,
            )
            return
        src.git("-c", "core.editor=true", "rebase", "--continue")
        if src.rebasing() and not src.conflicted():
            # stuck without conflicts (e.g. an empty commit): give up cleanly
            src.git("rebase", "--abort")
            return


def sync_src(telos: "Telos", task: Task, base: str) -> bool:
    """Bring the task's src/ clone up to date with `base`; False when the
    rebase hit conflicts and is left in progress."""
    repo = telos.repo(task.project)
    if telos.settings.projects[task.project].repo and repo.is_clean():
        # bring the project up to date with the remote before branching off it
        repo.git("pull", "--ff-only")
    # no remote configured: branch off the local checkout
    task.src.clone(repo.path, base, task.name)
    # an existing clone may be behind: a dependency was reworked or merged
    return task.src.refresh(base)


def run_task(
    telos: "Telos",
    board: Board,
    task: Task,
    interactive: bool,
    force: bool = False,
    run: int = 1,
) -> bool:
    """Advance the task one stage; False when it had to be skipped or the
    agent left it where it was (blocked). With force, a blocked.md is moved
    aside to the next free blocked_<n>.md and the task runs."""
    if task.is_blocked:
        if not force:
            say(
                "stop",
                f"skipping {task.name}: blocked, see {task.blocked_md} "
                f"(run telos unblock {task.name}, or telos run -f)",
            )
            return False
        old = len(glob.glob(os.path.join(task.path, "blocked_*.md")))
        # a deleted note leaves a gap in the numbers: never overwrite a later one
        while os.path.exists(os.path.join(task.path, f"blocked_{old}.md")):
            old += 1
        os.rename(task.blocked_md, os.path.join(task.path, f"blocked_{old}.md"))

    if problem := check_target(telos, task, "run"):
        report(*problem)
        return False

    branch = None
    if board.name == telos.board.todo.name:
        branch = start_branch(telos, task)
        if branch is None:
            repo = telos.repo(task.project)
            unmerged = [d for d in task.dependencies if repo.has_branch(d)]
            if len(unmerged) > 1:
                say(
                    "stop",
                    f"skipping {task.name}: it can build on only one unmerged "
                    f"dependency branch, but {', '.join(unmerged)} are unmerged; "
                    "merge all but one with `telos merge <task>`",
                )
            else:
                for dependency in task.dependencies:
                    other = telos.board.done.task(dependency)
                    if other and other.project != task.project:
                        say(
                            "stop",
                            f"skipping {task.name}: waiting for {dependency} "
                            f"(project {other.project}) to be archived",
                        )
                        return False
                say("stop", f"skipping {task.name}: waiting for its dependencies")
            return False

    # the task dir (with its src/ clone) in whichever board it moves to
    task_dir = os.path.join(BOARD_DIR, "*", task.name)

    base = branch or start_branch(telos, task) or telos.base_branch(task.project)
    if not sync_src(telos, task, base):
        rebase_task(telos, task, base, interactive, task_dir)
        # a restart may send the task back to inprogress
        board, task = move_task(telos, task)
        if not task.src.contains(f"origin/{base}"):
            say(
                "stop",
                f"skipping {task.name}: rebasing onto {base} failed, "
                f"see {task.blocked_md}",
            )
            return False

    if board.name == telos.board.todo.name:
        board = telos.board.inprogress
        board.move(task)
        task = board.task(task.name)

    action = {"inprogress": "implementing", "review": "reviewing"}[board.name]
    say(
        "start",
        f"{action} {task.name} ({board.name}, run {run}/{MAX_TASK_RUNS})",
    )
    telos.run_skill(
        f"telos-{board.name}",
        task.name,
        interactive=interactive,
        allowed_dirs=[task_dir],
    )
    started = board
    board, task = move_task(telos, task)
    if board is started:
        say(
            "stop",
            f"stopping {task.name}: it stayed in {board.name}, "
            f"see {task.blocked_md}",
        )
        return False
    if board.name == telos.board.done.name:
        task.src_land()
        conflicts = conflicting_done_tasks(telos, task)
        if conflicts:
            task.add_dependencies(list(conflicts))
            lines = [
                "Merge conflict with done task(s) not yet merged into "
                f"{telos.base_branch(task.project)}; this task now depends on "
                "them. Rebase onto their work and resolve the conflicts:"
            ]
            lines += [f"- {n}: {', '.join(files)}" for n, files in conflicts.items()]
            send_back_to_todo(task, "\n".join(lines))
            say("back", f"{task.name} conflicts with done {', '.join(conflicts)}")
            return False
    return True


def move_task(telos: "Telos", task: Task) -> tuple[Board, Task]:
    """Move the task to the board the agent wrote into its `next` file. The
    agent cannot move it: its sandbox pins protected files (.git/config,
    .claude/...) inside the task dir, so a rename there fails."""
    board, task = find_task(all_boards(telos), task.name)
    next_path = os.path.join(task.path, "next")
    if not os.path.isfile(next_path):
        return board, task
    target_name = Path(next_path).read_text().strip()
    os.remove(next_path)
    if target_name not in ("inprogress", "review", "done"):
        say("stop", f"{task.name}: ignoring unknown next board {target_name!r}")
        return board, task
    target = getattr(telos.board, target_name)
    if target is not board:
        target.move(task)
        if board.name == "review" and target.name == "inprogress":
            review_md = os.path.join(target.path, task.name, "review.md")
            say("back", f"{task.name}: sent back to inprogress, see {review_md}")
        else:
            say("forward", f"{task.name}: {board.name} -> {target.name}")
    return target, target.task(task.name)


def next_step_hint(telos: "Telos") -> str | None:
    """Hint for an empty pipeline, None when active tasks exist but cannot run."""
    if any(board.tasks() for board in active_boards(telos)):
        return None
    if telos.board.backlog.tasks():
        return "backlog has tasks: add them to todo with `telos ready`"
    return "backlog is empty: define new tasks with `telos idea` / `telos propose`"


def block_on_command_error(
    telos: "Telos", task: Task, error: subprocess.CalledProcessError
) -> None:
    """Write blocked.md for a task whose command failed, and say so."""
    board, task = find_task(all_boards(telos), task.name)
    task_dir = task.path
    command = " ".join(map(str, error.cmd))
    kind = "git" if str(error.cmd[0]) == "git" else "command"
    raw = f"{error.stderr or ''}{error.stdout or ''}".strip()
    output = "\n".join(f"  {line}" for line in raw.splitlines())
    blocked_md = os.path.join(task_dir, "blocked.md")
    Path(blocked_md).write_text(
        f"# Blocked: {kind} failed\n"
        "\n"
        f"- **Stage:** {board.name}\n"
        f"- **What failed:** `{command}` exited with {error.returncode}:\n"
        f"{output}\n"
        f"- **Why:** {kind} failed while telos prepared or landed the task.\n"
        "- **Tried:** nothing, telos stopped the task.\n"
        "- **To unblock:** fix the cause above (network, remote, permissions,\n"
        f"  a dirty or broken clone in {task_dir}/src), then run\n"
        f"  `telos run -f` or `telos unblock {task.name}`.\n"
    )
    say("stop", f"stopping {task.name}: {kind} failed, see {blocked_md}")


def cmd_run(args):
    telos = Telos()
    only = args.task

    def plan_for_run():
        plan = build_plan(telos)
        return [(b, t) for b, t in plan if t.name == only] if only else plan

    if only:
        found = find_task(active_boards(telos), only)
        if found is None:
            fail(
                f"task {only} is not in todo, inprogress or review",
                "list the tasks with telos status",
            )
        _, task = found
        waiting = [d for d in task.dependencies if not dependency_met(telos, task, d)]
        if waiting:
            fail(
                f"task {only} is waiting for: {', '.join(waiting)}",
                f"run telos run {waiting[0]}",
            )

    if not (plan := plan_for_run()):
        print("no tasks available for execution")
        if hint := next_step_hint(telos):
            print(hint)

    # take the best ready task and drive it until it is done or stopped, only
    # then re-plan for the next one: a task reaching done unblocks its
    # dependents and the user can merge it before the next task starts.
    # A task that was skipped, got blocked or used up its runs sits out the rest
    # of this run. A done task sent back to todo by the merge-conflict check
    # makes run_task return False, so it is stopped the same way.
    runs = Counter()
    stopped = set()
    while plan:
        ready = [
            (b, t)
            for b, t in plan
            if all(dependency_met(telos, t, d) for d in t.dependencies)
        ]
        if not ready:
            break
        board, task = ready[0]
        while True:
            runs[task.name] += 1
            try:
                ran = run_task(
                    telos, board, task, args.interactive, args.force, runs[task.name]
                )
            except subprocess.CalledProcessError as error:
                block_on_command_error(telos, task, error)
                ran = False
            if not ran:
                stopped.add(task.name)
                break
            found = find_task(active_boards(telos), task.name)
            if found is None:
                break  # done
            board, task = found
            if runs[task.name] >= MAX_TASK_RUNS:
                say(
                    "stop",
                    f"stopping {task.name}: {MAX_TASK_RUNS} agent runs without "
                    "reaching done, check its review_*.md",
                )
                stopped.add(task.name)
                break
        plan = [(b, t) for b, t in plan_for_run() if t.name not in stopped]

    print_run_summary(run_summary(telos, runs, stopped))

    unfinished = sorted(stopped - {task.name for task in telos.board.done.tasks()})
    if unfinished:
        report(
            f"tasks stopped: {', '.join(unfinished)}",
            f"telos unblock {unfinished[0]}",
        )
        return 1
    return 0


def active_boards(telos: "Telos") -> list[Board]:
    b = telos.board
    return [b.todo, b.inprogress, b.review]


def run_summary(
    telos: "Telos", runs: Counter, stopped: set[str]
) -> dict[str, list[str]]:
    """Put every task this run touched or left active in exactly one bucket."""
    buckets = {"done": [], "blocked": [], "stopped": [], "waiting": []}
    done_names = {task.name for task in telos.board.done.tasks()}
    buckets["done"] = [name for name in runs if name in done_names]

    for board in active_boards(telos):
        for task in board.tasks():
            if task.is_blocked:
                buckets["blocked"].append(task.name)
            elif task.name in stopped and all(
                dependency_met(telos, task, d) for d in task.dependencies
            ):
                buckets["stopped"].append(task.name)
            else:
                buckets["waiting"].append(task.name)
    return buckets


def print_run_summary(buckets: dict[str, list[str]]) -> None:
    if not any(buckets.values()):
        return
    print("summary:")
    for bucket, names in buckets.items():
        if names:
            print(f"  {bucket}:  {', '.join(sorted(names))}")


def unblock_hint(blocked_md: str) -> str:
    """The "To unblock" field of a blocked.md, with its continuation lines."""
    lines = []
    for line in Path(blocked_md).read_text().splitlines():
        if line.startswith("- **To unblock:**"):
            lines.append(line)
        elif lines and line.startswith((" ", "\t")):
            lines.append(line)
        elif lines:
            break
    return "\n".join(lines)


def blocked_tasks(telos: "Telos") -> list[tuple[Board, Task]]:
    """Tasks in the active boards that have a blocked.md."""
    return [
        (board, task)
        for board in active_boards(telos)
        for task in board.tasks()
        if task.is_blocked
    ]


def cmd_blocked(args):
    for board, task in blocked_tasks(Telos()):
        print(f"{board.name}  {task.name}")
        if hint := unblock_hint(task.blocked_md):
            print(textwrap.indent(hint, "    "))
    return 0


def cmd_unblock(args):
    telos = Telos()
    name = args.task
    if not name:
        blocked = blocked_tasks(telos)
        if not blocked:
            print("no blocked tasks")
            return 0
        name = choose_task(
            tasks=[task for _, task in blocked],
            prompt="Choose a task to unblock",
            allow_none=True,
        )
        if name is None:
            return 0
    found = find_task(active_boards(telos), name)
    if found is None:
        fail(
            f"task {name} is not in todo, inprogress or review",
            "list the blocked tasks with telos blocked",
        )
    _, task = found
    if not task.is_blocked:
        fail(
            f"task {task.name} is not blocked: it has no {BLOCKED_FILE}",
            "list the blocked tasks with telos blocked",
        )

    base = start_branch(telos, task) or telos.base_branch(task.project)
    # a rebase left in progress is the agent's to diagnose
    sync_src(telos, task, base)

    telos.run_skill(
        "telos-unblock",
        task.name,
        allowed_dirs=[os.path.join(BOARD_DIR, "*", task.name)],
    )
    return 0


def cmd_merge(args):
    telos = Telos()
    name = args.task or choose_task(telos.board.done, allow_none=True)
    if not name:
        return 0
    task = get_task(telos.board.done, name)

    # `telos accept` already merged it and its archiving failed: retry that
    if os.path.exists(os.path.join(task.path, MERGED_MARKER)):
        return 0 if archive_task(telos, task) else 1

    if problem := check_target(telos, task, "finish"):
        fail(*problem)

    repo = telos.repo(task.project)
    base = telos.base_branch(task.project)
    merge = repo.exists()
    if merge and not repo.is_clean():
        fail(
            f"{repo.path} has uncommitted changes or a merge in progress",
            f"commit or discard them in {repo.path}, then rerun telos merge {task.name}",
        )

    # the task clone's origin is the project: this pushes the task branch into it
    task.src_land()

    if merge and not repo.has_branch(task.name):
        # the agent reported the work done but changed nothing in its clone
        send_back_to_todo(
            task,
            "The task reached done without any change in its src clone: "
            "nothing was committed. Implement it in `<task dir>/src`.",
        )
        fail(
            f"task {task.name} reached done with no change in its src clone",
            f"telos run {task.name}",
            why="nothing was committed on its branch; it was moved back to todo",
        )

    # only a task without its branch in src/ may be archived straight away
    if not merge:
        return 0 if archive_task(telos, task) else 1

    # stop before the merge commit, so the result can be reviewed and then
    # accepted or rejected
    repo.git("checkout", base, check=True)
    repo.git("merge", "--no-commit", "--no-ff", task.name)
    if not repo.rev("MERGE_HEAD"):
        # nothing to merge, the branch is already in the base branch
        repo.git("branch", "-d", task.name, check=True)
        return 0 if archive_task(telos, task) else 1

    print(
        f"merging {task.name} into {base} in {repo.path}/ - review it "
        "(e.g. VS Code Source Control), then\n"
        "  telos accept              to commit the merge and archive the task\n"
        '  telos reject "<reason>"   to abort the merge and send the task back to todo'
    )
    return 0


def run_compaction(telos: "Telos", project: str, what: str, *skill_args: str) -> bool:
    """Run telos-compact on the project's features dir; True when it changed."""
    target = features_dir(telos, project)
    os.makedirs(target, exist_ok=True)

    def snapshot() -> dict[str, int]:
        return {
            f.name: f.stat().st_mtime_ns
            for f in Path(target).iterdir()
            if f.is_file()
        }

    before = snapshot()
    print(
        f"compacting {what} into {target}/ "
        "(telos-compact agent run, may take a few minutes)..."
    )
    try:
        telos.run_skill(
            "telos-compact",
            *skill_args,
            target,
            allowed_dirs=[target],
            interactive=False,
        )
    except subprocess.CalledProcessError:
        pass
    return snapshot() != before


def compact_task(telos: "Telos", task: Task) -> bool:
    """Fold the task's requirements into its project's features dir. False on failure."""
    if run_compaction(telos, task.project, task.name, task.name):
        return True
    report(f"compaction of {task.name} failed", f"telos merge {task.name}")
    return False


def archive_task(telos: "Telos", task: Task) -> bool:
    """Compact, then archive (or delete) a finished task. False when the
    compaction failed: the task stays in done."""
    archive = telos.settings.archive
    compact = archive.compact
    defer = compact and not archive.compact_on_accept
    if compact and not defer and not compact_task(telos, task):
        return False

    task.src.remove()
    if defer or archive.keep:
        Board("archive", BOARD_ARCHIVE_DIR).move(task)
        if defer:
            Path(BOARD_ARCHIVE_DIR, task.name, COMPACT_PENDING_MARKER).touch()
        hint = " (compaction pending: run telos compact)" if defer else ""
        print(f"archived {task.name} to {BOARD_ARCHIVE_DIR}{hint}")
    else:
        shutil.rmtree(task.path)
        print(f"removed {task.name}")

    for board in all_boards(telos):
        for other in board.tasks():
            other.remove_dependency(task.name)
    return True


def cmd_compact(args):
    telos = Telos()
    marker_paths = sorted(glob.glob(os.path.join(BOARD_ARCHIVE_DIR, "*", COMPACT_PENDING_MARKER)))
    pending = [Task(os.path.dirname(path)) for path in marker_paths]
    if not pending:
        print("nothing to compact")
        return 0

    by_project: dict[str, list[Task]] = {}
    for task in pending:
        by_project.setdefault(task.project, []).append(task)

    failed = False
    for project, tasks in by_project.items():
        names = ", ".join(task.name for task in tasks)
        if not run_compaction(telos, project, names):
            report(f"compaction of {project} failed ({names})", "telos compact")
            failed = True
            continue
        for task in tasks:
            if telos.settings.archive.keep:
                Path(task.path, COMPACT_PENDING_MARKER).unlink()
            else:
                shutil.rmtree(task.path)
        print(f"compacted {names} into {features_dir(telos, project)}")
    return 1 if failed else 0


def merging_task(telos: "Telos") -> Task | None:
    """The done task whose branch `telos merge` is merging in its project."""
    for task in telos.board.done.tasks():
        repo = telos.repo(task.project)
        if not repo.exists() or not (head := repo.rev("MERGE_HEAD")):
            continue
        if repo.rev(f"refs/heads/{task.name}") == head:
            return task
    return None


def cmd_accept(args):
    telos = Telos()
    if not (task := merging_task(telos)):
        fail("no task is being merged", "run telos merge <task>")

    repo = telos.repo(task.project)
    if repo.git("commit", "--no-edit").returncode:
        fail(
            f"commit failed in {repo.path}/",
            "resolve and stage the conflicts there, then rerun telos accept",
            why=repo.failure,
        )
    repo.git("branch", "-d", task.name, check=True)
    Path(task.path, MERGED_MARKER).touch()
    return 0 if archive_task(telos, task) else 1


def editor_text() -> str:
    """Let the user write free text in $EDITOR (default vi); return it stripped."""
    with tempfile.NamedTemporaryFile(suffix=".md", delete=False) as f:
        path = f.name
    try:
        subprocess.run(shlex.split(os.environ.get("EDITOR") or "vi") + [path], check=True)
        return Path(path).read_text().strip()
    finally:
        os.unlink(path)


def cmd_reject(args):
    telos = Telos()
    if not (task := merging_task(telos)):
        fail("no task is being merged", "run telos merge <task>")

    reason = args.reason or editor_text()
    if not reason:
        print("reject cancelled: empty reason")
        return 1

    telos.repo(task.project).git("merge", "--abort", check=True)
    send_back_to_todo(task, reason)

    # tasks past todo that build on a rejected task would block the board
    # (a dependency in an earlier board), so they are sent back as well
    rejected = {task.name}
    later_boards = [telos.board.inprogress, telos.board.review, telos.board.done]
    for _, other in dependents(rejected, later_boards):
        blockers = rejected.intersection(other.dependencies)
        reason = (
            f"Dependency {', '.join(sorted(blockers))} was rejected at merge. "
            "Revisit this task once it is fixed and done: rebuild on top "
            "of its new work."
        )
        send_back_to_todo(other, reason)
        rejected.add(other.name)
    return 0


def send_back_to_todo(task: Task, reason: str) -> None:
    # appended, so a second reject before the task is reworked keeps the first
    with open(os.path.join(task.path, REJECT_FILE), "a") as f:
        f.write(f"# Rejected at merge\n\n{reason}\n\n")
    Board("todo", STAGES["todo"]).move(task)
    print(f"rejected {task.name}: moved back to {STAGES['todo']}")


HAPPY_PATH = "init → idea → propose → plan → ready → run → merge / accept"

COMMAND_SECTIONS = {
    "setup": ["init", "update", "experts"],
    "creation": ["idea", "propose", "rules", "plan"],
    "development": ["ready", "unready", "drop", "revisit"],
    "execution": ["run", "unblock"],
    "status": ["tree", "next", "status", "blocked", "project"],
    "finishing": ["merge", "accept", "reject", "compact"],
}


def format_command_sections(sub):
    helps = {action.dest: action.help for action in sub._choices_actions}
    missing = helps.keys() - {
        name for names in COMMAND_SECTIONS.values() for name in names
    }
    assert not missing, f"commands missing from COMMAND_SECTIONS: {missing}"

    lines = []
    for section, names in COMMAND_SECTIONS.items():
        lines.append(section)
        for name in names:
            lines.append(f"    {name:<20}{helps[name]}")
        lines.append("")
    return "\n".join(lines)


def installed_version():
    try:
        return importlib.metadata.version("telos-board")
    except importlib.metadata.PackageNotFoundError:
        # run from a source checkout (tests), not pip-installed
        return "unknown"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="telos",
        usage="telos [-h] <command> ...",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"telos {installed_version()}")
    # the default flat command list is hidden; format_command_sections prints it grouped
    sub = parser.add_subparsers(
        dest="command", required=True, help=argparse.SUPPRESS, prog="telos"
    )

    p_init = sub.add_parser("init", help="initialize telos in the current directory")
    p_init.add_argument(
        "repo",
        nargs="?",
        default="",
        help="repo to clone into src_dir",
    )
    p_init.add_argument(
        "branch",
        nargs="?",
        help="branch to clone and use as default",
        default="develop",
    )

    sub.add_parser("update", help="update telos templates")

    sub.add_parser("rules", help="discuss and maintain project rules")

    p_experts = sub.add_parser("experts", help="list project experts, hire or fire some")
    p_experts.add_argument(
        "action",
        nargs="?",
        choices=["hire", "fire", "hr", "speak"],
        help="hire: add experts; fire: pick experts to remove; "
        "hr: keep/fire/promote/demote verdicts; "
        "speak: talk to one expert; omit to list them",
    )
    p_experts.add_argument(
        "expert",
        nargs="?",
        help="speak: the expert to talk to; omit to pick from a menu",
    )

    p_idea = sub.add_parser("idea", help="run the agent on the ideas board prompt")
    p_idea.add_argument(
        "description",
        nargs="*",
        help="`ls` lists ideas, `show [<slug>]` prints one, "
        "`suggest` lets the agent propose its own telos_* ideas; "
        "otherwise an idea description (if given, runs non-interactively)",
    )

    p_propose = sub.add_parser(
        "propose", help="turn an idea into a description and promote it"
    )
    p_propose.add_argument(
        "description",
        nargs="*",
        help="an existing idea slug, or a fresh idea description; omit to pick from a list",
    )

    p_plan = sub.add_parser(
        "plan",
        help="create an execution plan for a proposed task and move it to backlog",
    )
    p_plan.add_argument(
        "slug",
        nargs="*",
        help="a proposed task slug, or a task description; " "omit to pick from a list",
    )

    p_ready = sub.add_parser(
        "ready", help="write implementation steps for a backlog task and move it to todo"
    )
    p_ready.add_argument(
        "slug",
        nargs="*",
        help="a backlog task slug, or a task description; omit to pick from a list",
    )

    p_unready = sub.add_parser(
        "unready",
        help="move a todo task and the todo tasks depending on it back to backlog",
    )
    p_unready.add_argument(
        "slug", nargs="?", help="a todo task slug; omit to pick from a list"
    )

    p_drop = sub.add_parser(
        "drop",
        help="move a task and every task depending on it to board/dropped",
    )
    p_drop.add_argument(
        "slug",
        nargs="?",
        help="a task slug on any board; omit to pick from a list",
    )

    p_revisit = sub.add_parser(
        "revisit",
        help="move a task and the tasks depending on it back to propose",
    )
    p_revisit.add_argument(
        "slug", nargs="?", help="a task slug; omit to pick from a list"
    )

    sub.add_parser("tree", help="view the tree structure of the boards")
    sub.add_parser("next", help="show the next task to run")
    sub.add_parser("status", help="count tasks per stage and check every rw project")

    p_project = sub.add_parser("project", help="list, add or remove projects")
    project_sub = p_project.add_subparsers(dest="action")
    p_add_project = project_sub.add_parser("add", help="clone a project")
    p_add_project.add_argument("url")
    p_add_project.add_argument("branch", nargs="?", help="branch or tag")
    p_add_project.add_argument("--ro", action="store_true", help="pin, never pull")
    p_add_project.add_argument("--name", help="project name, never prompts")
    project_sub.add_parser("remove", help="remove a project").add_argument("name")

    p_run = sub.add_parser("run", help="advance the next task one stage")
    p_run.add_argument(
        "-i",
        "--interactive",
        action="store_true",
        help="run the agent in an interactive session",
    )
    p_run.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="retry blocked tasks: move blocked.md aside and run them",
    )
    p_run.add_argument("task", nargs="?", help="run only this task, until it is done")

    sub.add_parser("blocked", help="list active tasks that have a blocked.md")

    p_unblock = sub.add_parser(
        "unblock",
        help="run an interactive agent session on one blocked task to diagnose and fix it",
    )
    p_unblock.add_argument(
        "task",
        nargs="?",
        help="a blocked task in todo, inprogress or review; omit to pick from a list",
    )

    p_merge = sub.add_parser(
        "merge",
        help="start merging a done task's branch into src, or archive it when it has none",
    )
    p_merge.add_argument(
        "task",
        nargs="?",
        help="a task in the done board; omit to pick from a list",
    )

    sub.add_parser(
        "accept", help="commit the merge started by `telos merge` and archive the task"
    )

    sub.add_parser(
        "compact",
        help="fold the archived tasks left pending by archive.compact_on_accept: false into the features",
    )

    p_reject = sub.add_parser(
        "reject",
        help="abort the merge started by `telos merge` and send the task back to todo",
    )
    p_reject.add_argument(
        "reason",
        nargs="?",
        help="what to fix, saved to the task's reject.md (omitted: opens $EDITOR)",
    )

    # every command `x` is handled by `cmd_x`
    for name, command_parser in sub.choices.items():
        command_parser.set_defaults(func=globals()[f"cmd_{name}"])

    parser.description = (
        f"{HAPPY_PATH}\n\nmore:\n{format_command_sections(sub)}"
    )
    return parser


def main():
    if sys.platform == "win32":
        fail(
            "telos does not run on native Windows",
            "run `wsl --install`, then install and run telos inside WSL",
            "the agent sandbox needs Linux or macOS",
        )
    parser = build_parser()
    if len(sys.argv) == 1:
        parser.print_help()
        return 2
    args = parser.parse_args()
    if args.command != "init" and not Path(CONFIG_PATH).exists():
        # board/ or spec/telos.md: made before the config existed, so `init` would redo the interview
        if Path("board").exists() or Path("spec/telos.md").exists():
            hint = f"touch {CONFIG_PATH} && telos update"
        else:
            hint = "telos init"
        fail(f"not a telos project: no {CONFIG_PATH} in {os.getcwd()}", hint)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    except subprocess.CalledProcessError as e:
        cmd = e.cmd if isinstance(e.cmd, str) else " ".join(map(str, e.cmd))
        print(f"error: {cmd} failed (exit {e.returncode})", file=sys.stderr)
        if e.stderr:
            print(e.stderr, end="", file=sys.stderr)
        print("fix: run the command above by hand to see why it failed", file=sys.stderr)
        return 1
    except Exception as e:
        if os.environ.get("TELOS_DEBUG") == "1":
            raise
        fail(
            f"unexpected {type(e).__name__}: {e}",
            "rerun with TELOS_DEBUG=1 and report the traceback",
        )


if __name__ == "__main__":
    sys.exit(main())
