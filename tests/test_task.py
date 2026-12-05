import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, git, make_src, make_task
from telos.board import BOARD_ARCHIVE_DIR, build_plan
from telos.cli import accept, common, merge, reject
from telos.task import Task
from telos.telos import Telos
from telos.vcs import Vcs


def write_feature(self, name, *args, **kwargs):
    """Stand-in for run_skill("telos-compact", ...): writes a feature file."""
    Path(args[-1], "f.md").write_text(f"# f\n\n- from {args[0]}\n")


class TestTask(InTempDir):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(Telos, "run_skill", write_feature)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_src_task_clone_and_land(self):
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "develop", "origin.git"], check=True)
        subprocess.run(["git", "clone", "-q", "origin.git", "seed"], check=True)
        git("seed", "commit", "-q", "--allow-empty", "-m", "init")
        git("seed", "push", "-q", "origin", "HEAD:develop")

        t = Telos()
        t.projects["main"].update(repo=os.path.abspath("origin.git"), branch="develop")
        t.update()
        subprocess.run(["git", "clone", "-q", "-b", "develop", "origin.git", "projects/main"], check=True)
        name = "x"
        make_task("ready", name)
        task = t.board.ready.task(name)
        # as in sync_src: the task clones src/, never the remote
        task.src.clone("projects/main", t.projects["main"]["branch"], name)
        work_dir = task.src.path
        assert git(work_dir, "branch", "--show-current").strip() == name

        Path(work_dir, "feature.txt").write_text("done\n")
        shutil.move(f"board/ready/{name}", "board/done/")
        t.board.done.task(name).src_land()
        files = git("projects/main", "ls-tree", "--name-only", name)
        assert files.split() == ["feature.txt"], files
        # landing pushes into src/ only, never to the shared remote
        assert not git("origin.git", "branch", "--list", name).strip()

        make_task("ready", "y", dependencies=[name])
        make_task("ready", "z", dependencies=[name, "y"])
        t.save()
        assert merge.cmd_merge(SimpleNamespace(task=name)) == 0
        assert t.repo("main").rev("MERGE_HEAD")
        staged = git("projects/main", "diff", "--cached", "--name-only")
        assert staged.split() == ["feature.txt"], staged
        # not archived while its branch is being merged
        assert Path("board/done", name).is_dir()

        dependent = "w"
        make_task("done", dependent, dependencies=[name])
        # an empty editor result cancels: the merge stays in progress
        with mock.patch.dict(os.environ, {"EDITOR": "true"}):
            assert reject.cmd_reject(SimpleNamespace(reason=None)) == 1
        assert t.repo("main").rev("MERGE_HEAD")
        assert not Path("board/done", name, "reject.md").exists()

        editor = "sh -c 'echo rename feature.txt > \"$1\"' sh"
        with mock.patch.dict(os.environ, {"EDITOR": editor}):
            assert reject.cmd_reject(SimpleNamespace(reason=None)) == 0
        assert name in Path("board/ready", dependent, "reject.md").read_text()
        shutil.rmtree(f"board/ready/{dependent}")
        assert not t.repo("main").rev("MERGE_HEAD")
        assert "rename feature.txt" in Path("board/ready", name, "reject.md").read_text()
        assert Path("board/ready", name, "src", "feature.txt").exists()

        # reworked: rerun lands it again, then it is accepted
        shutil.move(f"board/ready/{name}", "board/done/")
        assert merge.cmd_merge(SimpleNamespace(task=name)) == 0
        assert accept.cmd_accept(SimpleNamespace(slug=None)) == 0
        assert not t.repo("main").has_branch(name)
        log = git("projects/main", "log", "-1", "--format=%s")
        assert log.startswith("Merge branch"), log
        archived = Path(BOARD_ARCHIVE_DIR, name)
        assert archived.is_dir() and not Path(archived, "src").exists()
        assert not Path("board/done", name).exists()
        assert not Path("board/ready/y/dependencies.md").exists()
        assert Path("board/ready/z/dependencies.md").read_text() == "y\n"

    def test_send_back_creates_missing_ready_dir(self):
        make_task("done", "x")
        common.send_back_to_ready(Task("board/done/x"), "why")
        assert "why" in Path("board/ready/x/reject.md").read_text()

    def test_src_task_done_without_changes(self):
        make_src()
        t = Telos()
        t.projects["main"].update(repo="", branch="develop")
        t.update()
        for name in ("unchanged", "x"):
            make_task("done", name)
            t.board.done.task(name).src.clone("projects/main", "develop", name)

        # nothing changed in the clone: archived without a merge
        assert merge.cmd_merge(SimpleNamespace(task="unchanged")) == 0
        assert Path(BOARD_ARCHIVE_DIR, "unchanged").is_dir()
        assert not Path("board/ready/unchanged").exists()
        assert not t.repo("main").rev("MERGE_HEAD")

        # a commit the agent made itself still lands
        name = "x"
        clone = Path("board/done", name, "src")
        Path(clone, "feature.txt").write_text("done\n")
        git(clone, "add", ".")
        git(clone, "commit", "-q", "-m", "agent")
        assert merge.cmd_merge(SimpleNamespace(task=name)) == 0
        staged = git("projects/main", "diff", "--cached", "--name-only")
        assert staged.split() == ["feature.txt"], staged

    def test_settle_steps(self):
        assert common.settle_steps(Telos()) == []  # no src repo yet
        make_src()
        assert common.settle_steps(Telos()) == []

        Path("projects/main/dirty.txt").write_text("x\n")
        assert common.settle_steps(Telos()) == ["commit or discard the uncommitted changes in projects/main/"]
        git("projects/main", "checkout", "-q", "-b", "x")
        git("projects/main", "add", ".")
        git("projects/main", "commit", "-q", "-m", "x")
        git("projects/main", "checkout", "-q", "develop")
        # unmerged branch without a task
        assert common.settle_steps(Telos()) == [
            "branch x: no task on the board, merge it or delete it in projects/main/ (git branch -D x)"
        ]

        git("projects/main", "merge", "-q", "x")
        assert common.settle_steps(Telos()) == []

    def test_settle_steps_ignores_release_merge(self):
        make_src()
        git("projects/main", "branch", "main")
        Path("projects/main/dev.txt").write_text("x\n")
        git("projects/main", "add", ".")
        git("projects/main", "commit", "-q", "-m", "dev")
        git("projects/main", "checkout", "-q", "main")
        git("projects/main", "merge", "-q", "--no-ff", "-m", "release", "develop")
        git("projects/main", "checkout", "-q", "develop")
        assert common.settle_steps(Telos()) == []

        git("projects/main", "checkout", "-q", "main")
        Path("projects/main/hotfix.txt").write_text("x\n")
        git("projects/main", "add", ".")
        git("projects/main", "commit", "-q", "-m", "hotfix")
        git("projects/main", "checkout", "-q", "develop")
        assert common.settle_steps(Telos()) == [
            "branch main: no task on the board, merge it or delete it in projects/main/ (git branch -D main)"
        ]

    def test_settle_steps_allow_ready(self):
        make_src()
        git("projects/main", "checkout", "-q", "-b", "x")
        Path("projects/main/x.txt").write_text("x\n")
        git("projects/main", "add", ".")
        git("projects/main", "commit", "-q", "-m", "x")
        git("projects/main", "checkout", "-q", "develop")
        make_task("ready", "x")
        assert "task is still active" in common.settle_steps(Telos())[0]
        assert common.settle_steps(Telos(), allow_ready=True) == []

        Path("board/inprogress").mkdir(exist_ok=True)
        shutil.move("board/ready/x", "board/inprogress/x")
        assert "task is still active" in common.settle_steps(Telos(), allow_ready=True)[0]

    def test_task_src_refresh(self):
        make_src()
        task = Vcs("task")
        task.clone("projects/main", "develop", "x")
        Path("task/work.txt").write_text("wip\n")  # uncommitted work survives

        Path("projects/main/base.txt").write_text("new\n")
        git("projects/main", "add", ".")
        git("projects/main", "commit", "-q", "-m", "base moved")
        assert task.refresh("develop")
        assert Path("task/base.txt").exists() and Path("task/work.txt").exists()

        # conflicting change: the rebase is left for the agent to resolve
        git("task", "add", ".")
        Path("task/base.txt").write_text("mine\n")
        git("task", "commit", "-q", "-am", "mine")
        Path("projects/main/base.txt").write_text("theirs\n")
        git("projects/main", "commit", "-q", "-am", "theirs")
        assert not task.refresh("develop")
        assert task.rebasing()
        git("task", "rebase", "--abort")
        assert not task.rebasing()
        assert Path("task/base.txt").read_text() == "mine\n"

    def test_dir_without_git_is_not_a_clone(self):
        # e.g. only a .claude/ left behind by an agent run
        os.makedirs("task/.claude")
        assert not Vcs("task").exists()


