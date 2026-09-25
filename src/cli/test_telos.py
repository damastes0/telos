"""Self-check: run with `python test_telos.py` (needs jinja2, yaml)."""

import contextlib
import importlib.machinery
import io
import json
import importlib.util
import os
import pty
import select
import subprocess
import sys
import time
import tempfile
from pathlib import Path
from types import SimpleNamespace

spec = importlib.util.spec_from_loader(
    "telos",
    importlib.machinery.SourceFileLoader(
        "telos", str(Path(__file__).with_name("telos"))
    ),
)
telos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(telos)


def test_skill_prompt():
    assert telos.Telos.skill_prompt("telos-idea") == "/telos-idea"
    assert telos.Telos.skill_prompt("telos-idea", "a cache") == "/telos-idea a cache"
    assert telos.Telos.skill_prompt("telos-prepare", "") == "/telos-prepare"


def test_update_writes_skills():
    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        try:
            assert telos.Telos().update() == 0
            assert Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()
            assert Path(telos.SKILLS_DIR, "telos-prepare", "SKILL.md").exists()
        finally:
            os.chdir(cwd)


def test_update_creates_stage_dirs():
    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        try:
            telos.Telos().update()
            for path in telos.STAGES.values():
                assert Path(path, ".gitkeep").is_file(), path
            Path("board/todo/P0-src-BUG-x").mkdir()
            Path("board/todo/P0-src-BUG-x/description.md").touch()
            subprocess.run(
                ["mv", "board/todo/P0-src-BUG-x", "board/inprogress/"], check=True
            )
            assert Path("board/inprogress/P0-src-BUG-x/description.md").exists()
            assert [t.path for t in telos.Telos().board.inprogress.tasks()] == [
                os.path.join(telos.STAGES["inprogress"], "P0-src-BUG-x")
            ]
        finally:
            os.chdir(cwd)


def _menu(keys, **kw):
    """Drive select_menu(["a", "b", "c"]) over a pty and return the printed result."""
    pid, fd = pty.fork()
    if pid == 0:
        print(
            "RESULT", repr(telos.select_menu(["a", "b", "c"], "pick", **kw)), flush=True
        )
        os._exit(0)
    time.sleep(0.3)
    for k in keys:
        os.write(fd, k)
        time.sleep(0.1)
    out, deadline = b"", time.time() + 3
    while time.time() < deadline:
        if select.select([fd], [], [], 0.2)[0]:
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            out += data
    os.kill(pid, 9)
    os.waitpid(pid, 0)
    line = [l for l in out.decode(errors="replace").splitlines() if "RESULT" in l]
    return line[-1].split("RESULT ")[1].strip() if line else "HUNG"


def test_update_renders_sandbox_allow():
    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        try:
            t = telos.Telos()
            t.config["sandbox"] = {"allow": ["~/venv"]}
            t.update()
            settings = json.loads(Path(".claude/settings.json").read_text())
            venv = os.path.expanduser("~/venv")
            assert settings["sandbox"]["filesystem"]["allowRead"] == [venv]
            assert settings["sandbox"]["filesystem"]["allowWrite"] == [venv]
        finally:
            os.chdir(cwd)


def test_update_skips_seeded_task_that_moved():
    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        try:
            telos.Telos().update()
            seeded = Path("board/todo/P0-telos-DOC-project_init")
            assert seeded.is_dir()
            subprocess.run(["mv", str(seeded), "board/done/"], check=True)
            telos.Telos().update()
            assert not seeded.exists()
            os.makedirs(telos.BOARD_ARCHIVE_DONE_DIR)
            subprocess.run(
                [
                    "mv",
                    "board/done/P0-telos-DOC-project_init",
                    telos.BOARD_ARCHIVE_DONE_DIR,
                ],
                check=True,
            )
            telos.Telos().update()
            assert not seeded.exists()
        finally:
            os.chdir(cwd)


def test_select_menu():
    assert _menu([b"\r"]) == "'a'"
    assert _menu([b"\x1b[B", b"\r"]) == "'b'"
    assert _menu([b"\x1b[A", b"\r"]) == "'c'"
    assert _menu([b"2"]) == "'b'"
    assert _menu([b"\x1b"], allow_none=True) == "None"
    assert _menu([b"q"], allow_none=True) == "None"


def test_tree_leaf_dependency():
    for tree, expected in [
        ({"backlog": {"A": {"B": "backlog"}}}, "backlog\n    A\n        B\n"),
        ({"backlog": {"A": {"B": "done"}}}, "backlog\n    A\n        B [done]\n"),
        (
            {"backlog": {"A": {"B": "backlog"}, "B": {}, "C": {}}},
            "backlog\n    A\n        B\n    C\n",
        ),
    ]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert telos.print_dependency_tree(tree) == 0
        assert out.getvalue() == expected, out.getvalue()


