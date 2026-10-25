import contextlib
import io
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import load_yaml, telos, InTempDir, make_src, make_task
from telos.board import PROJECT_FILE
from telos.cli import common, init
from cli.test_project import make_remote, run


class TestCli(InTempDir):
    def test_no_args_prints_help(self):
        buf = io.StringIO()
        with mock.patch.object(sys, "argv", ["telos"]), contextlib.redirect_stdout(buf):
            assert telos.main() == 2
        out = buf.getvalue()
        assert "usage: telos" in out
        for cmd in ("init", "update", "idea", "propose", "plan", "ready", "next", "tree", "run"):
            assert cmd in out

    def test_help_leads_with_happy_path(self):
        description = telos.build_parser().description
        assert description.startswith(telos.HAPPY_PATH + "\n\nmore:\n")

    def test_old_command_names_are_gone(self):
        for old in ("add", "done", "pop"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                telos.build_parser().parse_args([old])

    def test_new_commands_parse(self):
        parser = telos.build_parser()
        assert parser.parse_args(["plan", "x"]).func is telos.cmd_plan
        assert parser.parse_args(["ready", "x"]).func is telos.cmd_ready
        assert parser.parse_args(["next"]).func is telos.cmd_next

    def run_main(self, *argv):
        """Run main() with `argv`; return its exit code."""
        with mock.patch.object(sys, "argv", ["telos", *argv]), \
                mock.patch.object(telos, "cmd_next", return_value=0), \
                mock.patch.object(init, "cmd_init", return_value=0):
            return telos.main()

    def test_refuses_outside_project(self):
        self.assert_error(
            lambda: self.run_main("next"),
            f"not a telos project: no .telos.yaml in {os.getcwd()}",
            "telos init",
        )
        assert os.listdir(".") == []

    def test_old_project_hint(self):
        Path("board").mkdir()
        self.assert_error(
            lambda: self.run_main("next"),
            "not a telos project",
            "touch .telos.yaml && telos update",
        )

    def test_empty_config_is_a_project(self):
        Path(common.CONFIG_PATH).touch()
        assert self.run_main("next") == 0

    def test_init_runs_without_config(self):
        assert self.run_main("init") == 0

    def run_main_raising(self, error):
        """Run `telos next` with cmd_next raising `error`; return (exit code, stderr)."""
        Path(common.CONFIG_PATH).touch()
        buf = io.StringIO()
        with mock.patch.object(sys, "argv", ["telos", "next"]), \
                mock.patch.object(telos, "cmd_next", side_effect=error), \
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
        Path(common.CONFIG_PATH).touch()
        with mock.patch.object(sys, "argv", ["telos", "next"]), \
                mock.patch.object(telos, "cmd_next", side_effect=ValueError("bad")), \
                contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as raised:
            telos.main()
        assert raised.exception.code == 1
        assert "error: unexpected ValueError: bad" in buf.getvalue()
        assert "fix: rerun with TELOS_DEBUG=1 and report the traceback" in buf.getvalue()

    def test_unexpected_exception_reraises_with_telos_debug(self):
        Path(common.CONFIG_PATH).touch()
        with mock.patch.object(sys, "argv", ["telos", "next"]), \
                mock.patch.object(telos, "cmd_next", side_effect=ValueError("bad")), \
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
        assert "why: the agent sandbox needs Linux or macOS" in err
        assert "fix: run `wsl --install`, then install and run telos inside WSL" in err

    def test_linux_is_not_refused(self):
        _, err = self.run_main("linux")
        assert "native Windows" not in err


class TestInit(InTempDir):
    def test_init_keeps_chosen_default_without_forcing_claude(self):
        args = SimpleNamespace(repo=None, branch="main")
        both = ["claude", "copilot"]
        with mock.patch.object(init, "detect_agents", return_value=both), \
                mock.patch("builtins.input", side_effect=["", "copilot"]), \
                mock.patch.object(common.Telos, "run_skill"):
            init.cmd_init(args)
        config = common.Telos().config
        assert config["agent"]["default"] == "copilot"
        assert not config["skills"]
        saved = load_yaml(Path(".telos.yaml").read_text())["agent"]
        assert saved["claude"]["cli"] == "claude"
        assert saved["copilot"]["cli"] == "copilot"


class TestStatusAndCompact(InTempDir):
    def test_status_lists_rw_projects_only(self):
        make_src()
        run("project", "add", make_remote("lib"))
        run("project", "add", make_remote("pinned"), "--ro")
        out = run("status")[1]
        self.assertIn("src          clean", out)
        self.assertIn("lib          clean", out)
        self.assertNotIn("pinned", out)

    def test_status_shows_archived_and_pending_compaction(self):
        make_src()
        self.assertIn("archived     0\n", run("status")[1])
        for name, pending in (("a", True), ("b", False), ("c", True)):
            Path("board/archive", name).mkdir(parents=True)
            if pending:
                Path("board/archive", name, telos.COMPACT_PENDING_MARKER).touch()
        self.assertIn("archived     3 (2 pending compaction)", run("status")[1])
        Path("board/archive/a", telos.COMPACT_PENDING_MARKER).unlink()
        Path("board/archive/c", telos.COMPACT_PENDING_MARKER).unlink()
        self.assertIn("archived     3\n", run("status")[1])

    def test_src_merge_does_not_hide_another_projects_changes(self):
        make_src()
        run("project", "add", make_remote("lib"))
        Path("lib/dirty.txt").write_text("x")
        merging = mock.Mock()
        merging.name = "some_task"
        with mock.patch.object(telos, "merging_task", return_value=merging):
            steps = telos.settle_steps(common.Telos(), "lib")
        self.assertEqual(len(steps), 1)
        self.assertIn("uncommitted changes", steps[0])
        self.assertNotIn("being merged", steps[0])

    def test_compact_uses_project_features_dir(self):
        run("project", "add", make_remote("lib"))
        path = make_task("done", "t")
        (path / PROJECT_FILE).write_text("lib\n")
        seen = {}

        def fake_skill(self, name, *args, allowed_dirs=None, interactive=True):
            seen["dirs"] = allowed_dirs
            Path(allowed_dirs[0], "x.md").write_text("# x\n")

        with mock.patch.object(common.Telos, "run_skill", fake_skill):
            self.assertTrue(telos.compact_task(common.Telos(), common.Task(str(path))))
        self.assertEqual(seen["dirs"], ["spec/lib/features"])

