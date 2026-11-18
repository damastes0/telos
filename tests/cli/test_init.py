import contextlib
import io
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import load_yaml, make_src, telos, InTempDir
from telos.agents import Agents
from telos.cli import init, plan, ready
from telos.cli import tree as tree_cmd
from telos.config import CONFIG_PATH, PROJECTS_PATH
from telos.telos import Telos


class TestCli(InTempDir):
    def test_no_args_prints_help(self):
        buf = io.StringIO()
        with mock.patch.object(sys, "argv", ["telos"]), contextlib.redirect_stdout(buf):
            assert telos.main() == 2
        out = buf.getvalue()
        assert "usage: telos" in out
        for cmd in ("init", "update", "idea", "propose", "plan", "ready", "tree", "run"):
            assert cmd in out

    def test_help_starts_with_first_section(self):
        description = telos.build_parser().description
        assert description.startswith("project setup")
        assert "more:" not in description

    def test_old_command_names_are_gone(self):
        for old in ("add", "done", "pop", "unready", "next"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                telos.build_parser().parse_args([old])

    def test_new_commands_parse(self):
        parser = telos.build_parser()
        assert parser.parse_args(["plan", "x"]).func is plan.cmd_plan
        assert parser.parse_args(["ready", "x"]).func is ready.cmd_ready
        assert parser.parse_args(["tree"]).func is tree_cmd.cmd_tree

    def run_main(self, *argv):
        """Run main() with `argv`; return its exit code."""
        with mock.patch.object(sys, "argv", ["telos", *argv]), \
                mock.patch.object(tree_cmd, "cmd_tree", return_value=0), \
                mock.patch.object(init, "cmd_init", return_value=0):
            return telos.main()

    def test_refuses_outside_project(self):
        self.assert_error(
            lambda: self.run_main("tree"),
            f"not a telos project: no {CONFIG_PATH} in {os.getcwd()}",
            "telos init",
        )
        assert os.listdir(".") == []

    def test_old_project_hint(self):
        Path("board").mkdir()
        self.assert_error(
            lambda: self.run_main("tree"),
            "not a telos project",
            "mkdir -p .telos && touch .telos/config.yml && telos update",
        )

    def test_old_layout_is_refused_by_every_command(self):
        Path(".telos.yaml").touch()
        for command in ("status", "init"):
            with self.subTest(command=command):
                self.assert_error(
                    lambda: self.run_main(command),
                    f"{os.getcwd()}/.telos.yaml is the telos 0.5.0 layout, no longer supported",
                    "move clones to projects/<name>/, then run telos update",
                )

    def test_new_config_wins_over_old_layout(self):
        Path(".telos.yaml").touch()
        self.touch_config()
        assert self.run_main("tree") == 0

    def test_help_works_without_config(self):
        with self.assertRaises(SystemExit) as raised, \
                contextlib.redirect_stdout(io.StringIO()):
            self.run_main("-h")
        assert raised.exception.code == 0

    def touch_config(self):
        Path(CONFIG_PATH).parent.mkdir(exist_ok=True)
        Path(CONFIG_PATH).touch()

    def test_empty_config_is_a_project(self):
        self.touch_config()
        assert self.run_main("tree") == 0

    def test_init_runs_without_config(self):
        assert self.run_main("init") == 0

    def run_main_raising(self, error):
        """Run `telos tree` with cmd_tree raising `error`; return (exit code, stderr)."""
        self.touch_config()
        buf = io.StringIO()
        with mock.patch.object(sys, "argv", ["telos", "tree"]), \
                mock.patch.object(tree_cmd, "cmd_tree", side_effect=error), \
                contextlib.redirect_stderr(buf):
            code = telos.main()
        assert "Traceback" not in buf.getvalue()
        return code, buf.getvalue()

    def test_ctrl_c_prints_interrupted(self):
        code, err = self.run_main_raising(KeyboardInterrupt())
        assert code == 130
        assert err == "interrupted\n"

    def test_failed_subprocess_prints_one_line(self):
        error = subprocess.CalledProcessError(3, ["git", "push"], stderr="boom")
        code, err = self.run_main_raising(error)
        assert code == 1
        assert "error: git push failed (exit 3)" in err
        assert "boom" in err
        assert "fix: run the command above by hand to see why it failed" in err

    def test_unexpected_exception_message(self):
        buf = io.StringIO()
        self.touch_config()
        with mock.patch.object(sys, "argv", ["telos", "tree"]), \
                mock.patch.object(tree_cmd, "cmd_tree", side_effect=ValueError("bad")), \
                contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as raised:
            telos.main()
        assert raised.exception.code == 1
        assert "error: unexpected ValueError: bad" in buf.getvalue()
        assert "fix: rerun with TELOS_DEBUG=1 and report the traceback" in buf.getvalue()

    def test_unexpected_exception_reraises_with_telos_debug(self):
        self.touch_config()
        with mock.patch.object(sys, "argv", ["telos", "tree"]), \
                mock.patch.object(tree_cmd, "cmd_tree", side_effect=ValueError("bad")), \
                mock.patch.dict(os.environ, {"TELOS_DEBUG": "1"}), \
                self.assertRaises(ValueError):
            telos.main()


class TestPlatform(InTempDir):
    def run_main(self, platform):
        buf = io.StringIO()
        with mock.patch.object(sys, "platform", platform), \
                mock.patch.object(sys, "argv", ["telos", "--version"]), \
                contextlib.redirect_stderr(buf), contextlib.redirect_stdout(io.StringIO()):
            try:
                code = telos.main()
            except SystemExit as exit_:
                code = exit_.code
        return code, buf.getvalue()

    def test_native_windows_is_refused(self):
        code, err = self.run_main("win32")
        assert code == 1
        assert "error: telos does not run on native Windows" in err
        assert "fix: run `wsl --install`, then install and run telos inside WSL" in err

    def test_linux_is_not_refused(self):
        _, err = self.run_main("linux")
        assert "native Windows" not in err


class TestInit(InTempDir):
    def assert_init_refuses(self, content):
        Path(CONFIG_PATH).parent.mkdir()
        Path(CONFIG_PATH).write_text(content)
        before = Path(CONFIG_PATH).read_bytes()
        self.assert_error(
            lambda: init.cmd_init(SimpleNamespace(repo="", branch="develop")),
            "telos is already initialized here",
            "telos update",
        )
        assert Path(CONFIG_PATH).read_bytes() == before

    def test_init_refuses_existing_config(self):
        self.assert_init_refuses("agent:\n  default: claude\n")

    def test_init_refuses_empty_config(self):
        self.assert_init_refuses("")

    def test_init_clones_into_projects_and_gitignores_it(self):
        make_src("origin")
        args = SimpleNamespace(repo=os.path.abspath("origin"), branch="develop")
        with mock.patch.object(Agents, "detect", return_value=[]), \
                mock.patch.object(Telos, "run_skill"):
            init.cmd_init(args)
        assert Path("projects/main/.git").is_dir()
        assert not Path("src").exists()
        assert "projects/" in Path(".gitignore").read_text().splitlines()

    def test_init_without_repo_still_gitignores_projects(self):
        args = SimpleNamespace(repo="", branch="develop")
        with mock.patch.object(Agents, "detect", return_value=[]), \
                mock.patch.object(Telos, "run_skill"):
            init.cmd_init(args)
        assert Path(".gitignore").read_text() == "projects/\n"

    def test_init_appends_projects_to_an_existing_gitignore(self):
        Path(".gitignore").write_text("build")
        args = SimpleNamespace(repo="", branch="develop")
        with mock.patch.object(Agents, "detect", return_value=[]), \
                mock.patch.object(Telos, "run_skill"):
            init.cmd_init(args)
        assert Path(".gitignore").read_text() == "build\nprojects/\n"

    def test_init_keeps_chosen_default_without_forcing_claude(self):
        args = SimpleNamespace(repo=None, branch="main")
        both = ["claude", "copilot"]
        with mock.patch.object(Agents, "detect", return_value=both), \
                mock.patch("builtins.input", side_effect=["", "copilot"]), \
                mock.patch.object(Telos, "run_skill"):
            init.cmd_init(args)
        config = Telos().config
        assert config["agent"]["default"] == "copilot"
        assert not config["skills"]
        saved = load_yaml(Path(CONFIG_PATH).read_text())["agent"]
        assert saved["claude"]["cli"] == "claude"
        assert saved["copilot"]["cli"] == "copilot"
        assert load_yaml(Path(PROJECTS_PATH).read_text())["main"]["branch"] == "main"
