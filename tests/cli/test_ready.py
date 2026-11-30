import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTelosDir, make_task_dir
from telos.cli import ready
from telos.config import PROJECTS_PATH
from telos.telos import Telos


class TestAdd(InTelosDir):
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

    def recorder(self, calls, result=0):
        """Fake run_skill: record (skill name, *slugs) and return `result`."""

        def fake_run_skill(self, name, *slugs, **kwargs):
            calls.append((name, *slugs))
            return result

        return fake_run_skill

    def ticked(self, calls, slugs):
        """Run cmd_ready with no slug and the menu returning `slugs`."""
        with mock.patch.object(ready, "multi_select_menu", return_value=slugs):
            return self.ready(self.recorder(calls))

    def test_one_tick_runs_single_task(self):
        calls = []
        assert self.ticked(calls, ["b"]) == 0
        assert calls == [("telos-ready", "b")]

    def test_two_ticks_run_one_session(self):
        calls = []
        assert self.ticked(calls, ["a", "b"]) == 0
        assert calls == [("telos-ready", "a", "b")]

    def test_none_ticked_runs_nothing(self):
        calls = []
        assert self.ticked(calls, []) == 0
        assert calls == []

    def test_menu_offers_backlog_tasks_only(self):
        seen = []

        def fake_menu(options, prompt, labels, all_label):
            seen.extend(options)
            seen.append(all_label)
            return []

        with mock.patch.object(ready, "multi_select_menu", fake_menu):
            assert self.ready(self.recorder([])) == 0
        assert seen == ["a", "b", "all tasks"]

    def test_menu_all_entry_runs_one_session(self):
        calls = []
        with mock.patch.object(ready, "multi_select_menu", return_value=["a", "b"]) as menu:
            assert self.ready(self.recorder(calls)) == 0
        assert menu.call_args.kwargs["all_label"] == "all tasks"
        assert calls == [("telos-ready", "a", "b")]

    def test_menu_all_entry_without_tty_runs_every_task(self):
        calls = []
        with mock.patch("telos.cli.menu.is_tty", return_value=False):
            assert self.ready(self.recorder(calls), answer="0") == 0
        assert calls == [("telos-ready", "a", "b")]

    def test_all_runs_one_session(self):
        calls = []
        assert self.ready(self.recorder(calls, 3), words=["all"]) == 3
        assert calls == [("telos-ready", "all")]

    def test_all_with_empty_backlog_runs_nothing(self):
        for slug in ("a", "b"):
            Path("board/backlog", slug).rmdir()
        calls = []
        assert self.ready(self.recorder(calls), words=["all"]) == 0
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

    def test_dirty_second_rw_project_refuses_ready(self):
        Path(PROJECTS_PATH).write_text(
            "main:\n  branch: develop\n  mode: rw\n  repo: ''\n"
            "other:\n  branch: develop\n  mode: rw\n  repo: other\n"
        )

        def settle(telos, name="main", **kwargs):
            return ["commit the changes in other/"] if name == "other" else []

        with mock.patch.object(ready, "settle_steps", side_effect=settle):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=[])),
                "cannot move a new task to ready",
                "other/",
            )

    def test_add_refused_by_settle_steps(self):
        with mock.patch.object(ready, "settle_steps", return_value=["commit src"]):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=[])),
                "cannot move a new task to ready",
                "commit src",
            )
