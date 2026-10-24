import contextlib
import io
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir, git, make_src, make_task


def write_feature(self, name, *args, **kwargs):
    """Stand-in for run_skill("telos-compact", ...): writes a feature file."""
    Path(telos.SPEC_DIR, "features", "f.md").write_text(f"# f\n\n- from {args[0]}\n")


class TestTask(InTempDir):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(telos.Telos, "run_skill", write_feature)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_src_task_clone_and_land(self):
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "develop", "origin.git"], check=True)
        subprocess.run(["git", "clone", "-q", "origin.git", "seed"], check=True)
        git("seed", "commit", "-q", "--allow-empty", "-m", "init")
        git("seed", "push", "-q", "origin", "HEAD:develop")

        t = telos.Telos()
        t.config["src"] = {"repo": os.path.abspath("origin.git"), "branch": "develop"}
        t.update()
        subprocess.run(["git", "clone", "-q", "-b", "develop", "origin.git", "src"], check=True)
        name = "x"
        make_task("todo", name)
        task = t.board.todo.task(name)
        # as in sync_src: the task clones src/, never the remote
        task.src.clone(telos.SRC_DIR, t.config["src"]["branch"], name)
        work_dir = task.src.path
        assert git(work_dir, "branch", "--show-current").strip() == name

        Path(work_dir, "feature.txt").write_text("done\n")
        shutil.move(f"board/todo/{name}", "board/done/")
        t.board.done.task(name).src_land()
        files = git("src", "ls-tree", "--name-only", name)
        assert files.split() == ["feature.txt"], files
        # landing pushes into src/ only, never to the shared remote
        assert not git("origin.git", "branch", "--list", name).strip()

        make_task("todo", "y", dependencies=[name])
        make_task("todo", "z", dependencies=[name, "y"])
        t.save()
        assert telos.cmd_merge(SimpleNamespace(task=name)) == 0
        assert t.src.rev("MERGE_HEAD")
        staged = git("src", "diff", "--cached", "--name-only")
        assert staged.split() == ["feature.txt"], staged
        # not archived while its branch is being merged
        assert Path("board/done", name).is_dir()

        dependent = "w"
        make_task("done", dependent, dependencies=[name])
        # an empty editor result cancels: the merge stays in progress
        with mock.patch.dict(os.environ, {"EDITOR": "true"}):
            assert telos.cmd_reject(SimpleNamespace(reason=None)) == 1
        assert t.src.rev("MERGE_HEAD")
        assert not Path("board/done", name, "reject.md").exists()

        editor = "sh -c 'echo rename feature.txt > \"$1\"' sh"
        with mock.patch.dict(os.environ, {"EDITOR": editor}):
            assert telos.cmd_reject(SimpleNamespace(reason=None)) == 0
        assert name in Path("board/todo", dependent, "reject.md").read_text()
        shutil.rmtree(f"board/todo/{dependent}")
        assert not t.src.rev("MERGE_HEAD")
        assert "rename feature.txt" in Path("board/todo", name, "reject.md").read_text()
        assert Path("board/todo", name, "src", "feature.txt").exists()

        # reworked: rerun lands it again, then it is accepted
        shutil.move(f"board/todo/{name}", "board/done/")
        assert telos.cmd_merge(SimpleNamespace(task=name)) == 0
        assert telos.cmd_accept(SimpleNamespace()) == 0
        assert not t.src.has_branch(name)
        log = git("src", "log", "-1", "--format=%s")
        assert log.startswith("Merge branch"), log
        archived = Path(telos.BOARD_ARCHIVE_DIR, name)
        assert archived.is_dir() and not Path(archived, "src").exists()
        assert not Path("board/done", name).exists()
        assert not Path("board/todo/y/dependencies.md").exists()
        assert Path("board/todo/z/dependencies.md").read_text() == "y\n"

    def test_send_back_creates_missing_todo_dir(self):
        make_task("done", "x")
        telos.send_back_to_todo(telos.Task("board/done/x"), "why")
        assert "why" in Path("board/todo/x/reject.md").read_text()

    def test_src_task_done_without_changes(self):
        make_src()
        t = telos.Telos()
        t.config["src"] = {"repo": "", "branch": "develop"}
        t.update()
        name = "x"
        make_task("done", name)
        task = t.board.done.task(name)
        task.src.clone("src", "develop", name)

        # nothing changed in the clone: sent back to todo, not archived
        with self.assertRaises(SystemExit) as raised:
            telos.cmd_merge(SimpleNamespace(task=name))
        assert raised.exception.code == 1
        assert "without any change" in Path("board/todo", name, "reject.md").read_text()
        assert Path("board/todo", name, "src").is_dir()

        # a commit the agent made itself still lands
        shutil.move(f"board/todo/{name}", "board/done/")
        clone = Path("board/done", name, "src")
        Path(clone, "feature.txt").write_text("done\n")
        git(clone, "add", ".")
        git(clone, "commit", "-q", "-m", "agent")
        assert telos.cmd_merge(SimpleNamespace(task=name)) == 0
        staged = git("src", "diff", "--cached", "--name-only")
        assert staged.split() == ["feature.txt"], staged

    def test_settle_steps(self):
        assert telos.settle_steps(telos.Telos()) == []  # no src repo yet
        make_src()
        assert telos.settle_steps(telos.Telos()) == []

        Path("src/dirty.txt").write_text("x\n")
        assert telos.settle_steps(telos.Telos()) == ["commit or discard the uncommitted changes in src/"]
        git("src", "checkout", "-q", "-b", "x")
        git("src", "add", ".")
        git("src", "commit", "-q", "-m", "x")
        git("src", "checkout", "-q", "develop")
        # unmerged branch without a task
        assert telos.settle_steps(telos.Telos()) == [
            "branch x: no task on the board, merge it or delete it in src/ (git branch -D x)"
        ]

        git("src", "merge", "-q", "x")
        assert telos.settle_steps(telos.Telos()) == []

    def test_settle_steps_allow_todo(self):
        make_src()
        git("src", "checkout", "-q", "-b", "x")
        Path("src/x.txt").write_text("x\n")
        git("src", "add", ".")
        git("src", "commit", "-q", "-m", "x")
        git("src", "checkout", "-q", "develop")
        make_task("todo", "x")
        assert "task is still active" in telos.settle_steps(telos.Telos())[0]
        assert telos.settle_steps(telos.Telos(), allow_todo=True) == []

        Path("board/inprogress").mkdir(exist_ok=True)
        shutil.move("board/todo/x", "board/inprogress/x")
        assert "task is still active" in telos.settle_steps(telos.Telos(), allow_todo=True)[0]

    def test_task_src_refresh(self):
        make_src()
        task = telos.Repo("task")
        task.clone("src", "develop", "x")
        Path("task/work.txt").write_text("wip\n")  # uncommitted work survives

        Path("src/base.txt").write_text("new\n")
        git("src", "add", ".")
        git("src", "commit", "-q", "-m", "base moved")
        assert task.refresh("develop")
        assert Path("task/base.txt").exists() and Path("task/work.txt").exists()

        # conflicting change: the rebase is left for the agent to resolve
        git("task", "add", ".")
        Path("task/base.txt").write_text("mine\n")
        git("task", "commit", "-q", "-am", "mine")
        Path("src/base.txt").write_text("theirs\n")
        git("src", "commit", "-q", "-am", "theirs")
        assert not task.refresh("develop")
        assert task.rebasing()
        git("task", "rebase", "--abort")
        assert not task.rebasing()
        assert Path("task/base.txt").read_text() == "mine\n"

    def test_dir_without_git_is_not_a_clone(self):
        # e.g. only the agent sandbox's .claude/ left behind
        os.makedirs("task/.claude")
        assert not telos.Repo("task").exists()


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
        self.assert_error(
            lambda: telos.pop_task(t, t.board.todo.task("base")),
            "cannot unready base: top (review) depend on it",
            "telos drop top",
        )
        assert [task.name for task in t.board.todo.tasks()] == ["base", "mid"]

    def test_accept_prints_git_error_on_commit_failure(self):
        def failing_git(repo, *args, **kwargs):
            repo.failure = "fatal: unresolved conflicts"
            return SimpleNamespace(returncode=1)

        with mock.patch.object(telos, "merging_task", return_value=SimpleNamespace(project="src")):
            with mock.patch.object(telos.Repo, "git", autospec=True, side_effect=failing_git):
                err = self.assert_error(
                    lambda: telos.cmd_accept(SimpleNamespace()),
                    "commit failed",
                    "telos accept",
                )
        assert "why: fatal: unresolved conflicts" in err


