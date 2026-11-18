import contextlib
import io
import unittest
from pathlib import Path
from unittest import mock

from telos_loader import load_yaml, InTempDir, InTelosDir
from telos.config import CONFIG_PATH, PROJECTS_PATH, changed, deep_merge
from telos.telos import Telos


class TestDeepMerge(unittest.TestCase):
    def test_nested_dicts_merge_and_base_is_not_mutated(self):
        base = {"agent": {"claude": {"model": "opus", "cli": "c"}}, "env": {}}
        merged = deep_merge(base, {"agent": {"claude": {"cli": "x"}}})
        assert merged == {"agent": {"claude": {"model": "opus", "cli": "x"}}, "env": {}}
        merged["agent"]["claude"]["model"] = "changed"
        assert base["agent"]["claude"] == {"model": "opus", "cli": "c"}

    def test_non_dict_replaces_dict(self):
        assert deep_merge({"a": {"b": 1}}, {"a": 2}) == {"a": 2}


class TestChanged(unittest.TestCase):
    def test_reports_new_and_modified_keys_only(self):
        initial = {"agent": {"claude": {"model": "opus"}, "default": "claude"}, "env": {}}
        config = {
            "agent": {"claude": {"model": "haiku"}, "default": "claude", "copilot": {}},
            "env": {},
        }
        assert changed(config, initial) == {
            "agent": {"claude": {"model": "haiku"}, "copilot": {}},
        }

    def test_unchanged_config_is_empty(self):
        assert changed({"a": {"b": 1}}, {"a": {"b": 1}}) == {}


class TestConfig(InTelosDir):
    def test_skill_model_without_agent_section_loads(self):
        Path(CONFIG_PATH).write_text("skills:\n  ready:\n    model: haiku\n")
        assert Telos().settings.skills["ready"].model == "haiku"
        assert Telos().model("ready") == "haiku"

    def test_legacy_agent_model_is_the_claude_model(self):
        Path(CONFIG_PATH).write_text("agent:\n  model: haiku\n")
        assert Telos().settings.agent_settings("claude").model == "haiku"

    def test_save_keeps_comments_and_order(self):
        Path(CONFIG_PATH).write_text("# mine\nenv:\n  A: b\n")
        Telos().save()
        saved = Path(CONFIG_PATH).read_text()
        assert saved.startswith("# mine\nenv:")
        assert load_yaml(saved)["env"] == {"A": "b"}


class TestConfigDuplicateKeys(InTelosDir):
    def load_config(self, text):
        Path(CONFIG_PATH).write_text(text)
        return Telos()

    def test_top_level_duplicate_exits_with_line(self):
        err = self.fail_message("env: {}\nproject: {}\nenv:\n  WEBCORE_PATH: ~/x\n")
        assert 'duplicate key "env"' in err and "at line 3" in err

    def test_nested_duplicate_exits(self):
        with self.assertRaises(SystemExit):
            self.load_config("env:\n  A: b\n  A: b\n")

    def fail_message(self, text):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as raised:
            self.load_config(text)
        assert raised.exception.code == 1
        return buf.getvalue()

    def test_duplicate_prints_fix_line(self):
        err = self.fail_message("env: {}\nenv: {}\n")
        assert f"error: {CONFIG_PATH}:" in err
        assert f"fix: merge the duplicate entries in {CONFIG_PATH} into one" in err

    def test_other_yaml_errors_exit_with_fix(self):
        err = self.fail_message("env: [\n")
        assert f"error: {CONFIG_PATH} is not valid YAML" in err
        assert f"fix: fix the syntax in {CONFIG_PATH}" in err

    def test_unreadable_config_exits_with_fix(self):
        Path(CONFIG_PATH).write_text("")
        buf = io.StringIO()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("denied")), \
                contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as raised:
            Telos()
        assert raised.exception.code == 1
        assert f"error: cannot read {CONFIG_PATH}" in buf.getvalue()
        assert f"fix: check that {CONFIG_PATH} exists and is readable: chmod u+r {CONFIG_PATH}" in buf.getvalue()

    def test_config_without_duplicates_loads(self):
        loaded = self.load_config("env:\n  WEBCORE_PATH: ~/x\n")
        assert loaded.config["env"] == {"WEBCORE_PATH": "~/x"}


class TestConfigSavePreserves(InTelosDir):
    def test_save_keeps_comments_and_key_order(self):
        text = "# my config\nenv:\n  A: b  # extra env\nagent:\n  default: claude\n"
        Path(CONFIG_PATH).write_text(text)
        Telos().save()
        saved = Path(CONFIG_PATH).read_text()
        assert "# my config" in saved
        assert "# extra env" in saved
        assert saved.index("env:") < saved.index("agent:")


class TestProjectConfig(InTempDir):
    def test_projects_file_is_the_project_map(self):
        Path(".telos").mkdir()
        Path(CONFIG_PATH).write_text("env: {}\n")
        Path(PROJECTS_PATH).write_text("main: {repo: a, branch: main}\nlib: {repo: b}\n")
        t = Telos()
        self.assertEqual(t.projects["lib"], {"repo": "b", "branch": "develop", "mode": "rw"})
        self.assertEqual(t.projects["main"]["branch"], "main")

    def test_bad_mode_exits(self):
        Path(".telos").mkdir()
        Path(CONFIG_PATH).write_text("")
        Path(PROJECTS_PATH).write_text("main: {mode: rx}\n")
        self.assert_error(Telos, "project main: mode 'rx'", f"main.mode to rw or ro in {PROJECTS_PATH}")
