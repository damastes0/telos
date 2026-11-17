import contextlib
import io
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, git, make_task, make_task_dir
from telos.cli import common
from telos.telos import Telos

NAME = "x"


class TestAgents(unittest.TestCase):
    def test_choose_agents_branches(self):
        assert common.choose_agents([]) == ([], None)
        assert common.choose_agents(["claude"]) == (["claude"], "claude")
        both = ["claude", "copilot"]
        with mock.patch("builtins.input", side_effect=["copilot", ""]):
            assert common.choose_agents(both) == (["copilot"], "copilot")
        with mock.patch("builtins.input", side_effect=["", "copilot"]):
            assert common.choose_agents(both) == (both, "copilot")
        with mock.patch("builtins.input", side_effect=["", "bogus"]):
            assert common.choose_agents(both) == (both, "claude")

    def test_detect_agents_uses_registry_and_path(self):
        found = lambda cli: "/bin/copilot" if cli == "copilot" else None
        with mock.patch.object(shutil, "which", found):
            assert common.detect_agents() == ["copilot"]


class TestNextHint(unittest.TestCase):
    def test_skill_command_names_chat_skill(self):
        assert common.next_hint("plan", "x") == "next: telos plan x  (or /telos-plan x in chat)"

    def test_command_without_skill_has_no_suffix(self):
        assert common.next_hint("merge", "x") == "next: telos merge x"


def make(done, branches, deps, projects=None):
    """A fake telos exposing only what start_branch touches, plus a task."""
    projects = projects or {}

    def dep(slug):
        if slug in done:
            return SimpleNamespace(project=projects.get(slug, "main"))

    fake_telos = SimpleNamespace(
        board=SimpleNamespace(done=SimpleNamespace(task=lambda slug: dep(slug))),
        repo=lambda name: SimpleNamespace(has_branch=lambda b: b in branches),
        base_branch=lambda project: "develop",
    )
    task = SimpleNamespace(dependencies=deps, project="main")
    return fake_telos, task


class TestStartBranch(unittest.TestCase):
    def test_dependency_not_done_waits(self):
        fake_telos, task = make(done={"A"}, branches=set(), deps=["A", "B"])
        self.assertIsNone(common.start_branch(fake_telos, task))

    def test_no_dependency_branch_uses_configured_branch(self):
        fake_telos, task = make(done={"A", "B"}, branches=set(), deps=["A", "B"])
        self.assertEqual(common.start_branch(fake_telos, task), "develop")

    def test_one_dependency_branch_is_used(self):
        fake_telos, task = make(done={"A", "B"}, branches={"B"}, deps=["A", "B"])
        self.assertEqual(common.start_branch(fake_telos, task), "B")

    def test_two_dependency_branches_wait(self):
        fake_telos, task = make(done={"A", "B"}, branches={"A", "B"}, deps=["A", "B"])
        self.assertIsNone(common.start_branch(fake_telos, task))

    def test_cross_project_dependency_in_done_waits(self):
        fake_telos, task = make(
            done={"A"}, branches=set(), deps=["A"], projects={"A": "lib"}
        )
        self.assertIsNone(common.start_branch(fake_telos, task))

    def test_cross_project_dependency_archived_is_met(self):
        fake_telos, task = make(done=set(), branches=set(), deps=[])
        self.assertEqual(common.start_branch(fake_telos, task), "develop")

    def test_waiting_reason(self):
        fake_telos, task = make(done=set(), branches=set(), deps=["dep"])
        self.assertEqual(
            common.waiting_reason(fake_telos, task), "waiting for its dependencies"
        )

        fake_telos, task = make(
            done={"dep"}, branches=set(), deps=["dep"], projects={"dep": "lib"}
        )
        self.assertEqual(
            common.waiting_reason(fake_telos, task),
            "waiting for dep (project lib) to be archived",
        )

    def test_waiting_reason_two_unmerged_branches(self):
        fake_telos, task = make(
            done={"A", "B"}, branches={"A", "B"}, deps=["A", "B"]
        )
        self.assertIn("A, B are unmerged", common.waiting_reason(fake_telos, task))


