import contextlib
import io
import sys
import unittest
from unittest import mock

from telos_loader import telos


def _menu(answers, **kw):
    """Run select_menu(["a", "b", "c"]) with `answers` typed at the prompt."""
    with mock.patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(io.StringIO()):
        return telos.select_menu(["a", "b", "c"], "pick", **kw)


class TestCli(unittest.TestCase):
    def test_skill_prompt(self):
        assert telos.Telos.skill_prompt("telos-idea") == "/telos-idea"
        assert telos.Telos.skill_prompt("telos-idea", "a cache") == "/telos-idea a cache"
        assert telos.Telos.skill_prompt("telos-prepare", "") == "/telos-prepare"

    def test_select_menu(self):
        assert _menu([""]) == "a"
        assert _menu(["2"]) == "b"
        assert _menu(["3"]) == "c"
        assert _menu(["4"], allow_none=True) is None
        assert _menu([""], allow_none=True, default="None") is None
        assert _menu([""], default="b") == "b"
        assert _menu(["4", "x", "2"]) == "b"  # invalid entries re-prompt

    def test_no_args_prints_help(self):
        buf = io.StringIO()
        old = sys.argv
        sys.argv = ["telos"]
        try:
            with contextlib.redirect_stdout(buf):
                assert telos.main() == 2
        finally:
            sys.argv = old
        out = buf.getvalue()
        assert "usage: telos" in out
        for cmd in ("init", "update", "idea", "prepare", "backlog", "todo", "tree", "run"):
            assert cmd in out
