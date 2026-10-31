import glob
import os
import subprocess
from collections import Counter
from pathlib import Path
from ..board import (
    Board,
    Task,
    all_boards,
    build_plan,
    dependencies_met,
    dependency_met,
    dependents,
)
from ..error import fail, report
from ..telos import Telos
from .menu import say
from .revisit import revisit_boards, revisit_task
from .common import (
    active_boards,
    check_target,
    find_task,
    send_back_to_ready,
    start_branch,
    sync_src,
    waiting_reason,
)

# agent sessions one task may use per `telos run`: ~3 inprogress/review rounds
MAX_TASK_RUNS = 6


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
        telos.run_skill("telos-rebase", task.name, base)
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


def refuse_without_implementation(telos: "Telos", board: Board, task: Task) -> None:
    """Never work on a task without implementation.md: it goes back to propose
    to be planned, unless that would need a confirmation (dependents, a clone,
    a branch or an origin), then it stays and the user is told how."""
    repo = telos.repo(task.project)
    needs_prompt = (
        task.origin
        or task.src.exists()
        or dependents({task.name}, revisit_boards(telos))
        or (repo.exists() and repo.has_branch(task.name))
    )
    what = f"{task.name} has no implementation.md"
    if needs_prompt:
        report(what, f"telos revisit {task.name} && telos plan {task.name}")
        return
    revisit_task(telos, task, board)
    report(f"{what}, it was moved back to propose", f"telos plan {task.name}")


def run_task(
    telos: "Telos",
    board: Board,
    task: Task,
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

    if not task.has_implementation:
        refuse_without_implementation(telos, board, task)
        return False

    branch = None
    if board.name == telos.board.ready.name:
        branch = start_branch(telos, task)
        if branch is None:
            say("stop", f"skipping {task.name}: {waiting_reason(telos, task)}")
            return False

    base = branch or start_branch(telos, task) or telos.base_branch(task.project)
    if not sync_src(telos, task, base):
        rebase_task(telos, task, base)
        # a restart may send the task back to inprogress
        board, task = move_task(telos, task)
        if not task.src.contains(f"origin/{base}"):
            say(
                "stop",
                f"skipping {task.name}: rebasing onto {base} failed, "
                f"see {task.blocked_md}",
            )
            return False

    if board.name == telos.board.ready.name:
        board = telos.board.inprogress
        board.move(task)
        task = board.task(task.name)

    action = {"inprogress": "implementing", "review": "reviewing"}[board.name]
    say(
        "start",
        f"{action} {task.name} ({board.name}, run {run}/{MAX_TASK_RUNS})",
    )
    telos.run_skill(f"telos-{board.name}", task.name)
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
            send_back_to_ready(task, "\n".join(lines))
            say("back", f"{task.name} conflicts with done {', '.join(conflicts)}")
            return False
    return True


def move_task(telos: "Telos", task: Task) -> tuple[Board, Task]:
    """Move the task to the board the agent wrote into its `next` file. The
    agent does not move it itself: telos does, after the agent stops."""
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
        return "backlog has tasks: add them to ready with `telos ready`"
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
    Path(task.blocked_md).write_text(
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
    say("stop", f"stopping {task.name}: {kind} failed, see {task.blocked_md}")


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
                f"task {only} is not in ready, inprogress or review",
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
    # of this run. A done task sent back to ready by the merge-conflict check
    # makes run_task return False, so it is stopped the same way.
    runs = Counter()
    stopped = set()
    while plan:
        ready = [
            (b, t)
            for b, t in plan
            if dependencies_met(telos, t)
        ]
        if not ready:
            break
        board, task = ready[0]
        while True:
            runs[task.name] += 1
            try:
                ran = run_task(telos, board, task, args.force, runs[task.name])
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
            elif task.name in stopped and dependencies_met(telos, task):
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


def add_parser(sub):
    parser = sub.add_parser("run", help="advance the next task one stage")
    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="retry blocked tasks: move blocked.md aside and run them",
    )
    parser.add_argument("task", nargs="?", help="run only this task, until it is done")
    parser.set_defaults(func=cmd_run)