class TestRevisitTask(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def test_revisit_moves_transitive_dependents_and_keeps_files(self):
        make_task("backlog", "base")
        make_task("ready", "mid", dependencies=["base"])
        make_task("done", "top", dependencies=["mid"])
        make_task("ready", "other")
        Path("board/ready/mid/implementation.md").write_text("steps\n")
        t = Telos()
        with mock.patch("builtins.input", return_value="y"), contextlib.redirect_stdout(io.StringIO()):
            assert common.revisit_task(t, t.board.backlog.task("base"), t.board.backlog) == 0
        assert [task.name for task in t.board.propose.tasks()] == ["base", "mid", "top"]
        assert [task.name for task in t.board.ready.tasks()] == ["other"]
        assert Path("board/propose/mid/implementation.md").is_file()


class TestArchiveClearsParkedDeps(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def test_archive_removes_dependency_from_parked_task(self):
        make_task("done", "c")
        make_task("parked", "d", dependencies=["c"])
        t = Telos()
        with contextlib.redirect_stdout(io.StringIO()):
            assert common.archive_task(t, t.board.done.task("c"))
        assert not Path("board/parked/d/dependencies.md").exists()


class TestRebaseTask(InTempDir):
    def setUp(self):
        super().setUp()
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "develop", "origin.git"], check=True)
        subprocess.run(["git", "clone", "-q", "origin.git", "seed"], check=True)
        Path("seed/f.txt").write_text("base\n")
        git("seed", "add", "f.txt")
        git("seed", "commit", "-m", "base")
        git("seed", "push", "origin", "HEAD:develop")

        self.telos = Telos()
        repo = os.path.abspath("origin.git")
        self.telos.projects["main"].update(repo=repo, branch="develop")
        self.telos.update()
        make_task_dir(Path("board/inprogress", NAME))
        self.task = self.telos.board.inprogress.task(NAME)
        self.src = self.task.src
        self.src.clone(repo, "develop", NAME)
        self.write_file("task\n")
        git(self.src.path, "commit", "-am", "task change")

    def write_file(self, content):
        Path(self.src.path, "f.txt").write_text(content)

    def advance_base(self, content):
        """Commit `content` to develop and rebase the task onto it, leaving a conflict."""
        Path("seed/f.txt").write_text(content)
        git("seed", "commit", "-am", "base change")
        git("seed", "push", "origin", "HEAD:develop")
        assert not self.src.refresh("develop")
        assert self.src.rebasing()

    def run_rebase(self, agent):
        def fake_run_skill(self_, name, *args, **kwargs):
            agent()
            return 0

        with mock.patch.object(Telos, "run_skill", fake_run_skill):
            common.rebase_task(self.telos, self.task, "develop")

    def branch(self):
        result = self.src.git("branch", "--show-current", capture_output=True, text=True)
        return result.stdout.strip()

    def test_agent_resolves(self):
        self.advance_base("other\n")

        def resolve():
            self.write_file("merged\n")
            git(self.src.path, "add", "f.txt")

        self.run_rebase(resolve)
        assert not self.src.rebasing()
        assert self.src.contains("origin/develop")
        assert self.branch() == NAME
        assert Path(self.src.path, "f.txt").read_text() == "merged\n"

    def test_unresolved_restarts(self):
        self.advance_base("other\n")
        self.run_rebase(lambda: None)
        assert not self.src.rebasing()
        assert self.branch() == NAME
        assert self.src.rev("HEAD") == self.src.rev("origin/develop")
        assert Path(self.src.path, "f.txt").read_text() == "other\n"

    def test_stuck_without_conflict_aborts(self):
        original = self.src.rev("HEAD")
        self.advance_base("other\n")

        def stage_then_dirty():
            # an unstaged edit on top of the staged resolution: --continue
            # refuses, and nothing is conflicted
            self.write_file("merged\n")
            git(self.src.path, "add", "f.txt")
            self.write_file("dirty\n")

        self.run_rebase(stage_then_dirty)
        assert not self.src.rebasing()
        assert not self.src.conflicted()
        assert self.branch() == NAME
        # aborted: back on the task's original commit, base not applied
        assert self.src.rev("HEAD") == original
        assert not self.src.contains("origin/develop")
        blocked = Path(self.task.blocked_md).read_text()
        assert "Stage:** rebase onto develop" in blocked
        assert "What failed" in blocked
        assert "Tried" in blocked
        assert f"telos unblock {NAME}" in blocked

    def test_restart_moves_review_task_to_inprogress(self):
        self.advance_base("other\n")
        self.task = self.telos.board.review.move(self.task)
        self.src = self.task.src
        self.run_rebase(lambda: None)
        assert os.path.isdir(os.path.join("board/inprogress", NAME))
        assert not os.path.exists(os.path.join("board/inprogress", NAME, "next"))
