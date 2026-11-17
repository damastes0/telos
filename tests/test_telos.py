import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from telos_loader import InTempDir, InTelosDir, make_src, make_task, make_task_dir
from telos.config import CONFIG_PATH, PROJECTS_PATH
from telos.telos import Telos, sandbox_prefix


class TestRunSkillModel(InTelosDir):
    def model_for(self, name):
        """The --model run_skill passes to claude for skill `name`."""
        with mock.patch.object(subprocess, "run") as run:
            Telos().run_skill(name)
        cmd = run.call_args_list[-1].args[0]
        return cmd[cmd.index("--model") + 1] if "--model" in cmd else None

    def test_no_model_configured_passes_no_model_flag(self):
        assert self.model_for("telos-init") is None

    def test_agent_model_is_default_for_skills_not_listed(self):
        Path(CONFIG_PATH).write_text("agent:\n  claude:\n    model: haiku\n")
        assert self.model_for("telos-rebase") == "haiku"
        assert self.model_for("telos-ready") == "haiku"

    def test_skill_model_beats_agent_model(self):
        Path(CONFIG_PATH).write_text(
            "agent:\n  claude:\n    model: haiku\nskills:\n  review:\n    model: sonnet\n"
        )
        assert self.model_for("telos-review") == "sonnet"
        assert self.model_for("telos-ready") == "haiku"

    def test_skill_agent_beats_default_agent(self):
        Path(CONFIG_PATH).write_text(
            "agent:\n  default: claude\n  copilot:\n    model: sonnet\n"
            "skills:\n  ready:\n    agent: copilot\n"
        )
        with mock.patch.object(subprocess, "run") as run:
            Telos().run_skill("telos-ready")
            assert run.call_args.args[0][0] == "copilot"
            Telos().run_skill("telos-idea")
            assert run.call_args.args[0][0] == "claude"
        assert self.model_for("telos-ready") == "sonnet"

    def test_copilot_runs_interactively_in_project_root(self):
        Path(CONFIG_PATH).write_text("agent:\n  default: copilot\n")
        with mock.patch.object(subprocess, "run") as run:
            Telos().run_skill("telos-ready")
        call = run.call_args
        cmd = call.args[0]
        assert cmd[:3] == ["copilot", "-i", "/telos-ready"]
        assert cmd[cmd.index("--add-dir") + 1] == os.getcwd()
        assert call.kwargs.get("cwd") is None
        for flag in ("-p", "--sandbox", "--allow-all-tools", "--settings", "--allowedTools"):
            assert flag not in cmd

    def test_unknown_agent_exits(self):
        Path(CONFIG_PATH).write_text("agent:\n  default: nope\n")
        self.assert_error(
            lambda: Telos().run_skill("telos-ready"),
            "unknown agent nope",
            CONFIG_PATH,
        )

    def test_agent_model_is_per_agent(self):
        Path(CONFIG_PATH).write_text(
            "agent:\n  claude:\n    model: haiku\nskills:\n  ready:\n    agent: copilot\n"
        )
        assert self.model_for("telos-ready") is None
        assert self.model_for("telos-idea") == "haiku"

    def test_legacy_agent_model_becomes_claude_model(self):
        Path(CONFIG_PATH).write_text(
            "agent:\n  model: haiku\nskills:\n  ready:\n    agent: copilot\n"
        )
        config = Telos().config
        assert config["agent"]["claude"]["model"] == "haiku"
        assert "model" not in config["agent"]
        assert self.model_for("telos-ready") is None
        assert self.model_for("telos-idea") == "haiku"

    def test_empty_agent_stanzas_are_not_saved(self):
        t = Telos()
        t.config["agent"].update(default="claude", claude={}, copilot={"model": "x"})
        t.save()
        agent = Telos().config["agent"]
        assert "claude" not in agent and agent["copilot"] == {"model": "x"}

    def test_skill_model_alone_leaves_other_skills_unset(self):
        Path(CONFIG_PATH).write_text("skills:\n  ready:\n    model: opus\n")
        assert self.model_for("telos-ready") == "opus"
        assert self.model_for("telos-idea") is None

    def test_partial_config_falls_back_to_defaults(self):
        Path(CONFIG_PATH).write_text("env:\n  A: b\n")
        telos = Telos()
        assert telos.config["env"] == {"A": "b"}
        assert telos.projects["main"]["branch"] == "develop"
        assert self.model_for("telos-init") is None


