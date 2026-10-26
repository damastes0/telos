import contextlib
import io
from types import SimpleNamespace

from telos_loader import InTempDir, make_src, make_task
from telos.cli import next as next_cmd
from telos.telos import Telos


class TestNext(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()

    def run_next(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            assert next_cmd.cmd_next(SimpleNamespace()) == 0
        return stdout.getvalue()

    def test_empty_plan(self):
        assert self.run_next() == "no tasks available for execution\n"

    def test_prints_the_next_task(self):
        make_task("ready", "x")
        assert self.run_next() == "ready: x\n"