class TestCompact(InTempDir):
    def run_done(self, archive=None, skill=write_feature):
        make_task("done", "x")
        t = telos.Telos()
        t.config["archive"].update(archive or {})
        calls = []

        def run_skill(self, *args, **kwargs):
            calls.append(args)
            return skill(self, *args, **kwargs)

        with mock.patch.object(telos.Telos, "run_skill", run_skill):
            with mock.patch.object(telos, "Telos", return_value=t):
                with contextlib.redirect_stdout(io.StringIO()):
                    return telos.cmd_merge(SimpleNamespace(task="x")), calls

    def test_compact_writes_feature_and_archives(self):
        code, calls = self.run_done({"compact_on_accept": True})
        assert code == 0 and calls == [("telos-compact", "x", "spec/features")]
        assert "from x" in Path("spec/features/f.md").read_text()
        assert Path("board/archive/x").is_dir()

    def test_keep_false_deletes(self):
        code, _ = self.run_done({"compact_on_accept": True, "keep": False})
        assert code == 0
        assert not Path("board/done/x").exists()
        assert not Path(telos.BOARD_ARCHIVE_DIR, "x").exists()

    def test_default_defers_compaction(self):
        code, calls = self.run_done()
        assert code == 0 and calls == []
        assert Path(telos.BOARD_ARCHIVE_DIR, "x", telos.COMPACT_PENDING_MARKER).exists()

    def test_compact_false_skips_skill(self):
        code, calls = self.run_done({"compact": False})
        assert code == 0 and calls == []
        assert Path(telos.BOARD_ARCHIVE_DIR, "x").is_dir()

    def test_skill_failure_keeps_task_in_done(self):
        def failing(self, *args, **kwargs):
            raise subprocess.CalledProcessError(1, "claude")

        code, _ = self.run_done({"compact_on_accept": True}, skill=failing)
        assert code == 1
        assert Path("board/done/x").is_dir()

    def test_unchanged_features_count_as_failure(self):
        code, _ = self.run_done({"compact_on_accept": True}, skill=lambda *a, **k: None)
        assert code == 1 and Path("board/done/x").is_dir()

    def test_done_retries_archive_after_failed_accept(self):
        make_task("done", "x")
        Path("board/done/x", telos.MERGED_MARKER).touch()
        make_src()
        t = telos.Telos()
        with mock.patch.object(telos.Telos, "run_skill", write_feature):
            with contextlib.redirect_stdout(io.StringIO()):
                assert telos.cmd_merge(SimpleNamespace(task="x")) == 0
        assert Path(telos.BOARD_ARCHIVE_DIR, "x").is_dir()
        assert not Path("board/todo/x").exists()