class TestSkillEnv(InTelosDir):
    def env(self, config="env:\n  WEBCORE_PATH: ~/x\n", **shell):
        if config:
            Path(CONFIG_PATH).write_text(config)
        with mock.patch.dict(os.environ, shell):
            if "WEBCORE_PATH" not in shell:
                os.environ.pop("WEBCORE_PATH", None)
            return Telos().skill_env()

    def test_config_value_set_and_home_expanded(self):
        assert self.env()["WEBCORE_PATH"] == os.path.expanduser("~/x")

    def test_shell_value_wins(self):
        assert self.env(WEBCORE_PATH="/shell")["WEBCORE_PATH"] == "/shell"

    def test_no_env_section(self):
        assert "WEBCORE_PATH" not in self.env(config="")


class TestGitIdentityAtStart(InTempDir):
    KEYS = ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL")

    def start(self, **shell):
        """Build Telos in a repo whose identity is only in its local config."""
        subprocess.run(["git", "init", "-q"], check=True)
        subprocess.run(["git", "config", "user.name", "Local Name"], check=True)
        subprocess.run(["git", "config", "user.email", "local@example.com"], check=True)
        isolated = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
        with mock.patch.dict(os.environ, {**isolated, **shell}):
            for key in self.KEYS:
                if key not in shell:
                    os.environ.pop(key, None)
            Telos()
            return {key: os.environ.get(key) for key in self.KEYS}

    def test_local_identity_is_exported(self):
        self.assertEqual(
            self.start(),
            {
                "GIT_AUTHOR_NAME": "Local Name",
                "GIT_COMMITTER_NAME": "Local Name",
                "GIT_AUTHOR_EMAIL": "local@example.com",
                "GIT_COMMITTER_EMAIL": "local@example.com",
            },
        )

    def test_shell_identity_wins(self):
        got = self.start(GIT_AUTHOR_NAME="Shell Name")
        assert got["GIT_AUTHOR_NAME"] == "Shell Name"
        assert got["GIT_COMMITTER_NAME"] == "Local Name"


class TestRunSkillInteractive(InTempDir):
    def run_call(self, name="telos-review"):
        with mock.patch.object(subprocess, "run") as run:
            Telos().run_skill(name)
        return run.call_args_list[-1]

    def test_claude_runs_interactively_in_project_root(self):
        call = self.run_call()
        assert call.args[0] == ["claude", "/telos-review"]
        assert call.kwargs.get("cwd") is None
        # the user types into an interactive session: stdin is inherited
        assert call.kwargs.get("stdin") is None

    def test_no_tty_still_runs_interactively(self):
        with mock.patch.object(sys.stdin, "isatty", return_value=False):
            cmd = self.run_call().args[0]
        assert cmd == ["claude", "/telos-review"]


def bwrap_runs():
    if not shutil.which("bwrap"):
        return False
    probe = subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"], capture_output=True)
    return probe.returncode == 0


