import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, telos
from telos.cli import idea


class TestIdeaHelp(unittest.TestCase):
    def test_idea_help_exits_zero(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as cm:
                telos.build_parser().parse_args(["idea", "-h"])

        self.assertEqual(cm.exception.code, 0)
        self.assertIn("usage: telos idea", out.getvalue())


class TestCmdIdea(InTempDir):
    def test_no_text_and_editor_text_runs_skill_with_it(self):
        with mock.patch.object(idea, "Telos") as telos_cls, mock.patch.object(idea, "editor_text", return_value="a idea"):
            idea.cmd_idea(SimpleNamespace(description=[]))

        telos_cls.return_value.run_skill.assert_called_once_with("telos-idea", "a idea")

    def test_no_text_and_empty_editor_exits_without_skill(self):
        with mock.patch.object(idea, "Telos") as telos_cls, mock.patch.object(idea, "editor_text", return_value=""):
            self.assert_error(
                lambda: idea.cmd_idea(SimpleNamespace(description=[])),
                "idea cancelled: empty text",
                'telos idea "<text>"',
            )

        telos_cls.return_value.run_skill.assert_not_called()

    def test_text_given_skips_editor(self):
        with mock.patch.object(idea, "Telos") as telos_cls, mock.patch.object(idea, "editor_text") as editor:
            idea.cmd_idea(SimpleNamespace(description=["a", "idea"]))

        editor.assert_not_called()
        telos_cls.return_value.run_skill.assert_called_once_with("telos-idea", "a idea")
