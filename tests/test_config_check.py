import unittest
from unittest import mock

from telos.config import CONFIG_DEFAULT, Config, deep_merge
from telos.config_check import ConfigCheck, ConfigWarning

AGENTS = ["claude", "copilot"]
SKILLS = ["ready", "review"]


class TestConfigCheck(unittest.TestCase):
    def warnings(self, local, effective=None, on_path=("claude", "copilot")):
        settings = Config.from_dict(deep_merge(CONFIG_DEFAULT, effective or {}))
        found = {cli: f"/bin/{cli}" for cli in on_path}
        with mock.patch("shutil.which", side_effect=found.get):
            return ConfigCheck(local, settings, AGENTS, SKILLS).warnings()

    def keys(self, local, **kwargs):
        return [warning.what for warning in self.warnings(local, **kwargs)]

    def test_empty_config_and_empty_sections_have_no_warnings(self):
        assert self.warnings({}) == []
        assert self.warnings({"agent": None, "skills": None, "archive": None}) == []

    def test_every_problem_is_reported(self):
        local = {
            "extra": {},
            "archive": {"kep": True},
            "agent": {"gemini": {}, "claude": {"modle": "opus"}},
            "skills": {"reddy": {}, "ready": {"modle": "opus"}},
        }
        assert self.keys(local) == [
            ".telos/config.yml: unknown section extra",
            ".telos/config.yml: unknown key archive.kep",
            ".telos/config.yml: unknown agent agent.gemini",
            ".telos/config.yml: unknown key agent.claude.modle",
            ".telos/config.yml: unknown skill skills.reddy",
            ".telos/config.yml: unknown key skills.ready.modle",
        ]

    def test_stanza_that_is_not_a_mapping_is_ignored(self):
        assert self.warnings({"agent": {"claude": "opus"}, "skills": {"ready": None}}) == []

    def test_cli_set_outside_the_local_config_is_checked(self):
        local = {"agent": {"default": "claude"}}
        effective = {"agent": {"default": "claude", "claude": {"cli": "my-claude"}}}
        assert self.warnings(local, effective=effective, on_path=["my-claude"]) == []
        assert self.keys(local, effective=effective) == [
            ".telos/config.yml: agent.default is claude, but my-claude is not on PATH"
        ]

    def test_warning_shows_the_fix_line(self):
        warning = ConfigWarning("something is wrong", "edit it")
        assert str(warning) == "warning: something is wrong\nfix: edit it"