class TestRunStageSandbox(InTelosDir):
    def stage_cmd(self, config=""):
        """(bwrap prefix, agent argv) that run_stage launches for task x in review."""
        if config:
            Path(CONFIG_PATH).write_text(config)
        make_task_dir(Path("board/review/x"))
        task = Telos().board.review.task("x")
        # the agents' state lives in a fake home: only claude has run there
        os.mkdir(".claude")
        fake_home = mock.patch.dict(os.environ, {"HOME": os.getcwd()})
        bwrap_found = mock.patch.object(shutil, "which", return_value="/usr/bin/bwrap")
        with mock.patch.object(subprocess, "run") as run, bwrap_found, fake_home:
            Telos().run_stage("review", task)
        assert run.call_args.kwargs["stdin"] == subprocess.DEVNULL
        cmd = run.call_args.args[0]
        split = cmd.index("--") + 1
        return cmd[:split], cmd[split:]

    def binds(self, prefix):
        return [prefix[i + 1] for i, arg in enumerate(prefix) if arg == "--bind"]

    def test_claude_stage_is_headless_inside_the_sandbox(self):
        prefix, agent = self.stage_cmd("skills:\n  review:\n    model: sonnet\n")
        assert prefix[0] == "bwrap"
        # writable: temp, the task dir and the claude state that exists
        assert self.binds(prefix) == [
            os.path.realpath(tempfile.gettempdir()),
            os.path.realpath("board/review/x"),
            os.path.realpath(".claude"),
        ]
        assert agent == [
            "claude", "-p", "/telos-run review x",
            "--dangerously-skip-permissions", "--model", "sonnet",
        ]

    def test_copilot_stage_is_headless_inside_the_sandbox(self):
        prefix, agent = self.stage_cmd("agent:\n  default: copilot\n")
        assert prefix[0] == "bwrap"
        # the claude state is not copilot's: it stays read-only
        assert os.path.realpath(".claude") not in self.binds(prefix)
        assert agent == [
            "copilot", "-p", "/telos-run review x", "--allow-all", "--no-ask-user",
            "--add-dir", os.getcwd(),
        ]

    def test_cli_override_names_the_agent_not_bwrap(self):
        prefix, agent = self.stage_cmd("agent:\n  claude:\n    cli: my-claude\n")
        assert prefix[0] == "bwrap"
        assert agent[0] == "my-claude"

    def test_prefix_makes_only_the_given_paths_writable(self):
        os.mkdir("task")
        os.mkdir("state")
        with mock.patch.object(shutil, "which", return_value="/usr/bin/bwrap"):
            prefix = sandbox_prefix("task", ["state", "never_created"])
        assert prefix[:8] == [
            "bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
        ]
        assert self.binds(prefix) == [
            os.path.realpath(tempfile.gettempdir()),
            os.path.realpath("task"),
            os.path.realpath("state"),
        ]
        assert prefix[-3:] == ["--new-session", "--die-with-parent", "--"]

    @unittest.skipUnless(bwrap_runs(), "bwrap cannot run here")
    def test_real_sandbox_allows_task_dir_writes_and_blocks_others(self):
        os.mkdir("task")
        prefix = sandbox_prefix("task", [])
        subprocess.run(prefix + ["touch", os.path.realpath("task/inside")], check=True)
        assert os.path.exists("task/inside")
        # outside the task dir and the system temp dir: must stay read-only
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as outside:
            probe = Path(outside) / "probe"
            result = subprocess.run(prefix + ["touch", str(probe)], capture_output=True)
            assert result.returncode != 0
            assert not probe.exists()

    def test_prefix_makes_clone_git_hooks_and_config_read_only(self):
        os.makedirs("task/src/.git/hooks")
        Path("task/src/.git/config").write_text("")
        with mock.patch.object(shutil, "which", return_value="/usr/bin/bwrap"):
            prefix = sandbox_prefix("task", [])
        task_bind = ["--bind", os.path.realpath("task")]
        task_at = next(
            i for i in range(len(prefix)) if prefix[i : i + 2] == task_bind
        )
        for name in ("config", "hooks"):
            real = os.path.realpath(f"task/src/.git/{name}")
            ro = ["--ro-bind", real, real]
            at = next(i for i in range(len(prefix)) if prefix[i : i + 3] == ro)
            assert at > task_at

    def test_prefix_without_a_clone_adds_no_ro_bind(self):
        os.mkdir("task")
        with mock.patch.object(shutil, "which", return_value="/usr/bin/bwrap"):
            prefix = sandbox_prefix("task", [])
        assert prefix.count("--ro-bind") == 1  # only the root

    def test_missing_bwrap_exits_with_a_fix(self):
        make_task_dir(Path("board/review/x"))
        task = Telos().board.review.task("x")
        with mock.patch.object(shutil, "which", return_value=None):
            self.assert_error(
                lambda: Telos().run_stage("review", task),
                "bwrap is not installed",
                "install bubblewrap",
            )


