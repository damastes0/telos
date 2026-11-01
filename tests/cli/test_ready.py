import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, make_task_dir
from telos.cli import ready
from telos.telos import Telos


class TestAdd(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()
        for slug in ("a", "b"):
            Path("board/backlog", slug).mkdir(parents=True)

    def ready(self, run_skill, answer=None, words=None, settle=()):
        """Run cmd_ready with `run_skill` faked; `answer` is the menu input."""
        with mock.patch.object(ready, "settle_steps", return_value=list(settle)), \
            mock.patch.object(Telos, "run_skill", run_skill), \
            mock.patch("builtins.input", return_value=answer), \
            contextlib.redirect_stdout(io.StringIO()):
            return ready.cmd_ready(SimpleNamespace(slug=words))

    def recorder(self, calls, results=None):
        """Fake run_skill: record (skill name, slug) and return the
        configured exit code."""

        def fake_run_skill(self, name, slug, **kwargs):
            calls.append((name, slug))
            return (results or {}).get(slug, 0)

        return fake_run_skill

    def test_all_runs_one_session(self):
        calls = []
        assert self.ready(self.recorder(calls, {"all": 3}), answer="") == 3
        assert calls == [("telos-ready", "all")]

    def test_pick_one(self):
        calls = []
        assert self.ready(self.recorder(calls), answer="3") == 0
        assert calls == [("telos-ready", "b")]

    def test_single_task_shows_menu(self):
        Path("board/backlog/b").rmdir()
        calls = []
        assert self.ready(self.recorder(calls), answer="") == 0
        assert calls == [("telos-ready", "a")]
        calls.clear()
        assert self.ready(self.recorder(calls), answer="2") == 0
        assert calls == []

    def test_none_runs_nothing(self):
        calls = []
        assert self.ready(self.recorder(calls), answer="4") == 0
        assert calls == []

    def test_text_naming_no_task_fails(self):
        with mock.patch.object(ready, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill") as skill:
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["add", "caching"])),
                'no task "add caching" in board/backlog',
                'telos propose "add caching"',
            )
        skill.assert_not_called()

    def test_known_slug_runs_ready_only(self):
        calls = []
        assert self.ready(self.recorder(calls), words=["a"]) == 0
        assert calls == [("telos-ready", "a")]

    def test_near_miss_suggests_backlog_task(self):
        Path("board/backlog/caches").mkdir(parents=True)
        calls, out = [], io.StringIO()
        with mock.patch.object(ready, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(out):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["cache"])),
                "no backlog task cache",
                "telos ready caches",
            )
        assert calls == []

    def test_ambiguous_near_miss_refuses_unknown_word(self):
        Path("board/backlog/caches").mkdir(parents=True)
        Path("board/backlog/cache").mkdir(parents=True)
        calls = []
        with mock.patch.object(ready, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(io.StringIO()):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["CACHE"])),
                'no task "CACHE" in board/backlog',
                'telos propose "CACHE"',
            )
        assert calls == []

    def test_unknown_single_word_refused(self):
        calls = []
        with mock.patch.object(ready, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(io.StringIO()):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["unknown_word"])),
                'no task "unknown_word" in board/backlog',
                'telos propose "unknown_word"',
            )
        assert calls == []

    def test_add_refused_by_settle_steps(self):
        with mock.patch.object(ready, "settle_steps", return_value=["commit src"]):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=[])),
                "cannot move a new task to ready",
                "commit src",
            )
