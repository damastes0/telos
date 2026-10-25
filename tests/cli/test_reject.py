from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir
from telos.cli import reject


class TestReject(InTempDir):
    def test_needs_a_merge(self):
        with mock.patch.object(reject, "merging_task", return_value=None):
            self.assert_error(
                lambda: reject.cmd_reject(SimpleNamespace(reason="x")),
                "no task is being merged",
                "telos merge <task>",
            )
