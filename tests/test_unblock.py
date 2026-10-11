import io
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir

BLOCKED = """# Blocked: tests fail

- **Stage:** inprogress
- **To unblock:** run the migration
  then re-run the tests
- **Tried:** nothing
"""


class TestUnblock(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()
        self.calls = []

    def make_task(self, board, name, blocked=False):
        path = Path("board", board, name)
        path.mkdir(parents=True)
        if blocked:
            (path / "blocked.md").write_text(BLOCKED)

    def unblock(self, task, reason=None):
        def fake_run_skill(self_, name, *args, **kwargs):
            self.calls.append((name, args, kwargs))

        args = SimpleNamespace(task=task, reason=reason, interactive=False)
        with mock.patch.object(telos.Telos, "run_skill", fake_run_skill):
            return telos.cmd_unblock(args)

    def test_blocked_lists_only_active_blocked_tasks(self):
        self.make_task("todo", "P0-telos-DOC-a", blocked=True)
        self.make_task("inprogress", "P0-telos-DOC-b", blocked=True)
        self.make_task("review", "P0-telos-DOC-c", blocked=True)
        self.make_task("inprogress", "P0-telos-DOC-d")
        self.make_task("backlog", "P0-telos-DOC-e", blocked=True)

        out = io.StringIO()
        with redirect_stdout(out):
            assert telos.cmd_blocked(SimpleNamespace()) == 0
        text = out.getvalue()

        for name in ("DOC-a", "DOC-b", "DOC-c"):
            assert name in text
        assert "DOC-d" not in text
        assert "DOC-e" not in text
        assert "run the migration" in text
        assert "then re-run the tests" in text
        assert "nothing" not in text

    def test_unknown_and_backlog_tasks_are_refused(self):
        self.make_task("backlog", "P0-telos-DOC-e", blocked=True)
        for name in ("P0-telos-DOC-missing", "P0-telos-DOC-e"):
            with self.assertRaises(SystemExit):
                self.unblock(name, "why")
        assert self.calls == []

    def test_needs_reason_or_blocked_file(self):
        self.make_task("inprogress", "P0-telos-DOC-a")
        with self.assertRaises(SystemExit):
            self.unblock("P0-telos-DOC-a")
        assert self.calls == []

    def test_runs_skill_and_keeps_stage(self):
        self.make_task("review", "P0-telos-DOC-a")
        assert self.unblock("P0-telos-DOC-a", "the docs are wrong") == 0

        (name, args, kwargs), = self.calls
        assert name == "telos-unblock"
        assert args == ("P0-telos-DOC-a", "the docs are wrong")
        assert kwargs["model"] == telos.Telos().board.review.model
        assert Path("board/review/P0-telos-DOC-a").is_dir()

    def test_blocked_file_alone_is_enough(self):
        self.make_task("todo", "P0-telos-DOC-a", blocked=True)
        assert self.unblock("P0-telos-DOC-a") == 0
        assert self.calls[0][1] == ("P0-telos-DOC-a", "")
