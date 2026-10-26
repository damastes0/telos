import contextlib
import io
import unittest

from telos.error import fail


class TestFail(unittest.TestCase):
    def test_fail_prints_what_why_fix_and_exits_1(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
            fail("broke", "do this", "because")
        assert raised.exception.code == 1
        assert stderr.getvalue() == "error: broke\nwhy: because\nfix: do this\n"
