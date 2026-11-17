import contextlib
import io
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, make_src, make_task
from telos.cli import common, park
from telos.telos import Telos


class TestPark(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def park(self, slug, answer="y"):
        out = io.StringIO()
        with (
            mock.patch("builtins.input", side_effect=[answer]) as ask,
            contextlib.redirect_stdout(out),
        ):
            code = park.cmd_park(SimpleNamespace(slug=slug))
        return code, out.getvalue(), ask

    def test_idea_parks_without_prompt(self):
        make_task("ideas", "I")
        code, out, ask = self.park("I")
        assert code == 0
        ask.assert_not_called()
        assert "I: ideas -> parked" in out
        assert Path("board/parked/I").is_dir()
        assert not Path("board/ideas/I").exists()

    def test_clone_and_branch_deleted(self):
        make_src()
        subprocess.run(["git", "-C", "projects/main", "branch", "A"], check=True)
        make_task("inprogress", "A")
        Path("board/inprogress/A/src").mkdir()
        code, out, ask = self.park("A")
        assert code == 0
        ask.assert_called_once()
        assert "branches to delete:" in out
        assert Path("board/parked/A").is_dir()
        assert not Path("board/parked/A/src").exists()
        branches = subprocess.run(
            ["git", "-C", "projects/main", "branch", "--list", "A"],
            capture_output=True, text=True, check=True,
        ).stdout
        assert branches.strip() == ""

    def test_dependents_park_with_it(self):
        make_task("ready", "A")
        make_task("backlog", "B", dependencies=["A"])
        code, out, ask = self.park("A")
        assert code == 0
        ask.assert_called_once()
        assert Path("board/parked/A").is_dir() and Path("board/parked/B").is_dir()

    def test_declined_moves_nothing(self):
        make_task("ready", "A")
        make_task("backlog", "B", dependencies=["A"])
        code, out, _ = self.park("A", answer="n")
        assert code == 1
        assert "nothing moved" in out
        assert Path("board/ready/A").is_dir() and Path("board/backlog/B").is_dir()
        assert not Path("board/parked").exists()

    def test_declined_clone_prompt_keeps_clone(self):
        make_task("inprogress", "A")
        Path("board/inprogress/A/src").mkdir()
        code, _, _ = self.park("A", answer="n")
        assert code == 1
        assert Path("board/inprogress/A/src").is_dir()
        assert not Path("board/parked").exists()

    def test_unknown_slug(self):
        self.assert_error(lambda: self.park("nope"), "nope", "telos tree")

    def test_refused_mid_merge(self):
        make_task("done", "A")
        with mock.patch.object(
            common, "merging_task", return_value=Telos().board.done.task("A")
        ):
            self.assert_error(lambda: self.park("A"), "is being merged", "telos reject")
        assert Path("board/done/A").is_dir()

    def test_refused_when_target_exists(self):
        make_task("ideas", "A")
        Path("board/parked/A").mkdir(parents=True)
        self.assert_error(lambda: self.park("A"), "already in", "then retry")
        assert Path("board/ideas/A").is_dir()
