import io
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest import TestCase

from telos_loader import telos


class TestUnknownCommand(TestCase):
    def run_main(self, *argv):
        """Run main() with given argv and return (exit_code, stdout, stderr)."""
        old_argv = sys.argv
        out, err = io.StringIO(), io.StringIO()
        try:
            sys.argv = ['telos'] + list(argv)
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    code = telos.main()
                except SystemExit as e:
                    code = e.code
            return code, out.getvalue(), err.getvalue()
        finally:
            sys.argv = old_argv

    def test_unknown_command_exits_1(self):
        code, _, _ = self.run_main('foo')
        self.assertEqual(code, 1)

    def test_unknown_command_error_message(self):
        _, _, stderr = self.run_main('foo')
        self.assertIn("error: unknown command 'foo'", stderr)
        self.assertIn("more:", stderr)
        self.assertIn("setup", stderr)
        self.assertIn("init", stderr)
        self.assertIn("fix: run telos <command>, one of the commands above", stderr)

    def test_unknown_command_stdout_empty(self):
        _, stdout, _ = self.run_main('staus')  # typo
        self.assertEqual(stdout, "")

    def test_known_command_not_affected(self):
        """Ensure known commands don't trigger the unknown-command handler."""
        old_argv = sys.argv
        out, err = io.StringIO(), io.StringIO()
        try:
            sys.argv = ['telos', '-h']
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    code = telos.main()
                except SystemExit as e:
                    code = e.code
            self.assertEqual(code, 0)
            self.assertIn("setup", out.getvalue())
        finally:
            sys.argv = old_argv
