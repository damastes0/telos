import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

from telos_loader import telos, InTempDir, make_task


class TestTask(InTempDir):
    def test_src_task_clone_and_land(self):
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "develop", "origin.git"], check=True)
        subprocess.run(["git", "clone", "-q", "origin.git", "seed"], check=True)
        subprocess.run(["git", "-C", "seed", "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        subprocess.run(["git", "-C", "seed", "push", "-q", "origin", "HEAD:develop"], check=True)

        t = telos.Telos()
        t.config["src"] = {"repo": os.path.abspath("origin.git"), "branch": "develop"}
        t.update()
        name = "x"
        make_task("todo", name)
        task = t.board.todo.task(name)
        task.src.clone(t.config["src"]["repo"], t.config["src"]["branch"], name)
        work_dir = task.src.path
        branch = subprocess.run(["git", "-C", work_dir, "branch", "--show-current"], capture_output=True, text=True)
        assert branch.stdout.strip() == name

        Path(work_dir, "feature.txt").write_text("done\n")
        subprocess.run(["mv", f"board/todo/{name}", "board/done/"], check=True)
        t.board.done.task(name).src_land()
        files = subprocess.run(["git", "-C", "origin.git", "ls-tree", "--name-only", name], capture_output=True, text=True)
        assert files.stdout.split() == ["feature.txt"], files.stdout

        Path("board/todo/y").mkdir()
        Path("board/todo/y/dependencies.md").write_text(f"{name}\n")
        Path("board/todo/z").mkdir()
        Path("board/todo/z/dependencies.md").write_text(f"{name}\ny\n")
        t.save()
        subprocess.run(["git", "clone", "-q", "-b", "develop", "origin.git", "src"], check=True)
        assert telos.cmd_done(SimpleNamespace(task=name)) == 0
        merging = subprocess.run(["git", "-C", "src", "rev-parse", "-q", "--verify", "MERGE_HEAD"])
        assert merging.returncode == 0
        staged = subprocess.run(["git", "-C", "src", "diff", "--cached", "--name-only"], capture_output=True, text=True)
        assert staged.stdout.split() == ["feature.txt"], staged.stdout
        # not archived while its branch is being merged
        assert Path("board/done", name).is_dir()

        dependent = "w"
        Path("board/done", dependent).mkdir()
        Path("board/done", dependent, "dependencies.md").write_text(f"{name}\n")
        assert telos.cmd_reject(SimpleNamespace(reason="rename feature.txt")) == 0
        assert name in Path("board/todo", dependent, "reject.md").read_text()
        subprocess.run(["rm", "-r", f"board/todo/{dependent}"], check=True)
        assert subprocess.run(["git", "-C", "src", "rev-parse", "-q", "--verify", "MERGE_HEAD"]).returncode != 0
        assert "rename feature.txt" in Path("board/todo", name, "reject.md").read_text()
        assert Path("board/todo", name, "src", "feature.txt").exists()

        # reworked: rerun lands it again, then it is accepted
        subprocess.run(["mv", f"board/todo/{name}", "board/done/"], check=True)
        assert telos.cmd_done(SimpleNamespace(task=name)) == 0
        assert telos.cmd_accept(SimpleNamespace()) == 0
        assert not t.src.has_branch(name)
        log = subprocess.run(["git", "-C", "src", "log", "-1", "--format=%s"], capture_output=True, text=True)
        assert log.stdout.startswith("Merge branch"), log.stdout
        archived = Path(telos.BOARD_ARCHIVE_DONE_DIR, name)
        assert archived.is_dir() and not Path(archived, "src").exists()
        assert not Path("board/done", name).exists()
        assert not Path("board/todo/y/dependencies.md").exists()
        assert Path("board/todo/z/dependencies.md").read_text() == "y\n"

    def test_src_task_done_without_changes(self):
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q", "-b", "develop", "src"], check=True)
        subprocess.run(["git", "-C", "src", "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        t = telos.Telos()
        t.config["src"] = {"repo": "", "branch": "develop"}
        t.update()
        name = "x"
        make_task("done", name)
        task = t.board.done.task(name)
        task.src.clone("src", "develop", name)

        # nothing changed in the clone: sent back to todo, not archived
        assert telos.cmd_done(SimpleNamespace(task=name)) == 1
        assert "without any change" in Path("board/todo", name, "reject.md").read_text()
        assert Path("board/todo", name, "src").is_dir()

        # a commit the agent made itself still lands
        subprocess.run(["mv", f"board/todo/{name}", "board/done/"], check=True)
        clone = Path("board/done", name, "src")
        Path(clone, "feature.txt").write_text("done\n")
        subprocess.run(["git", "-C", clone, "add", "."], check=True)
        subprocess.run(["git", "-C", clone, "commit", "-q", "-m", "agent"], check=True)
        assert telos.cmd_done(SimpleNamespace(task=name)) == 0
        staged = subprocess.run(["git", "-C", "src", "diff", "--cached", "--name-only"], capture_output=True, text=True)
        assert staged.stdout.split() == ["feature.txt"], staged.stdout

    def test_src_attention(self):
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        git = ["git", "-C", "src"]
        assert telos.Telos().src.attention("develop") == []  # no src repo yet
        subprocess.run(["git", "init", "-q", "-b", "develop", "src"], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        assert telos.Telos().src.attention("develop") == []

        Path("src/dirty.txt").write_text("x\n")
        assert telos.Telos().src.attention("develop") == ["1 uncommitted change(s)"]
        subprocess.run([*git, "checkout", "-q", "-b", "x"], check=True)
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
        subprocess.run([*git, "checkout", "-q", "develop"], check=True)
        # unmerged task branch
        assert telos.Telos().src.attention("develop") == ["branch x not merged into develop"]

        subprocess.run([*git, "merge", "-q", "x"], check=True)
        assert telos.Telos().src.attention("develop") == []

    def test_task_src_refresh(self):
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        git = ["git", "-C", "src"]
        subprocess.run(["git", "init", "-q", "-b", "develop", "src"], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        task = telos.Repo("task")
        task.clone("src", "develop", "x")
        Path("task/work.txt").write_text("wip\n")  # uncommitted work survives

        Path("src/base.txt").write_text("new\n")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "base moved"], check=True)
        assert task.refresh("develop")
        assert Path("task/base.txt").exists() and Path("task/work.txt").exists()

        # conflicting change: the rebase is left for the agent to resolve
        subprocess.run(["git", "-C", "task", "add", "."], check=True)
        Path("task/base.txt").write_text("mine\n")
        subprocess.run(["git", "-C", "task", "commit", "-q", "-am", "mine"], check=True)
        Path("src/base.txt").write_text("theirs\n")
        subprocess.run([*git, "commit", "-q", "-am", "theirs"], check=True)
        assert not task.refresh("develop")
        assert task.rebasing()
        subprocess.run(["git", "-C", "task", "rebase", "--abort"], check=True)
        assert not task.rebasing()
        assert Path("task/base.txt").read_text() == "mine\n"


class TestTaskMetadata(InTempDir):
    def test_reads_metadata_files(self):
        path = make_task("todo", "x", type="bug", priority=2)
        task = telos.Task(str(path))
        assert (task.type, task.priority) == ("bug", 2)

    def test_missing_or_unknown_metadata_is_none(self):
        task = telos.Task(str(make_task("todo", "x")))
        assert (task.type, task.priority) == (None, None)
        task = telos.Task(str(make_task("todo", "y", type="nope", priority=9)))
        assert (task.type, task.priority) == (None, None)
        task = telos.Task(str(make_task("todo", "z", priority="high")))
        assert task.priority is None

    def test_plan_order_reads_metadata(self):
        make_task("todo", "low", type="bug", priority=3)
        make_task("todo", "high_docs", type="docs", priority=0)
        make_task("todo", "high_bug", type="bug", priority=0)
        make_task("todo", "bare")
        plan = telos.build_plan(telos.Telos())
        assert [task.name for _, task in plan] == [
            "high_bug", "high_docs", "low", "bare",
        ]


class TestPop(InTempDir):
    def test_pop_moves_transitive_dependents(self):
        make_task("todo", "base")
        make_task("todo", "mid", dependencies=["base"])
        make_task("todo", "top", dependencies=["mid"])
        make_task("todo", "other")
        t = telos.Telos()
        assert telos.pop_task(t, t.board.todo.task("base")) == 0
        assert [task.name for task in t.board.todo.tasks()] == ["other"]
        assert [task.name for task in t.board.backlog.tasks()] == ["base", "mid", "top"]

    def test_pop_refuses_when_a_dependent_is_past_todo(self):
        make_task("todo", "base")
        make_task("todo", "mid", dependencies=["base"])
        make_task("review", "top", dependencies=["mid"])
        t = telos.Telos()
        assert telos.pop_task(t, t.board.todo.task("base")) == 1
        assert [task.name for task in t.board.todo.tasks()] == ["base", "mid"]
