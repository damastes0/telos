import contextlib
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir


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


class TestPrepare(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()

    def prepare(self, words):
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        out = io.StringIO()
        with mock.patch.object(telos.Telos, "run_skill", fake_run_skill), contextlib.redirect_stdout(out):
            telos.cmd_prepare(SimpleNamespace(description=words))
        return calls, out.getvalue()

    def test_prepare_fresh_one_word(self):
        ideas = Path("board/ideas")
        before = sorted(ideas.iterdir()) if ideas.exists() else []
        calls, out = self.prepare(["caching"])
        assert calls == [("telos-prepare", "caching")]
        assert "new task from description" in out
        assert (sorted(ideas.iterdir()) if ideas.exists() else []) == before

    def test_prepare_existing_idea(self):
        idea = Path("board/ideas/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        calls, out = self.prepare(["caching"])
        assert calls == [("telos-prepare", "caching")]
        assert "preparing idea `caching`" in out


class TestTodo(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()
        for slug in ("P1-src-FEAT-a", "P1-src-FEAT-b"):
            Path("board/backlog", slug).mkdir(parents=True)

    def todo(self, run_skill, answer=None):
        """Run cmd_todo with `run_skill` faked; `answer` is the menu input."""
        with mock.patch.object(telos, "settle_steps", return_value=[]), \
            mock.patch.object(telos.Telos, "run_skill", run_skill), \
            mock.patch("builtins.input", return_value=answer), \
            contextlib.redirect_stdout(io.StringIO()):
            return telos.cmd_todo(SimpleNamespace(slug=None))

    def recorder(self, calls, results=None, moves=None):
        """Fake run_skill: record the slug, optionally move a task out of
        the backlog during a run, and return the configured exit code."""

        def fake_run_skill(self, name, slug, **kwargs):
            calls.append(slug)
            if moves and slug in moves:
                Path("board/backlog", moves[slug]).rmdir()
            return (results or {}).get(slug, 0)

        return fake_run_skill

    def test_all_is_default(self):
        calls = []
        assert self.todo(self.recorder(calls), answer="") == 0
        assert calls == ["P1-src-FEAT-a", "P1-src-FEAT-b"]

    def test_all_skips_moved_task(self):
        calls = []
        moves = {"P1-src-FEAT-a": "P1-src-FEAT-b"}
        assert self.todo(self.recorder(calls, moves=moves), answer="") == 0
        assert calls == ["P1-src-FEAT-a"]

    def test_all_continues_after_failure(self):
        calls = []
        results = {"P1-src-FEAT-a": 1}
        assert self.todo(self.recorder(calls, results), answer="") == 1
        assert calls == ["P1-src-FEAT-a", "P1-src-FEAT-b"]

    def test_pick_one(self):
        calls = []
        assert self.todo(self.recorder(calls), answer="3") == 0
        assert calls == ["P1-src-FEAT-b"]

    def test_single_task_no_menu(self):
        Path("board/backlog/P1-src-FEAT-b").rmdir()
        calls = []
        # answer=None: the menu would crash on input().strip()
        assert self.todo(self.recorder(calls)) == 0
        assert calls == ["P1-src-FEAT-a"]
