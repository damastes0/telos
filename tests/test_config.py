import contextlib
import io
from pathlib import Path
from unittest import mock

from telos_loader import load_yaml, InTempDir, InTelosDir
from telos.config import CONFIG_PATH, PROJECTS_PATH
from telos.telos import Telos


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
    def test_legacy_src_is_the_main_project(self):
        Path(".telos.yaml").write_text("src: {repo: git@x:a.git, branch: main}\n")
        projects = Telos().projects
        self.assertEqual(projects["main"], {"repo": "git@x:a.git", "branch": "main", "mode": "rw"})
        self.assertNotIn("src", projects)

    def test_project_map_defaults_to_rw(self):
        Path(".telos.yaml").write_text("project:\n  src: {repo: a, branch: main}\n  lib: {repo: b}\n")
        t = Telos()
        self.assertEqual(t.projects["lib"], {"repo": "b", "branch": "develop", "mode": "rw"})
        self.assertEqual(t.projects["main"]["branch"], "main")

    def test_save_writes_the_projects_file_only(self):
        Path(".telos.yaml").write_text("src: {repo: a, branch: main}\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            Telos().save()
        self.assertNotIn("src", load_yaml(Path(CONFIG_PATH).read_text()))
        saved = load_yaml(Path(PROJECTS_PATH).read_text())
        self.assertEqual(saved["main"]["branch"], "main")
        self.assertNotIn("src", saved)
        # the stale old file stays, and the user is told to remove it
        self.assertTrue(Path(".telos.yaml").exists())
        self.assertIn(".telos.yaml is no longer read, remove it: git rm .telos.yaml", out.getvalue())

    def test_projects_file_is_the_project_map(self):
        Path(".telos").mkdir()
        Path(CONFIG_PATH).write_text("env: {}\n")
        Path(PROJECTS_PATH).write_text("src: {repo: a, branch: main}\nlib: {repo: b}\n")
        t = Telos()
        self.assertEqual(t.projects["lib"], {"repo": "b", "branch": "develop", "mode": "rw"})
        self.assertEqual(t.projects["main"]["branch"], "main")

    def test_main_entry_wins_over_a_src_entry(self):
        Path(".telos").mkdir()
        Path(CONFIG_PATH).write_text("env: {}\n")
        Path(PROJECTS_PATH).write_text("src: {repo: a, branch: old}\nmain: {repo: b, branch: new}\n")
        t = Telos()
        self.assertEqual(t.projects["main"]["branch"], "new")
        self.assertNotIn("src", t.projects)

    def test_bad_mode_exits(self):
        Path(".telos").mkdir()
        Path(CONFIG_PATH).write_text("")
        Path(PROJECTS_PATH).write_text("main: {mode: rx}\n")
        self.assert_error(Telos, "project main: mode 'rx'", f"main.mode to rw or ro in {PROJECTS_PATH}")
