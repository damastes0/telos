import contextlib
import io
import unittest

from telos_loader import telos


class TestIdeaHelp(unittest.TestCase):
    def test_idea_help_exits_zero(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as cm:
                telos.build_parser().parse_args(["idea", "-h"])

        self.assertEqual(cm.exception.code, 0)
        self.assertIn("usage: telos idea", out.getvalue())
