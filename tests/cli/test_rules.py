from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir
from telos.cli import rules
from telos.telos import Telos


class TestRules(InTempDir):
    def test_rules_command_runs_skill(self):
        assert telos.build_parser().parse_args(["rules"]).func is rules.cmd_rules
        with mock.patch.object(Telos, "run_skill") as run_skill:
            rules.cmd_rules(SimpleNamespace())
        run_skill.assert_called_once_with("telos-rules")
