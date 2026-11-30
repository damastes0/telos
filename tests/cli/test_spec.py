from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTelosDir
from telos.cli import spec
from telos.telos import Telos


class TestSpec(InTelosDir):
    def test_spec_command_runs_skill_on_both_files(self):
        assert telos.build_parser().parse_args(["spec"]).func is spec.cmd_spec
        with mock.patch.object(Telos, "run_skill") as run_skill:
            spec.cmd_spec(SimpleNamespace(file=None))
        run_skill.assert_called_once_with("telos-spec", None)

    def test_north_star_is_passed_to_skill(self):
        args = telos.build_parser().parse_args(["spec", "north_star"])
        with mock.patch.object(Telos, "run_skill") as run_skill:
            spec.cmd_spec(args)
        run_skill.assert_called_once_with("telos-spec", "north_star")

    def test_architecture_is_passed_to_skill(self):
        args = telos.build_parser().parse_args(["spec", "architecture"])
        with mock.patch.object(Telos, "run_skill") as run_skill:
            spec.cmd_spec(args)
        run_skill.assert_called_once_with("telos-spec", "architecture")

    def test_unknown_file_fails(self):
        with mock.patch.object(Telos, "run_skill") as run_skill:
            self.assert_error(
                lambda: spec.cmd_spec(SimpleNamespace(file="rules")),
                "spec file rules is unknown",
                "telos spec north_star, telos spec architecture",
            )
        run_skill.assert_not_called()
