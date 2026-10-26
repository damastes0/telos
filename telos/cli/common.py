import os
import shutil
import subprocess
from ..agents import AGENTS
from ..board import (
    BOARD_ARCHIVE_DIR,
    Board,
    REJECT_FILE,
    STAGES,
    Task,
    all_boards,
    dependencies_met,
    dependents,
)
from ..error import fail, report
from ..telos import SPEC_DIR, Telos
from .menu import menu_order, task_details
from pathlib import Path
from typing import NoReturn


# commands that also exist as chat skills, named in `next:` hints
SKILL_COMMANDS = {"propose", "plan", "ready", "run", "unblock"}

# an archived task whose requirements `telos compact` has yet to fold in
COMPACT_PENDING_MARKER = "compact_pending"

# written by `telos accept` once the branch is merged: `telos merge` then only archives
MERGED_MARKER = "merged"


def hint_command(cmd, arg):
    hint = f"telos {cmd} {arg}"
    if cmd in SKILL_COMMANDS:
        hint += f"  (or /telos-{cmd} {arg} in chat)"
    return hint


def next_hint(cmd, arg):
    return f"next: {hint_command(cmd, arg)}"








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
    if len(description.split()) == 1:
        no_such_task(description)  # a lone word is a typo, not a description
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


def start_branch(telos: "Telos", task: Task) -> str | None:
    """The src branch a todo task starts from, or None while it must wait.
    Every dependency has to be done, and at most one of them may have left
    an unmerged branch in src/ - the task then builds on top of it."""
    if not dependencies_met(telos, task):
        return None

    repo = telos.repo(task.project)
    branches = [d for d in task.dependencies if repo.has_branch(d)]
    if len(branches) > 1:
        return None
    if branches:
        return branches[0]
    return telos.base_branch(task.project)


def waiting_reason(telos: "Telos", task: Task) -> str:
    """Why `start_branch` returned None for `task`."""
    repo = telos.repo(task.project)
    unmerged = [d for d in task.dependencies if repo.has_branch(d)]
    if len(unmerged) > 1:
        return (
            "it can build on only one unmerged "
            f"dependency branch, but {', '.join(unmerged)} are unmerged; "
            "merge all but one with `telos merge <task>`"
        )
    for dependency in task.dependencies:
        other = telos.board.done.task(dependency)
        if other and other.project != task.project:
            return (
                f"waiting for {dependency} "
                f"(project {other.project}) to be archived"
            )
    return "waiting for its dependencies"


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
    """Run telos-compact on the project's features dir; False when the agent run fails."""
    target = features_dir(telos, project)
    os.makedirs(target, exist_ok=True)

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
        return False
    return True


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
    compact_now = archive.compact and archive.compact_on_accept
    compact_later = archive.compact and not archive.compact_on_accept
    if compact_now and not compact_task(telos, task):
        return False

    task.src.remove()
    if compact_later or archive.keep:
        Board("archive", BOARD_ARCHIVE_DIR).move(task)
        if compact_later:
            Path(BOARD_ARCHIVE_DIR, task.name, COMPACT_PENDING_MARKER).touch()
        hint = " (compaction pending: run telos compact)" if compact_later else ""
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
