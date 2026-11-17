import os
import shutil
import subprocess
from ..agents import AGENTS
from ..board import (
    ARCHIVED_FILE,
    BOARD_ARCHIVE_DIR,
    BOARD_PARKED_DIR,
    DEFAULT_PROJECT,
    LEGACY_DEFAULT_PROJECT,
    Board,
    ORIGIN_DIR,
    REJECT_FILE,
    STAGES,
    Task,
    all_boards,
    dependencies_met,
    dependents,
)
from ..error import fail, report
from ..telos import SPEC_DIR, Telos
from .menu import ask_yes, choose_task, menu_order, say, task_details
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


def pick_task(boards: list[Board], slug: str, retry: str) -> tuple[Board, Task]:
    """The task `slug` on `boards`, picked from a menu when `slug` is empty."""
    if not slug:
        tasks = [task for board in boards for task in board.tasks()]
        if (slug := choose_task(tasks=tasks, allow_none=True)) is None:
            no_selection(retry)

    found = find_task(boards, slug)
    if found is None:
        no_such_task(slug)
    return found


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
    """spec/<project>/features once a second rw project exists or that directory
    already exists (the split survives a project removal), else spec/features."""
    split = os.path.join(SPEC_DIR, project, "features")
    legacy = os.path.join(SPEC_DIR, LEGACY_DEFAULT_PROJECT, "features")
    # shortcut: old layout before telos update, drop with the legacy `src` read
    if project == DEFAULT_PROJECT and not os.path.isdir(split) and os.path.isdir(legacy):
        return legacy
    if telos.projects.has_extra_rw() or os.path.isdir(split):
        return split
    return os.path.join(SPEC_DIR, "features")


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
            f"{telos.repo(merging.project).path}/",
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
    return [b.ready, b.inprogress, b.review]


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
    telos: "Telos", project: str = DEFAULT_PROJECT, allow_ready: bool = False
) -> list[str]:
    """What the user has to do before a project's clone is settled, one hint
    per issue."""
    base = telos.base_branch(project)
    repo = telos.repo(project)
    if not repo.exists():
        return []

    steps = []
    merging = merging_task(telos)
    if merging and merging.project != project:
        merging = None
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
        # a ready task just waits, `telos-ready` stacks the new task on it
        if allow_ready and telos.board.ready.task(branch):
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
    """The src branch a ready task starts from, or None while it must wait.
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
    # commit first: a conflict then stops the rebase on a commit instead of
    # leaving conflict markers in the files via the autostash re-apply
    task.src.commit(task.name)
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

    # parked is not a stage, so all_boards misses it; a parked task would keep
    # the dependency and fail `telos tree` once revisited
    for board in all_boards(telos) + [Board("parked", BOARD_PARKED_DIR)]:
        for other in board.tasks():
            other.remove_dependency(task.name)
    return True


def send_back_to_ready(task: Task, reason: str) -> None:
    # appended, so a second reject before the task is reworked keeps the first
    with open(os.path.join(task.path, REJECT_FILE), "a") as f:
        f.write(f"# Rejected at merge\n\n{reason}\n\n")
    Board("ready", STAGES["ready"]).move(task)
    print(f"rejected {task.name}: moved back to {STAGES['ready']}")


def revisit_boards(telos: "Telos") -> list[Board]:
    """Boards a task can be revisited from, in stage order."""
    board = telos.board
    return [board.backlog, board.ready, board.inprogress, board.review, board.done]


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
    telos: "Telos",
    groups: dict[str, list[tuple[Board, Task]]],
    always_ask: bool,
    verb: str = "revisit",
) -> bool:
    """List the tasks in `groups` (heading -> tasks) and the src clones and
    branches moving them (`verb`: revisit or park) deletes, then ask y/N.
    Without `always_ask`, a lone task with nothing to delete is not asked about."""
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
    if ask_yes(f"{verb}? [y/N]: "):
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
            f"{telos.repo(merging.project).path}/",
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


def block_on_stuck_rebase(task: Task, base: str, failure: str) -> None:
    """Write blocked.md for a rebase that stopped without conflicts."""
    output = "\n".join(f"  {line}" for line in failure.splitlines())
    Path(task.blocked_md).write_text(
        "# Blocked: rebase stuck\n"
        "\n"
        f"- **Stage:** rebase onto {base}\n"
        f"- **What failed:** `git rebase --continue` stopped without conflicts:\n"
        f"{output}\n"
        "- **Why:** the agent's resolution left the rebase in a state git\n"
        "  cannot continue (e.g. an unstaged edit or an empty commit).\n"
        "- **Tried:** `git rebase --abort`.\n"
        f"- **To unblock:** run `telos unblock {task.name}`.\n"
    )


def rebase_task(telos: "Telos", task: Task, base: str) -> None:
    """Finish the task's conflicted rebase onto `base`. Base code wins: the
    agent adapts each conflicted commit and stages it, telos continues the
    rebase. Conflicts the agent
    left unresolved mean it gave up: the task starts over on the base."""
    src = task.src
    while src.rebasing():
        say("start", f"rebasing {task.name} onto {base}")
        telos.run_stage("rebase", task, base)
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
            # nothing is left to review: telos moves it, not the agent
            board, current = find_task(all_boards(telos), task.name)
            if board.name == "review":
                telos.board.inprogress.move(current)
            return
        src.git("-c", "core.editor=true", "rebase", "--continue")
        if src.rebasing() and not src.conflicted():
            # stuck without conflicts (e.g. an empty commit): give up cleanly
            failure = src.failure
            src.git("rebase", "--abort")
            block_on_stuck_rebase(task, base, failure)
            return


def blocked_tasks(telos: "Telos") -> list[tuple[Board, Task]]:
    """Tasks in the active boards that have a blocked.md."""
    return [
        (board, task)
        for board in active_boards(telos)
        for task in board.tasks()
        if task.is_blocked
    ]
