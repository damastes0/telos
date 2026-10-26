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

    def chain(self, creates, **kwargs):
        """Run `telos ready "add caching"`; `creates` maps skill -> dirs to make."""
        calls = []

        def fake_run_skill(self, name, *args, **kw):
            calls.append((name, args[0]))
            paths = creates.get(name, [])
            if paths == "each":  # ready accepts the task it was asked for
                paths = [f"board/ready/{args[0]}"]
            for path in paths:
                make_task_dir(path)
            return 0

        out = io.StringIO()
        with mock.patch.object(ready, "settle_steps", return_value=kwargs.get("settle", [])), \
            mock.patch.object(Telos, "run_skill", fake_run_skill), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = ready.cmd_ready(SimpleNamespace(slug=["add", "caching"]))
        return code, calls, out.getvalue()

    def test_description_chains_to_ready(self):
        code, calls, out = self.chain({
            "telos-propose": ["board/propose/x"],
            "telos-plan": ["board/backlog/x"],
            "telos-ready": ["board/ready/x"],
        })
        assert code == 0
        assert calls == [
            ("telos-propose", "add caching"),
            ("telos-plan", "x"),
            ("telos-ready", "x"),
        ]

    def test_description_split_runs_ready_per_task(self):
        code, calls, out = self.chain({
            "telos-propose": ["board/propose/x"],
            "telos-plan": ["board/backlog/x1", "board/backlog/x2"],
            "telos-ready": "each",
        })
        assert code == 0
        assert [c[:2] for c in calls if c[0] == "telos-ready"] == [
            ("telos-ready", "x1"),
            ("telos-ready", "x2"),
        ]

    def test_stops_at_each_stage(self):
        code, calls, err = self.chain({})
        assert code == 1
        assert [c[0] for c in calls] == ["telos-propose"]
        assert "error: propose stopped, no task created" in err

    def test_stops_when_backlog_rejected(self):
        code, calls, err = self.chain({"telos-propose": ["board/propose/x"]})
        assert code == 1
        assert [c[0] for c in calls] == ["telos-propose", "telos-plan"]
        assert "fix: telos plan x" in err

    def test_stops_when_ready_rejected(self):
        code, calls, err = self.chain({
            "telos-propose": ["board/propose/x"],
            "telos-plan": ["board/backlog/x"],
        })
        assert code == 1
        assert "error: plan stopped, task left in board/backlog/x" in err
        assert "fix: telos ready x" in err

    def test_settle_steps_block_before_any_skill(self):
        with self.assertRaises(SystemExit) as raised:
            self.chain({}, settle=["commit src"])
        assert raised.exception.code == 1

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
                "task CACHE does not exist",
                "telos tree",
            )
        assert calls == []

    def test_unknown_single_word_refused(self):
        calls = []
        with mock.patch.object(ready, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(io.StringIO()):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["unknown_word"])),
                "task unknown_word does not exist",
                "telos tree",
            )
        assert calls == []

    def test_add_refused_by_settle_steps(self):
        with mock.patch.object(ready, "settle_steps", return_value=["commit src"]):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=[])),
                "cannot move a new task to ready",
                "commit src",
            )
