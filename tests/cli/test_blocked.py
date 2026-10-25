import io
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

from telos_loader import InTempDir, make_src
from telos.cli import blocked
from telos.cli.common import Telos

BLOCKED = """# Blocked: tests fail

- **Stage:** inprogress
- **To unblock:** run the migration
  then re-run the tests
- **Tried:** nothing
"""


class TestBlocked(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()

    def make_task(self, board, name, blocked=False):
        path = Path("board", board, name)
        path.mkdir(parents=True)
        if blocked:
            (path / "blocked.md").write_text(BLOCKED)

    def test_lists_only_active_blocked_tasks(self):
        self.make_task("todo", "alpha", blocked=True)
        self.make_task("inprogress", "beta", blocked=True)
        self.make_task("review", "gamma", blocked=True)
        self.make_task("inprogress", "delta")
        self.make_task("backlog", "epsilon", blocked=True)

        out = io.StringIO()
        with redirect_stdout(out):
            assert blocked.cmd_blocked(SimpleNamespace()) == 0
        text = out.getvalue()

        for name in ("alpha", "beta", "gamma"):
            assert name in text
        assert "delta" not in text
        assert "epsilon" not in text
        assert "run the migration" in text
        assert "then re-run the tests" in text
        assert "nothing" not in text
