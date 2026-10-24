"""One test per converted error path: exit 1, `error:` subject, exact `fix:` command."""
import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, make_src, make_task, telos


class TestErrorPaths(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        telos.Telos().update()

    def stderr_of(self, call):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            result = call()
        return result, err.getvalue()

    def test_duplicate_task_in_two_boards(self):
        make_task("backlog", "A")
        make_task("todo", "A")
        t = telos.Telos()
        self.assert_error(
            lambda: telos.dependencies_tree(t.board.backlog, t.board.todo),
            "task A exists in both backlog and todo",
            "board/backlog/A or board/todo/A",
        )

    def test_missing_dependency(self):
        make_task("todo", "A", dependencies=["ghost"])
        t = telos.Telos()
        self.assert_error(
            lambda: telos.dependencies_tree(t.board.todo),
            "dependency ghost of task A",
            "board/todo/A/dependencies.md",
        )

    def test_dependency_cycle(self):
        make_task("todo", "A", dependencies=["B"])
        make_task("todo", "B", dependencies=["A"])
        t = telos.Telos()
        self.assert_error(
            lambda: telos.dependencies_tree(t.board.todo),
            "dependency cycle",
            "dependencies.md",
        )

    def test_no_selection(self):
        make_task("propose", "P")
        Path("board/propose/P/description.md").write_text("# P\n")
        with mock.patch.object(telos, "select_menu", return_value=None):
            self.assert_error(
                lambda: telos.cmd_plan(SimpleNamespace(slug=[])),
                "no task selected",
                "telos plan <slug>",
            )

    def test_idea_show_takes_one_slug(self):
        self.assert_error(
            lambda: telos.cmd_idea(SimpleNamespace(description=["show", "a", "b"])),
            "telos idea show takes one slug",
            "telos idea show <slug>",
        )

    def test_idea_show_without_idea_file(self):
        make_task("propose", "P")
        self.assert_error(
            lambda: telos.cmd_idea(SimpleNamespace(description=["show", "P"])),
            "P has no idea.md",
            "telos propose P",
        )

    def test_plan_refuses_a_raw_idea(self):
        make_task("propose", "raw")
        Path("board/propose/raw/idea.md").write_text("an idea\n")
        self.assert_error(
            lambda: telos.cmd_plan(SimpleNamespace(slug=["raw"])),
            "raw is a raw idea",
            "telos propose raw",
        )

    def test_accept_and_reject_need_a_merge(self):
        with mock.patch.object(telos, "merging_task", return_value=None):
            self.assert_error(
                lambda: telos.cmd_accept(SimpleNamespace()),
                "no task is being merged",
                "telos merge <task>",
            )
            self.assert_error(
                lambda: telos.cmd_reject(SimpleNamespace(reason="x")),
                "no task is being merged",
                "telos merge <task>",
            )

    def test_board_move_onto_existing_task(self):
        make_task("todo", "A")
        make_task("backlog", "A")
        t = telos.Telos()
        self.assert_error(
            lambda: t.board.backlog.move(t.board.todo.task("A")),
            "cannot move A",
            "board/backlog/A",
        )

    def test_add_refused_by_settle_steps(self):
        with mock.patch.object(telos, "settle_steps", return_value=["commit src"]):
            self.assert_error(
                lambda: telos.cmd_ready(SimpleNamespace(slug=[])),
                "cannot move a new task to todo",
                "commit src",
            )

    def test_compact_task_failure_is_reported(self):
        make_task("done", "A")
        t = telos.Telos()
        with mock.patch.object(telos, "run_compaction", return_value=False):
            ok, err = self.stderr_of(lambda: telos.compact_task(t, t.board.done.task("A")))
        assert ok is False
        assert "error: compaction of A failed" in err
        assert "fix: telos merge A" in err

    def test_compact_command_failure_is_reported(self):
        make_task("archive", "A")
        Path("board/archive/A", telos.COMPACT_PENDING_MARKER).touch()
        with mock.patch.object(telos, "run_compaction", return_value=False):
            code, err = self.stderr_of(lambda: telos.cmd_compact(SimpleNamespace()))
        assert code == 1
        assert "error: compaction of src failed (A)" in err
        assert "fix: telos compact" in err

    def test_run_names_the_stopped_tasks(self):
        make_task("todo", "example")
        args = SimpleNamespace(interactive=False, force=False, task=None)
        with mock.patch.object(telos.Telos, "run_skill", lambda *a, **k: None):
            code, err = self.stderr_of(lambda: telos.cmd_run(args))
        assert code == 1
        assert "error: tasks stopped: example" in err
        assert "fix: telos unblock example" in err

    def test_done_without_a_branch_goes_back_to_todo(self):
        make_task("done", "A")
        repo = mock.Mock()
        repo.exists.return_value = True
        repo.is_clean.return_value = True
        repo.has_branch.return_value = False
        with (
            mock.patch.object(telos, "check_target", return_value=None),
            mock.patch.object(telos.Telos, "repo", return_value=repo),
            mock.patch.object(telos.Telos, "base_branch", return_value="main"),
            mock.patch.object(telos.Task, "src_land"),
            mock.patch.object(telos, "send_back_to_todo"),
        ):
            self.assert_error(
                lambda: telos.cmd_merge(SimpleNamespace(task="A")),
                "task A reached done with no change in its src clone",
                "telos run A",
            )
