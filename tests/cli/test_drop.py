import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, make_task
from telos.board import DEPENDENCIES_FILE, Task
from telos.cli import common, drop
from telos.telos import Telos


class TestDrop(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()
        make_task("ready", "A")
        make_task("review", "B", dependencies=["A"])
        make_task("backlog", "C", dependencies=["B"])
        make_task("done", "U")
        Path("board/ready/A", DEPENDENCIES_FILE).write_text("U\n")
        Path("board/review/B/src").mkdir()

    def drop(self, slug, answer="y"):
        out = io.StringIO()
        with (
            mock.patch("builtins.input", side_effect=answer) as ask,
            contextlib.redirect_stdout(out),
        ):
            code = drop.cmd_drop(SimpleNamespace(slug=slug))
        return code, out.getvalue(), ask

    def assert_nothing_moved(self):
        for board, name in (("ready", "A"), ("review", "B"), ("backlog", "C")):
            assert Path("board", board, name).is_dir()
        assert not Path("board/dropped").exists()

    def test_drops_transitive_dependents(self):
        code, _, _ = self.drop("A")
        assert code == 0
        for name in "ABC":
            assert Path("board/dropped", name).is_dir()
        assert Path("board/done/U").is_dir()
        assert not Path("board/dropped/B/src").exists()

    def test_declined(self):
        code, _, _ = self.drop("A", answer="n")
        assert code == 1
        self.assert_nothing_moved()

    def test_eof_counts_as_no(self):
        code, _, _ = self.drop("A", answer=EOFError)
        assert code == 1
        self.assert_nothing_moved()

    def test_no_dependents_no_prompt(self):
        code, _, ask = self.drop("C")
        assert code == 0
        ask.assert_not_called()
        assert Path("board/dropped/C").is_dir()

    def test_refused_mid_merge(self):
        with mock.patch.object(
            common, "merging_task", return_value=Task("board/review/B")
        ):
            self.assert_error(lambda: self.drop("A"), "is being merged", "telos reject")
        self.assert_nothing_moved()

    def test_path_outside_board_is_unknown(self):
        self.assert_error(lambda: self.drop("../ready"), "../ready", "telos tree")
        self.assert_nothing_moved()

    def test_parked_task_can_be_dropped(self):
        Path("board/parked/P").mkdir(parents=True)
        code, _, _ = self.drop("P")
        assert code == 0
        assert Path("board/dropped/P").is_dir()
        assert not Path("board/parked/P").exists()
