import os
import subprocess
from pathlib import Path
from unittest import mock

from telos_loader import telos, InTempDir

NAME = "P0-src-FEAT-x"


def git(path, *args):
    subprocess.run(["git", "-C", path, *args], check=True, capture_output=True)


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

        self.telos = telos.Telos()
        repo = os.path.abspath("origin.git")
        self.telos.config["src"] = {"repo": repo, "branch": "develop"}
        self.telos.update()
        Path("board/inprogress", NAME).mkdir(parents=True)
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

        with mock.patch.object(telos.Telos, "run_skill", fake_run_skill):
            telos.rebase_task(self.telos, self.task, "develop", False, "board/*/" + NAME)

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