class TestSetBlockedAside(InTempDir):
    def setUp(self):
        super().setUp()
        self.path = make_task("ready", "x")
        (self.path / "blocked.md").write_text("new\n")

    def test_first_note_is_numbered_zero(self):
        Task(str(self.path)).set_blocked_aside()
        assert not (self.path / "blocked.md").exists()
        assert (self.path / "blocked_0.md").read_text() == "new\n"

    def test_never_overwrites_a_note_after_a_gap_in_the_numbers(self):
        (self.path / "blocked_1.md").write_text("old\n")
        Task(str(self.path)).set_blocked_aside()
        assert (self.path / "blocked_1.md").read_text() == "old\n"
        assert (self.path / "blocked_2.md").read_text() == "new\n"


class TestTaskMetadata(InTempDir):
    def test_reads_metadata_files(self):
        path = make_task("ready", "x", type="bug", priority=2)
        task = Task(str(path))
        assert (task.type, task.priority) == ("bug", 2)

    def test_missing_or_unknown_metadata_is_none(self):
        task = Task(str(make_task("ready", "x")))
        assert (task.type, task.priority) == (None, None)
        task = Task(str(make_task("ready", "y", type="nope", priority=9)))
        assert (task.type, task.priority) == (None, None)
        task = Task(str(make_task("ready", "z", priority="high")))
        assert task.priority is None

    def test_plan_order_reads_metadata(self):
        make_task("ready", "low", type="bug", priority=3)
        make_task("ready", "high_docs", type="docs", priority=0)
        make_task("ready", "high_bug", type="bug", priority=0)
        make_task("ready", "bare")
        plan = build_plan(Telos())
        assert [task.name for _, task in plan] == [
            "high_bug", "high_docs", "low", "bare",
        ]