def test_plan_tree():
    def item(name, *deps):
        return SimpleNamespace(name="todo"), SimpleNamespace(
            name=name, dependencies=list(deps)
        )

    # C waits on A and B, so it hangs under B, the one that runs last.
    plan = [item("A"), item("B", "done-task"), item("C", "A", "B")]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        telos.print_plan_tree(plan)
    assert out.getvalue() == (
        "1  todo:A\n" "2  todo:B\n" "3           todo:C\n"
    ), out.getvalue()


def test_no_args_prints_help():
    buf = io.StringIO()
    old = sys.argv
    sys.argv = ["telos"]
    try:
        with contextlib.redirect_stdout(buf):
            assert telos.main() == 2
    finally:
        sys.argv = old
    out = buf.getvalue()
    assert "usage: telos" in out
    for cmd in ("init", "update", "idea", "prepare", "backlog", "todo", "tree", "run"):
        assert cmd in out


def test_src_task_clone_and_land():
    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        try:
            os.environ.update(
                GIT_AUTHOR_NAME="t",
                GIT_AUTHOR_EMAIL="t@t",
                GIT_COMMITTER_NAME="t",
                GIT_COMMITTER_EMAIL="t@t",
            )
            subprocess.run(
                ["git", "init", "-q", "--bare", "-b", "develop", "origin.git"],
                check=True,
            )
            subprocess.run(["git", "clone", "-q", "origin.git", "seed"], check=True)
            subprocess.run(
                ["git", "-C", "seed", "commit", "-q", "--allow-empty", "-m", "init"],
                check=True,
            )
            subprocess.run(
                ["git", "-C", "seed", "push", "-q", "origin", "HEAD:develop"],
                check=True,
            )

            t = telos.Telos()
            t.config["src"] = {
                "repo": os.path.abspath("origin.git"),
                "branch": "develop",
            }
            t.update()
            name = "P0-src-FEAT-x"
            Path("board/todo", name).mkdir()
            task = t.board.todo.task(name)
            task.src.clone(t.config["src"]["repo"], t.config["src"]["branch"], name)
            work_dir = task.src.path
            branch = subprocess.run(
                ["git", "-C", work_dir, "branch", "--show-current"],
                capture_output=True,
                text=True,
            )
            assert branch.stdout.strip() == name

            Path(work_dir, "feature.txt").write_text("done\n")
            subprocess.run(["mv", f"board/todo/{name}", "board/done/"], check=True)
            t.board.done.task(name).src_land()
            files = subprocess.run(
                ["git", "-C", "origin.git", "ls-tree", "--name-only", name],
                capture_output=True,
                text=True,
            )
            assert files.stdout.split() == ["feature.txt"], files.stdout

            Path("board/todo/P1-src-FEAT-y").mkdir()
            Path("board/todo/P1-src-FEAT-y/dependencies.md").write_text(f"{name}\n")
            Path("board/todo/P1-src-FEAT-z").mkdir()
            Path("board/todo/P1-src-FEAT-z/dependencies.md").write_text(
                f"{name}\nP1-src-FEAT-y\n"
            )
            t.save()
            subprocess.run(
                ["git", "clone", "-q", "-b", "develop", "origin.git", "src"], check=True
            )
            assert telos.cmd_done(SimpleNamespace(task=name)) == 0
            merging = subprocess.run(
                ["git", "-C", "src", "rev-parse", "-q", "--verify", "MERGE_HEAD"]
            )
            assert merging.returncode == 0
            staged = subprocess.run(
                ["git", "-C", "src", "diff", "--cached", "--name-only"],
                capture_output=True,
                text=True,
            )
            assert staged.stdout.split() == ["feature.txt"], staged.stdout
            # not archived while its branch is being merged
            assert Path("board/done", name).is_dir()

            dependent = "P2-src-FEAT-w"
            Path("board/done", dependent).mkdir()
            Path("board/done", dependent, "dependencies.md").write_text(f"{name}\n")
            assert telos.cmd_reject(SimpleNamespace(reason="rename feature.txt")) == 0
            assert name in Path("board/todo", dependent, "reject.md").read_text()
            subprocess.run(["rm", "-r", f"board/todo/{dependent}"], check=True)
            assert (
                subprocess.run(
                    ["git", "-C", "src", "rev-parse", "-q", "--verify", "MERGE_HEAD"]
                ).returncode
                != 0
            )
            assert (
                "rename feature.txt"
                in Path("board/todo", name, "reject.md").read_text()
            )
            assert Path("board/todo", name, "src", "feature.txt").exists()

            # reworked: rerun lands it again, then it is accepted
            subprocess.run(["mv", f"board/todo/{name}", "board/done/"], check=True)
            assert telos.cmd_done(SimpleNamespace(task=name)) == 0
            assert telos.cmd_accept(SimpleNamespace()) == 0
            assert not t.src.has_branch(name)
            log = subprocess.run(
                ["git", "-C", "src", "log", "-1", "--format=%s"],
                capture_output=True,
                text=True,
            )
            assert log.stdout.startswith("Merge branch"), log.stdout
            archived = Path(telos.BOARD_ARCHIVE_DONE_DIR, name)
            assert archived.is_dir() and not Path(archived, "src").exists()
            assert not Path("board/done", name).exists()
            assert not Path("board/todo/P1-src-FEAT-y/dependencies.md").exists()
            assert (
                Path("board/todo/P1-src-FEAT-z/dependencies.md").read_text()
                == "P1-src-FEAT-y\n"
            )
        finally:
            os.chdir(cwd)


