import contextlib
import io
from pathlib import Path
from types import SimpleNamespace

from telos_loader import InTempDir, make_src, make_task
from telos.cli import idea
from telos.telos import Telos


class TestIdeaLs(InTempDir):
    def test_ls_lists_only_the_ideas_board(self):
        Telos().update()
        Path("board/ideas/raw").mkdir()
        Path("board/ideas/raw/idea.md").write_text("x")
        Path("board/propose/sharp").mkdir()
        Path("board/propose/sharp/description.md").write_text("x")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            idea.cmd_idea(SimpleNamespace(description=["ls"]))
        assert out.getvalue().split() == ["raw"]


class TestIdeaErrors(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()

    def test_idea_show_takes_one_slug(self):
        self.assert_error(
            lambda: idea.cmd_idea(SimpleNamespace(description=["show", "a", "b"])),
            "telos idea show takes one slug",
            "telos idea show <slug>",
        )

    def test_idea_show_without_idea_file(self):
        make_task("ideas", "P")
        self.assert_error(
            lambda: idea.cmd_idea(SimpleNamespace(description=["show", "P"])),
            "P has no idea.md",
            "telos propose P",
        )
