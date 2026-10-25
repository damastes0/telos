import io
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir, make_src
from telos.cli.common import Telos

BLOCKED = """# Blocked: tests fail

- **Stage:** inprogress
- **To unblock:** run the migration
  then re-run the tests
- **Tried:** nothing
"""


class TestUnblock(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()
        self.calls = []

    def make_task(self, board, name, blocked=False):
        path = Path("board", board, name)
        path.mkdir(parents=True)
        if blocked:
            (path / "blocked.md").write_text(BLOCKED)

    def unblock(self, task):
        def fake_run_skill(self_, name, *args, **kwargs):
            self.calls.append((name, args, kwargs))

        args = SimpleNamespace(task=task)
        with mock.patch.object(Telos, "run_skill", fake_run_skill):
            return telos.cmd_unblock(args)

    def test_blocked_lists_only_active_blocked_tasks(self):
        self.make_task("todo", "alpha", blocked=True)
        self.make_task("inprogress", "beta", blocked=True)
        self.make_task("review", "gamma", blocked=True)
        self.make_task("inprogress", "delta")
        self.make_task("backlog", "epsilon", blocked=True)

        out = io.StringIO()
        with redirect_stdout(out):
            assert telos.cmd_blocked(SimpleNamespace()) == 0
        text = out.getvalue()

        for name in ("alpha", "beta", "gamma"):
            assert name in text
        assert "delta" not in text
        assert "epsilon" not in text
        assert "run the migration" in text
        assert "then re-run the tests" in text
        assert "nothing" not in text

    def test_unknown_and_backlog_tasks_are_refused(self):
        self.make_task("backlog", "e", blocked=True)
        for name in ("missing", "e"):
            self.assert_error(
                lambda: self.unblock(name), f"task {name} is not in", "telos blocked"
            )
        assert self.calls == []

    def test_needs_blocked_file(self):
        self.make_task("inprogress", "a")
        self.assert_error(lambda: self.unblock("a"), "task a is not blocked", "telos blocked")
        assert self.calls == []

    def test_runs_skill_and_keeps_stage(self):
        self.make_task("review", "a", blocked=True)
        assert self.unblock("a") == 0

        (name, args, _), = self.calls
        assert name == "telos-unblock"
        assert args == ("a",)
        assert Path("board/review/a").is_dir()

    def test_no_argument_without_blocked_tasks(self):
        self.make_task("inprogress", "a")
        out = io.StringIO()
        with redirect_stdout(out):
            assert self.unblock(None) == 0
        assert "no blocked tasks" in out.getvalue()
        assert self.calls == []

    def test_no_argument_picks_from_menu(self):
        self.make_task("review", "a", blocked=True)
        with mock.patch("builtins.input", return_value="1"), redirect_stdout(io.StringIO()):
            assert self.unblock(None) == 0
        (name, args, kwargs), = self.calls
        assert args == ("a",)

    def test_no_argument_none_choice_does_nothing(self):
        self.make_task("review", "a", blocked=True)
        with mock.patch("builtins.input", return_value="2"), redirect_stdout(io.StringIO()):
            assert self.unblock(None) == 0
        assert self.calls == []
