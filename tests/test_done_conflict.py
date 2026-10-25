from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir, git, make_src
from telos.cli.common import Telos


class TestDoneConflict(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        self.commit_file("develop", "f.txt", "base\n")
        self.commit_file("develop", "g.txt", "base\n")
        Telos().update()
        Path("board/todo/example").mkdir(parents=True)
        self.args = SimpleNamespace(interactive=False, force=False, task=None)
        self.add_done_task("other", "f.txt")

    def commit_file(self, branch, name, text, start=None):
        """Commit `name` on `branch` (created from `start` if given)."""
        if start:
            git("src", "checkout", "-q", "-b", branch, start)
        else:
            git("src", "checkout", "-q", branch)
        Path("src", name).write_text(text)
        git("src", "add", name)
        git("src", "commit", "-q", "-m", branch + " " + name)
        git("src", "checkout", "-q", "develop")

    def add_done_task(self, name, edited_file):
        self.commit_file(name, edited_file, name + "\n", start="develop")
        Path("board/done", name).mkdir(parents=True, exist_ok=True)

    def run_with_agent(self, agent):
        calls = []

        def fake_run_skill(self, name, task, *extra, **kwargs):
            board = name.removeprefix("telos-")
            calls.append((board, task))
            agent(board, task)

        with mock.patch.object(Telos, "run_skill", fake_run_skill):
            telos.cmd_run(self.args)
        return calls

    def edit_f_and_finish(self, board, task):
        task_dir = Path("board", board, task)
        if board == "inprogress":
            (task_dir / "src/f.txt").write_text("b\n")
            (task_dir / "next").write_text("review")
        elif board == "review":
            (task_dir / "next").write_text("done")

    def test_conflict_sends_task_back_to_todo(self):
        calls = self.run_with_agent(self.edit_f_and_finish)

        assert Path("board/todo/example").is_dir()
        assert not Path("board/done/example").exists()
        assert Path("board/todo/example/dependencies.md").read_text() == "other\n"
        reject = Path("board/todo/example/reject.md").read_text()
        assert "other" in reject and "f.txt" in reject
        assert calls == [("inprogress", "example"), ("review", "example")]

    def test_second_run_rebases_clone_onto_dependency_branch(self):
        self.run_with_agent(self.edit_f_and_finish)

        def agent(board, task):
            if board == "rebase":
                (clone,) = Path("board").glob("*/example/src")
                (clone / "f.txt").write_text("merged\n")
                git(clone, "add", "f.txt")

        self.run_with_agent(agent)

        (clone,) = Path("board").glob("*/example/src")
        git(clone, "merge-base", "--is-ancestor", "origin/other", "HEAD")

    def test_no_conflict_goes_to_done(self):
        git("src", "branch", "-D", "other")
        self.add_done_task("other", "g.txt")

        self.run_with_agent(self.edit_f_and_finish)

        assert Path("board/done/example").is_dir()
        assert not Path("board/done/example/dependencies.md").exists()

    def test_merged_done_branch_is_ignored(self):
        git("src", "merge", "-q", "other")

        self.run_with_agent(self.edit_f_and_finish)

        assert Path("board/done/example").is_dir()

    def test_two_conflicting_done_tasks_listed(self):
        self.add_done_task("other2", "f.txt")
        self.commit_file("example", "f.txt", "b\n", start="develop")

        instance = Telos()
        task = instance.board.todo.task("example")
        conflicts = telos.conflicting_done_tasks(instance, task)

        assert conflicts == {"other": ["f.txt"], "other2": ["f.txt"]}
