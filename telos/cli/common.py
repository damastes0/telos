import glob
import graphlib
import jinja2
import json
import os
import shutil
import subprocess
import sys
from ..agents import AGENTS
from ..board import (
    BOARD_ARCHIVE_DIR,
    BOARD_DIR,
    Board,
    PRIORITIES,
    REJECT_FILE,
    SRC_DIR,
    STAGES,
    TYPES,
    Task,
    all_boards,
)
from ..config import (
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
from ..error import fail, report
from ..vcs import Repo
from copy import deepcopy
from pathlib import Path
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.constructor import DuplicateKeyError
from ruamel.yaml.error import YAMLError
from types import SimpleNamespace
from typing import NoReturn


TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "templates")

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

# ANSI codes for telos run's own status lines, by kind
COLORS = {"start": "1;36", "forward": "32", "back": "33", "stop": "31"}

# commands that also exist as chat skills, named in `next:` hints
SKILL_COMMANDS = {"propose", "plan", "ready", "run", "unblock"}

SKILLS_DIR = os.path.join(".claude", "skills")

# an archived task whose requirements `telos compact` has yet to fold in
COMPACT_PENDING_MARKER = "compact_pending"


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


def dependency_met(telos: "Telos", task: Task, dependency: str) -> bool:
    """Whether `dependency` is done and in `task`'s project. A dependency in
    another project stays listed until archived (merged), so it still blocks."""
    done = telos.board.done.task(dependency)
    return bool(done) and done.project == task.project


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


def features_dir(telos: "Telos", project: str) -> str:
    """spec/<project>/features once a second rw project exists, else spec/features."""
    if telos.projects.has_extra_rw():
        return os.path.join(SPEC_DIR, project, "features")
    return os.path.join(SPEC_DIR, "features")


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


def ask_yes(prompt: str) -> bool:
    """A y/N question; closed stdin counts as no."""
    try:
        answer = input(prompt)
    except EOFError:
        answer = ""
    return answer.strip().lower() in ("y", "yes")


def say(kind: str, text: str) -> None:
    """Print a telos status line, colored by `kind` on a terminal. Flushed:
    the agent writes to the same terminal from a subprocess."""
    if sys.stdout.isatty() and not os.environ.get("NO_COLOR"):
        text = f"\033[{COLORS[kind]}m{text}\033[0m"
    print(text, flush=True)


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


def active_boards(telos: "Telos") -> list[Board]:
    b = telos.board
    return [b.todo, b.inprogress, b.review]


def merging_task(telos: "Telos") -> Task | None:
    """The done task whose branch `telos merge` is merging in its project."""
    for task in telos.board.done.tasks():
        repo = telos.repo(task.project)
        if not repo.exists() or not (head := repo.rev("MERGE_HEAD")):
            continue
        if repo.rev(f"refs/heads/{task.name}") == head:
            return task
    return None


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


# written by `telos accept` once the branch is merged: `telos merge` then only archives
MERGED_MARKER = "merged"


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


def send_back_to_todo(task: Task, reason: str) -> None:
    # appended, so a second reject before the task is reworked keeps the first
    with open(os.path.join(task.path, REJECT_FILE), "a") as f:
        f.write(f"# Rejected at merge\n\n{reason}\n\n")
    Board("todo", STAGES["todo"]).move(task)
    print(f"rejected {task.name}: moved back to {STAGES['todo']}")
