import contextlib
import io
from pathlib import Path
from types import SimpleNamespace

from telos_loader import InTempDir, make_task
from telos.cli import unready
from telos.telos import Telos


class TestPop(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def task(self, board, name, depends_on=None):
        make_task(board, name, dependencies=[depends_on] if depends_on else ())

    def pop(self, slug):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = unready.cmd_unready(SimpleNamespace(slug=slug))
        return code, out.getvalue()

    def test_moves_transitive_dependents(self):
        self.task("ready", "A")
        self.task("ready", "B", depends_on="A")
        self.task("ready", "C", depends_on="B")
        code, _ = self.pop("A")
        assert code == 0
        for name in "ABC":
            assert Path("board/backlog", name).is_dir()
            assert not Path("board/ready", name).exists()

    def test_refused_with_active_dependent(self):
        self.task("ready", "A")
        self.task("inprogress", "B", depends_on="A")
        self.task("ready", "C", depends_on="A")
        self.assert_error(lambda: self.pop("A"), "B (inprogress) depend on it", "telos drop B")
        assert Path("board/ready/A").is_dir() and Path("board/ready/C").is_dir()
        for name in "AC":
            assert not Path("board/backlog", name).exists()

    def test_refused_when_backlog_has_same_name(self):
        self.task("ready", "A")
        self.task("ready", "B", depends_on="A")
        self.task("backlog", "B")
        self.assert_error(lambda: self.pop("A"), "B already in board/backlog", "board/backlog/B")
        assert Path("board/ready/A").is_dir() and Path("board/ready/B").is_dir()
        assert not Path("board/backlog/A").exists()

    def test_unknown_task_exits(self):
        self.assert_error(lambda: self.pop("nope"), "nope", "telos tree")

    def test_pop_moves_transitive_dependents(self):
        make_task("ready", "base")
        make_task("ready", "mid", dependencies=["base"])
        make_task("ready", "top", dependencies=["mid"])
        make_task("ready", "other")
        t = Telos()
        assert unready.pop_task(t, t.board.ready.task("base")) == 0
        assert [task.name for task in t.board.ready.tasks()] == ["other"]
        assert [task.name for task in t.board.backlog.tasks()] == ["base", "mid", "top"]

    def test_pop_refuses_when_a_dependent_is_past_ready(self):
        make_task("ready", "base")
        make_task("ready", "mid", dependencies=["base"])
        make_task("review", "top", dependencies=["mid"])
        t = Telos()
        self.assert_error(
            lambda: unready.pop_task(t, t.board.ready.task("base")),
            "cannot unready base: top (review) depend on it",
            "telos drop top",
        )
        assert [task.name for task in t.board.ready.tasks()] == ["base", "mid"]