class TestDeferredCompact(InTempDir):
    def archive_deferred(self, *names, keep=True):
        t = telos.Telos()
        t.config["archive"].update({"compact_on_accept": False, "keep": keep})
        calls = []
        for name in names:
            make_task("done", name)
            with mock.patch.object(telos.Telos, "run_skill", lambda *a, **k: calls.append(a)):
                with contextlib.redirect_stdout(io.StringIO()):
                    assert telos.archive_task(t, t.board.done.task(name))
        assert calls == []
        return t

    def compact(self, t, skill=write_feature):
        calls = []

        def run_skill(self, *args, **kwargs):
            calls.append(args)
            return skill(self, *args, **kwargs)

        with mock.patch.object(telos.Telos, "run_skill", run_skill):
            with mock.patch.object(telos, "Telos", return_value=t):
                with contextlib.redirect_stdout(io.StringIO()):
                    return telos.cmd_compact(SimpleNamespace()), calls

    def test_accept_writes_marker_and_skips_skill(self):
        self.archive_deferred("x", keep=False)
        assert Path(telos.BOARD_ARCHIVE_DIR, "x", telos.COMPACT_PENDING_MARKER).is_file()

    def test_compact_one_run_clears_markers(self):
        t = self.archive_deferred("x", "y")
        code, calls = self.compact(t)
        assert code == 0 and calls == [("telos-compact", "spec/features")]
        for name in "xy":
            assert Path(telos.BOARD_ARCHIVE_DIR, name).is_dir()
            assert not Path(telos.BOARD_ARCHIVE_DIR, name, telos.COMPACT_PENDING_MARKER).exists()

    def test_compact_failure_keeps_markers(self):
        t = self.archive_deferred("x")
        code, _ = self.compact(t, skill=lambda *a, **k: None)
        assert code == 1
        assert Path(telos.BOARD_ARCHIVE_DIR, "x", telos.COMPACT_PENDING_MARKER).is_file()

    def test_compact_keep_false_deletes_tasks(self):
        t = self.archive_deferred("x", keep=False)
        code, _ = self.compact(t)
        assert code == 0 and not Path(telos.BOARD_ARCHIVE_DIR, "x").exists()

    def test_compact_nothing_pending(self):
        code, calls = self.compact(telos.Telos())
        assert code == 0 and calls == []


class TestRevisit(InTempDir):
    def test_revisit_moves_transitive_dependents_and_keeps_files(self):
        make_task("backlog", "base")
        make_task("todo", "mid", dependencies=["base"])
        make_task("done", "top", dependencies=["mid"])
        make_task("todo", "other")
        Path("board/todo/mid/implementation.md").write_text("steps\n")
        t = telos.Telos()
        with mock.patch("builtins.input", return_value="y"), contextlib.redirect_stdout(io.StringIO()):
            assert telos.revisit_task(t, t.board.backlog.task("base"), t.board.backlog) == 0
        assert [task.name for task in t.board.propose.tasks()] == ["base", "mid", "top"]
        assert [task.name for task in t.board.todo.tasks()] == ["other"]
        assert Path("board/propose/mid/implementation.md").is_file()
