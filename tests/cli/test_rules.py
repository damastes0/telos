from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTelosDir
from telos.cli import rules
from telos.config import PROJECTS_PATH
from telos.telos import Telos


class TestRules(InTelosDir):
    def setUp(self):
        super().setUp()
        Path(PROJECTS_PATH).write_text(
            "main:\n  branch: develop\n  mode: rw\n  repo: ''\n"
            "web:\n  branch: develop\n  mode: rw\n  repo: web\n"
            "lib:\n  branch: v1\n  mode: ro\n  repo: lib\n"
        )

    def test_rules_command_runs_skill(self):
        assert telos.build_parser().parse_args(["rules"]).func is rules.cmd_rules
        with mock.patch.object(Telos, "run_skill") as run_skill:
            rules.cmd_rules(SimpleNamespace(project=None))
        run_skill.assert_called_once_with("telos-rules", None)

    def test_rw_project_is_passed_to_skill(self):
        args = telos.build_parser().parse_args(["rules", "web"])
        with mock.patch.object(Telos, "run_skill") as run_skill:
            rules.cmd_rules(args)
        run_skill.assert_called_once_with("telos-rules", "web")

    def test_unknown_project_fails(self):
        self.assert_error(
            lambda: rules.cmd_rules(SimpleNamespace(project="nope")),
            "project nope is unknown",
            "telos rules main (rw projects: main, web",
        )

    def test_no_rw_project_fix_names_the_projects_file(self):
        Path(PROJECTS_PATH).write_text("main:\n  branch: v1\n  mode: ro\n  repo: ''\n")
        self.assert_error(
            lambda: rules.cmd_rules(SimpleNamespace(project="main")),
            "project main is read-only",
            f"set `mode: rw` for a project in {PROJECTS_PATH}",
        )

    def test_ro_project_fails(self):
        self.assert_error(
            lambda: rules.cmd_rules(SimpleNamespace(project="lib")),
            "project lib is read-only",
            "telos rules main (rw projects: main, web",
        )