def test_src_is_settled():
    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        try:
            os.environ.update(
                GIT_AUTHOR_NAME="t",
                GIT_AUTHOR_EMAIL="t@t",
                GIT_COMMITTER_NAME="t",
                GIT_COMMITTER_EMAIL="t@t",
            )
            git = ["git", "-C", "src"]
            assert telos.Telos().src.is_settled("develop")  # no src repo yet
            subprocess.run(["git", "init", "-q", "-b", "develop", "src"], check=True)
            subprocess.run(
                [*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True
            )
            assert telos.Telos().src.is_settled("develop")

            Path("src/dirty.txt").write_text("x\n")
            assert telos.Telos().src.attention("develop") == ["1 uncommitted change(s)"]
            subprocess.run([*git, "checkout", "-q", "-b", "P0-src-FEAT-x"], check=True)
            subprocess.run([*git, "add", "."], check=True)
            subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
            subprocess.run([*git, "checkout", "-q", "develop"], check=True)
            assert not telos.Telos().src.is_settled("develop")  # unmerged task branch
            assert telos.Telos().src.attention("develop") == [
                "branch P0-src-FEAT-x not merged into develop"
            ]

            subprocess.run([*git, "merge", "-q", "P0-src-FEAT-x"], check=True)
            assert telos.Telos().src.is_settled("develop")
        finally:
            os.chdir(cwd)


def test_task_src_refresh():
    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        try:
            os.environ.update(
                GIT_AUTHOR_NAME="t",
                GIT_AUTHOR_EMAIL="t@t",
                GIT_COMMITTER_NAME="t",
                GIT_COMMITTER_EMAIL="t@t",
            )
            git = ["git", "-C", "src"]
            subprocess.run(["git", "init", "-q", "-b", "develop", "src"], check=True)
            subprocess.run(
                [*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True
            )
            task = telos.Repo("task")
            task.clone("src", "develop", "P0-src-FEAT-x")
            Path("task/work.txt").write_text("wip\n")  # uncommitted work survives

            Path("src/base.txt").write_text("new\n")
            subprocess.run([*git, "add", "."], check=True)
            subprocess.run([*git, "commit", "-q", "-m", "base moved"], check=True)
            assert task.refresh("develop")
            assert Path("task/base.txt").exists() and Path("task/work.txt").exists()

            # conflicting change: the rebase is left for the agent to resolve
            subprocess.run(["git", "-C", "task", "add", "."], check=True)
            Path("task/base.txt").write_text("mine\n")
            subprocess.run(
                ["git", "-C", "task", "commit", "-q", "-am", "mine"], check=True
            )
            Path("src/base.txt").write_text("theirs\n")
            subprocess.run([*git, "commit", "-q", "-am", "theirs"], check=True)
            assert not task.refresh("develop")
            assert task.rebasing()
            subprocess.run(["git", "-C", "task", "rebase", "--abort"], check=True)
            assert not task.rebasing()
            assert Path("task/base.txt").read_text() == "mine\n"
        finally:
            os.chdir(cwd)


if __name__ == "__main__":
    test_task_src_refresh()
    test_src_is_settled()
    test_src_task_clone_and_land()
    test_skill_prompt()
    test_update_writes_skills()
    test_update_creates_stage_dirs()
    test_update_skips_seeded_task_that_moved()
    test_select_menu()
    test_tree_leaf_dependency()
    test_no_args_prints_help()
    print("ok")