class TestStageSkills:
    def test_stages_are_references_of_telos_run_not_skills(self):
        skills_dir = Path(__file__).parent.parent / "telos" / "templates" / "skills"
        for stage in ["rebase", "inprogress", "review"]:
            assert (skills_dir / "telos-run" / "references" / f"{stage}.md.j2").is_file()
            assert not (skills_dir / f"telos-{stage}").exists()


class TestConfigShape(InTelosDir):
    def load(self, text):
        Path(CONFIG_PATH).write_text(text)
        return Telos()

    def test_scalar_section_names_the_section(self):
        err = self.assert_error(
            lambda: self.load("agent: claude\n"),
            "agent must be a mapping",
            f"edit agent in {CONFIG_PATH}",
        )
        assert "TypeError" not in err

    def test_scalar_project_names_the_project(self):
        Path(PROJECTS_PATH).write_text("api: some-url\n")
        err = self.assert_error(
            lambda: self.load(""),
            "api must be a mapping",
            f"edit api in {PROJECTS_PATH}",
        )
        assert "TypeError" not in err

    def test_list_top_level_names_the_file(self):
        err = self.assert_error(
            lambda: self.load("- a\n- b\n"),
            "top level must be a mapping",
            f"edit the top level of {CONFIG_PATH}",
        )
        assert "TypeError" not in err

    def test_empty_section_and_project_still_load(self):
        Path(PROJECTS_PATH).write_text("api:\n")
        self.load("agent:\n")


class TestProjectsDir(InTelosDir):
    def update(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            Telos().update()
        return out.getvalue()

    def test_repo_resolves_to_projects_dir(self):
        make_src()
        assert Telos().repo("main").path == "projects/main"

    def test_repo_falls_back_to_the_old_path(self):
        make_src("src")
        telos = Telos()
        assert telos.repo("main").path == "src"
        assert telos.repo("main").rev("develop")

    def test_repo_falls_back_to_projects_src(self):
        make_src("projects/src")
        assert Telos().repo("main").path == "projects/src"

    def test_repo_prefers_projects_dir_when_both_exist(self):
        make_src("src")
        make_src()
        assert Telos().repo("main").path == "projects/main"

    def test_task_clone_works_from_the_old_path(self):
        make_src("src")
        make_task("ready", "a")
        telos = Telos()
        task = telos.board.ready.task("a")
        task.src.clone(telos.repo("main").path, "develop", "a")
        assert task.src.rev("a")

    def test_update_moves_every_clone_and_gitignores_projects(self):
        Path(PROJECTS_PATH).write_text("lib:\n")
        make_src("src")
        make_src("lib")
        out = self.update()
        assert Path("projects/main/.git").is_dir() and Path("projects/lib/.git").is_dir()
        assert not Path("src").exists() and not Path("lib").exists()
        assert not Path("projects/src").exists()
        assert "moved src/ to projects/src/" in out and "moved lib/ to projects/lib/" in out
        assert "moved projects/src/ to projects/main/" in out
        assert Path(".gitignore").read_text() == "projects/\n"

    def test_update_repoints_existing_task_clones(self):
        make_src("src")
        make_task("ready", "a")
        telos = Telos()
        task = telos.board.ready.task("a")
        task.src.clone(telos.repo("main").path, "develop", "a")
        out = self.update()
        assert "pointed" in out
        assert task.src.refresh("develop")

    def test_second_update_moves_nothing(self):
        make_src("src")
        self.update()
        assert "moved" not in self.update()
        assert Path(".gitignore").read_text() == "projects/\n"

    def test_update_appends_to_an_existing_gitignore(self):
        Path(".gitignore").write_text("build")
        make_src("src")
        self.update()
        assert Path(".gitignore").read_text() == "build\nprojects/\n"

    def test_update_refuses_when_both_paths_exist_and_moves_nothing(self):
        Path(PROJECTS_PATH).write_text("lib:\n")
        make_src("src")
        make_src("lib")
        make_src("projects/lib")
        self.assert_error(
            self.update,
            "cannot move lib/ to projects/lib/: projects/lib already exists",
            "remove one of lib/ or projects/lib/, then run telos update",
        )
        assert Path("src/.git").is_dir() and Path("lib/.git").is_dir()
        assert not Path("projects/src").exists()
