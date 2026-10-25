import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import dump_yaml, load_yaml, telos, InTempDir, make_src, make_task


def _menu(answers, **kw):
    """Run select_menu(["a", "b", "c"]) with `answers` typed at the prompt."""
    with mock.patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(io.StringIO()):
        return telos.select_menu(["a", "b", "c"], "pick", **kw)


def _make_task(path):
    """Create a task dir; a propose one gets the description a proposal has."""
    Path(path).mkdir(parents=True)
    if Path(path).parent.name == "propose":
        Path(path, "description.md").write_text("description")


class TestMenu(InTempDir):
    def test_order_and_label(self):
        specs = {
            "zeta": (None, None),
            "beta": (1, "feature"),
            "alpha": (1, "feature"),
            "bug_fix": (1, "bug"),
            "urgent_one": (0, None),
            "typed_only": (None, "bug"),
        }
        tasks = [
            telos.Task(str(make_task("backlog", name, type=kind, priority=priority)))
            for name, (priority, kind) in specs.items()
        ]

        ordered = [task.name for task in telos.menu_order(tasks)]
        assert ordered == ["urgent_one", "bug_fix", "alpha", "beta", "typed_only", "zeta"]

        labels = {task.name: telos.menu_label(task) for task in tasks}
        assert labels["zeta"] == "zeta"
        assert labels["typed_only"] == "typed_only  [bug]"
        assert labels["bug_fix"] == "bug_fix  [P1 bug]"


class TestCli(InTempDir):
    def test_select_menu(self):
        assert _menu([""]) == "a"
        assert _menu(["2"]) == "b"
        assert _menu(["3"]) == "c"
        assert _menu(["4"], allow_none=True) is None
        assert _menu([""], allow_none=True, default="None") is None
        assert _menu([""], default="b") == "b"
        assert _menu(["4", "x", "2"]) == "b"  # invalid entries re-prompt

    def test_select_menu_labels(self):
        buf = io.StringIO()
        with mock.patch("builtins.input", return_value="2"), contextlib.redirect_stdout(buf):
            pick = telos.select_menu(["a_b", "c_d"], "pick", allow_none=True, labels=["a b", "c d"])
        assert pick == "c_d"
        assert "1. a b" in buf.getvalue() and "a_b" not in buf.getvalue()
        assert "3. None" in buf.getvalue()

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
                mock.patch.object(telos, "cmd_init", return_value=0):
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
        Path(telos.CONFIG_PATH).touch()
        assert self.run_main("next") == 0

    def test_init_runs_without_config(self):
        assert self.run_main("init") == 0

    def test_rules_command_runs_skill(self):
        assert telos.build_parser().parse_args(["rules"]).func is telos.cmd_rules
        with mock.patch.object(telos.Telos, "run_skill") as run_skill:
            telos.cmd_rules(SimpleNamespace())
        run_skill.assert_called_once_with("telos-rules")

    def run_main_raising(self, error):
        """Run `telos next` with cmd_next raising `error`; return (exit code, stderr)."""
        Path(telos.CONFIG_PATH).touch()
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
        error = telos.subprocess.CalledProcessError(3, ["git", "push"], stderr="boom")
        code, err = self.run_main_raising(error)
        assert code == 1
        assert "error: git push failed (exit 3)" in err
        assert "boom" in err
        assert "fix: run the command above by hand to see why it failed" in err

    def test_unexpected_exception_message(self):
        buf = io.StringIO()
        Path(telos.CONFIG_PATH).touch()
        with mock.patch.object(sys, "argv", ["telos", "next"]), \
                mock.patch.object(telos, "cmd_next", side_effect=ValueError("bad")), \
                contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as raised:
            telos.main()
        assert raised.exception.code == 1
        assert "error: unexpected ValueError: bad" in buf.getvalue()
        assert "fix: rerun with TELOS_DEBUG=1 and report the traceback" in buf.getvalue()

    def test_unexpected_exception_reraises_with_telos_debug(self):
        Path(telos.CONFIG_PATH).touch()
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


class TestRunSkillModel(InTempDir):
    def model_for(self, name, **kwargs):
        """The --model run_skill passes to claude for skill `name`."""
        with mock.patch.object(telos.subprocess, "run") as run:
            telos.Telos().run_skill(name, interactive=False, **kwargs)
        cmd = run.call_args_list[-1].args[0]
        return cmd[cmd.index("--model") + 1] if "--model" in cmd else None

    def test_no_model_configured_passes_no_model_flag(self):
        assert self.model_for("telos-init") is None

    def test_agent_model_is_default_for_skills_not_listed(self):
        Path(telos.CONFIG_PATH).write_text("agent:\n  claude:\n    model: haiku\n")
        assert self.model_for("telos-rebase") == "haiku"
        assert self.model_for("telos-ready") == "haiku"

    def test_skill_model_beats_agent_model(self):
        Path(telos.CONFIG_PATH).write_text(
            "agent:\n  claude:\n    model: haiku\nskills:\n  review:\n    model: sonnet\n"
        )
        assert self.model_for("telos-review") == "sonnet"
        assert self.model_for("telos-ready") == "haiku"

    def test_skill_agent_beats_default_agent(self):
        Path(telos.CONFIG_PATH).write_text(
            "agent:\n  default: claude\n  copilot:\n    model: sonnet\n"
            "skills:\n  ready:\n    agent: copilot\n"
        )
        with mock.patch.object(telos.subprocess, "run") as run:
            telos.Telos().run_skill("telos-ready", interactive=False)
            assert run.call_args.args[0][0] == "copilot"
            telos.Telos().run_skill("telos-idea", interactive=False)
            assert run.call_args.args[0][0] == "claude"
        assert self.model_for("telos-ready") == "sonnet"

    def test_copilot_argv_has_no_claude_only_flags(self):
        Path(telos.CONFIG_PATH).write_text("agent:\n  default: copilot\n")
        with mock.patch.object(telos.subprocess, "run") as run:
            telos.Telos().run_skill("telos-ready", interactive=False)
        cmd = run.call_args.args[0]
        assert cmd[:2] == ["copilot", "-p"]
        for flag in ("--settings", "--append-system-prompt", "--allowedTools"):
            assert flag not in cmd

    def test_copilot_sandboxes_task_run_in_task_dir(self):
        Path(telos.CONFIG_PATH).write_text("agent:\n  default: copilot\n")
        os.makedirs("task")
        err = io.StringIO()
        with mock.patch.object(telos.subprocess, "run") as run, \
                contextlib.redirect_stderr(err):
            telos.Telos().run_skill("telos-ready", allowed_dirs=["task"], interactive=False)
        cmd = run.call_args.args[0]
        assert cmd[0] == "copilot" and os.path.abspath("task") in cmd
        assert "--sandbox" in cmd and "--allow-all-tools" in cmd
        assert run.call_args.kwargs["cwd"] == os.path.abspath("task")
        assert err.getvalue() == ""
        for flag in ("--settings", "--append-system-prompt", "--allowedTools"):
            assert flag not in cmd

    def test_copilot_add_dirs_are_resolved_and_warn_read_only(self):
        Path(telos.CONFIG_PATH).write_text("agent:\n  default: copilot\n")
        for name in ("board/review/t", "board/todo/t"):
            Path(name).mkdir(parents=True)
        err = io.StringIO()
        with mock.patch.object(telos.subprocess, "run") as run, \
                contextlib.redirect_stderr(err):
            telos.Telos().run_skill(
                "telos-ready", allowed_dirs=["board/*/t"], interactive=False
            )
        cmd = run.call_args.args[0]
        add_dirs = [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "--add-dir"]
        assert f"{os.getcwd()}/board/todo/t" in add_dirs
        assert all(os.path.isabs(d) and "*" not in d for d in add_dirs)
        assert "stay read-only (unlike claude)" in err.getvalue()

    def test_copilot_warns_when_sandbox_allow_is_set(self):
        Path(telos.CONFIG_PATH).write_text(
            "agent:\n  default: copilot\nsandbox:\n  allow: [/venv]\n"
        )
        os.makedirs("task")
        err = io.StringIO()
        with mock.patch.object(telos.subprocess, "run"), \
                contextlib.redirect_stderr(err):
            telos.Telos().run_skill("telos-ready", allowed_dirs=["task"], interactive=False)
        assert "/venv stay read-only" in err.getvalue()

    def test_unknown_agent_exits(self):
        Path(telos.CONFIG_PATH).write_text("agent:\n  default: nope\n")
        self.assert_error(
            lambda: telos.Telos().run_skill("telos-ready", interactive=False),
            "unknown agent nope",
            telos.CONFIG_PATH,
        )

    def test_agent_model_is_per_agent(self):
        Path(telos.CONFIG_PATH).write_text(
            "agent:\n  claude:\n    model: haiku\nskills:\n  ready:\n    agent: copilot\n"
        )
        assert self.model_for("telos-ready") is None
        assert self.model_for("telos-idea") == "haiku"

    def test_legacy_agent_model_becomes_claude_model(self):
        Path(telos.CONFIG_PATH).write_text(
            "agent:\n  model: haiku\nskills:\n  ready:\n    agent: copilot\n"
        )
        config = telos.Telos().config
        assert config["agent"]["claude"]["model"] == "haiku"
        assert "model" not in config["agent"]
        assert self.model_for("telos-ready") is None
        assert self.model_for("telos-idea") == "haiku"

    def test_choose_agents_branches(self):
        assert telos.choose_agents([]) == ([], None)
        assert telos.choose_agents(["claude"]) == (["claude"], "claude")
        both = ["claude", "copilot"]
        with mock.patch("builtins.input", side_effect=["copilot", ""]):
            assert telos.choose_agents(both) == (["copilot"], "copilot")
        with mock.patch("builtins.input", side_effect=["", "copilot"]):
            assert telos.choose_agents(both) == (both, "copilot")
        with mock.patch("builtins.input", side_effect=["", "bogus"]):
            assert telos.choose_agents(both) == (both, "claude")

    def test_init_keeps_chosen_default_without_forcing_claude(self):
        args = SimpleNamespace(repo=None, branch="main")
        both = ["claude", "copilot"]
        with mock.patch.object(telos, "detect_agents", return_value=both), \
                mock.patch("builtins.input", side_effect=["", "copilot"]), \
                mock.patch.object(telos.Telos, "run_skill"):
            telos.cmd_init(args)
        config = telos.Telos().config
        assert config["agent"]["default"] == "copilot"
        assert not config["skills"]
        saved = load_yaml(Path(".telos.yaml").read_text())["agent"]
        assert saved["claude"]["cli"] == "claude"
        assert saved["copilot"]["cli"] == "copilot"

    def test_update_adds_detected_agents_and_keeps_default(self):
        both = ["claude", "copilot"]
        with mock.patch.object(telos, "detect_agents", return_value=both):
            telos.cmd_update(SimpleNamespace())
            assert telos.Telos().config["agent"]["default"] == "claude"
            config = load_yaml(Path(".telos.yaml").read_text())
            assert config["agent"]["claude"]["cli"] == "claude"
            assert config["agent"]["copilot"]["cli"] == "copilot"
            config["agent"]["default"] = "copilot"
            Path(".telos.yaml").write_text(dump_yaml(config))
            telos.cmd_update(SimpleNamespace())
        assert telos.Telos().config["agent"]["default"] == "copilot"

    def test_detect_agents_uses_registry_and_path(self):
        found = lambda cli: "/bin/copilot" if cli == "copilot" else None
        with mock.patch.object(telos.shutil, "which", found):
            assert telos.detect_agents() == ["copilot"]

    def test_empty_agent_stanzas_are_not_saved(self):
        t = telos.Telos()
        t.config["agent"].update(default="claude", claude={}, copilot={"model": "x"})
        t.save()
        agent = telos.Telos().config["agent"]
        assert "claude" not in agent and agent["copilot"] == {"model": "x"}

    def test_skill_model_alone_leaves_other_skills_unset(self):
        Path(telos.CONFIG_PATH).write_text("skills:\n  ready:\n    model: opus\n")
        assert self.model_for("telos-ready") == "opus"
        assert self.model_for("telos-idea") is None

    def test_partial_config_falls_back_to_defaults(self):
        Path(telos.CONFIG_PATH).write_text("sandbox:\n  allow: [~/venv]\n")
        config = telos.Telos().config
        assert config["sandbox"]["allow"] == ["~/venv"]
        assert config["src"]["branch"] == "develop"
        assert self.model_for("telos-init") is None


class TestSkillEnv(InTempDir):
    def env(self, config="env:\n  WEBCORE_PATH: ~/x\n", **shell):
        if config:
            Path(telos.CONFIG_PATH).write_text(config)
        with mock.patch.dict(os.environ, shell):
            if "WEBCORE_PATH" not in shell:
                os.environ.pop("WEBCORE_PATH", None)
            return telos.Telos().skill_env()

    def test_config_value_set_and_home_expanded(self):
        assert self.env()["WEBCORE_PATH"] == os.path.expanduser("~/x")

    def test_shell_value_wins(self):
        assert self.env(WEBCORE_PATH="/shell")["WEBCORE_PATH"] == "/shell"

    def test_no_env_section(self):
        assert "WEBCORE_PATH" not in self.env(config="")


class TestRunSkillSandbox(InTempDir):
    def run_call(self, **kwargs):
        with mock.patch.object(telos.subprocess, "run") as run:
            telos.Telos().run_skill("telos-review", interactive=False, **kwargs)
        return run.call_args_list[-1]

    def test_allowed_dirs_scope_bash_writes(self):
        Path(telos.CONFIG_PATH).write_text("sandbox:\n  allow: [/venv]\n")
        for name in ("board/review/t", "board/todo/t", "board/todo/other"):
            Path(name).mkdir(parents=True)

        call = self.run_call(allowed_dirs=["board/*/t"])

        root = os.getcwd()
        cmd = call.args[0]
        assert call.kwargs["cwd"] == f"{root}/board/review/t"
        settings = json.loads(cmd[cmd.index("--settings") + 1])
        sandbox = settings["sandbox"]
        assert sandbox["enabled"] is True
        assert sandbox["network"] == {"allowedDomains": ["*"]}
        assert sandbox["filesystem"] == {
            "allowWrite": [f"{root}/board/todo/t", "/venv"]
        }
        assert cmd[cmd.index("--add-dir") + 1] == root
        assert f"Project root: {root}." in cmd[cmd.index("--append-system-prompt") + 1]

    def test_claude_edit_rules_use_resolved_dirs(self):
        for name in ("board/review/t", "board/todo/t"):
            Path(name).mkdir(parents=True)

        cmd = self.run_call(allowed_dirs=["board/*/t"]).args[0]

        root = os.getcwd()
        rules = cmd[cmd.index("--allowedTools") + 1].split(",")
        assert rules == [
            f"Edit(/{root}/board/review/t/**)",
            f"Edit(/{root}/board/todo/t/**)",
        ]

    def test_missing_allowed_dir_exits(self):
        self.assert_error(
            lambda: self.run_call(allowed_dirs=["board/*/nope"]),
            "board/*/nope",
            "mkdir -p board/*/nope",
        )

    def test_no_allowed_dirs_passes_no_settings(self):
        call = self.run_call()
        assert call.kwargs["cwd"] is None
        assert "--settings" not in call.args[0]

    def test_interactive_run_passes_no_settings(self):
        with mock.patch.object(telos.subprocess, "run") as run, mock.patch.object(
            telos.sys.stdin, "isatty", return_value=True
        ):
            telos.Telos().run_skill("telos-review")
        cmd = run.call_args.args[0]
        assert "--settings" not in cmd
        assert "-p" not in cmd


class TestExperts(InTempDir):
    LINES = "architect: spec/experts/architect/\ndesigner: spec/experts/designer/\n"

    def setUp(self):
        super().setUp()
        Path("spec/experts/architect").mkdir(parents=True)
        Path("spec/experts.md").write_text(self.LINES)

    def experts(self, action, answers=()):
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=list(answers)), contextlib.redirect_stdout(out):
            assert telos.cmd_experts(SimpleNamespace(action=action)) == 0
        return out.getvalue()

    def test_list(self):
        out = self.experts(None)
        assert "architect: spec/experts/architect/" in out
        assert "designer: spec/experts/designer/" in out

    def test_fire_one_keeps_directory(self):
        self.experts("fire", ["2"])  # menu: All, architect, designer, None
        assert Path("spec/experts.md").read_text() == "designer: spec/experts/designer/\n"
        assert Path("spec/experts/architect").is_dir()

    def test_fire_all(self):
        self.experts("fire", ["1"])
        assert Path("spec/experts.md").read_text() == ""

    def speak(self, expert, answers=()):
        args = SimpleNamespace(action="speak", expert=expert)
        with mock.patch("builtins.input", side_effect=list(answers)), mock.patch.object(
            telos.Telos, "run_skill"
        ) as run, mock.patch.object(telos.Telos, "__init__", return_value=None):
            code = telos.cmd_experts(args)
        return code, run

    def test_speak_named_expert(self):
        code, run = self.speak("designer")
        assert code == 0
        run.assert_called_once_with("telos-experts-speak", "designer")

    def test_speak_unknown_expert(self):
        self.assert_error(lambda: self.speak("nobody"), "no expert nobody", "telos experts speak architect")

    def test_speak_menu_pick_and_none(self):
        _, run = self.speak(None, ["2"])
        run.assert_called_once_with("telos-experts-speak", "designer")
        code, run = self.speak(None, ["3"])
        assert code == 0
        run.assert_not_called()

    def test_speak_no_experts(self):
        Path("spec/experts.md").write_text("")
        self.assert_error(lambda: self.speak(None), "no experts yet", "telos experts hire")

    def test_fire_none_does_nothing(self):
        self.experts("fire", ["4"])
        assert Path("spec/experts.md").read_text() == self.LINES

    def test_hire_runs_skill(self):
        with mock.patch.object(telos.Telos, "run_skill", return_value=0) as run_skill:
            self.experts("hire")
        run_skill.assert_called_once_with("telos-experts-hire")

    def test_hr_runs_skill(self):
        with mock.patch.object(telos.Telos, "run_skill", return_value=0) as run_skill:
            self.experts("hr")
        run_skill.assert_called_once_with("telos-experts-hr")

    def test_no_experts_file(self):
        Path("spec/experts.md").unlink()
        assert self.experts(None) == ""
        assert self.experts("fire") == ""


class TestPropose(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()

    def propose(self, words):
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        out = io.StringIO()
        with mock.patch.object(telos.Telos, "run_skill", fake_run_skill), contextlib.redirect_stdout(out):
            telos.cmd_propose(SimpleNamespace(description=words))
        return calls, out.getvalue()

    def test_propose_fresh_one_word(self):
        proposed = Path("board/propose")
        before = sorted(proposed.iterdir()) if proposed.exists() else []
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "new task from description" in out
        assert (sorted(proposed.iterdir()) if proposed.exists() else []) == before

    def test_propose_existing_idea(self):
        idea = Path("board/propose/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "proposing idea `caching`" in out

    def test_propose_revisits_existing_proposal(self):
        task = Path("board/propose/caching")
        task.mkdir(parents=True)
        (task / "idea.md").write_text("cache things")
        (task / "description.md").write_text("sharp")
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "revisiting proposal `caching`" in out

    def test_menu_lists_every_task_by_state(self):
        for name, files in {
            "z_idea": ["idea.md"],
            "m_proposed": ["description.md", "type.md"],
            "a_revisited": ["description.md", "implementation.md"],
        }.items():
            task = Path("board/propose", name)
            task.mkdir()
            for filename in files:
                (task / filename).write_text("x")
        menus = []

        def fake_menu(names, prompt, **kwargs):
            menus.append(kwargs["labels"])
            return names[1]

        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(telos, "select_menu", fake_menu), mock.patch.object(
            telos.Telos, "run_skill", fake_run_skill
        ):
            telos.cmd_propose(SimpleNamespace(description=[]))
        assert [label.split("  ")[-1] for label in menus[0]] == [
            "(idea)",
            "(proposed)",
            "(revisited)",
        ]
        assert calls == [("telos-propose", "m_proposed")]

    def test_propose_none_starts_session(self):
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(telos, "select_menu", lambda *a, **k: None), mock.patch(
            "builtins.input", side_effect=AssertionError("input() called")
        ), mock.patch.object(telos.Telos, "run_skill", fake_run_skill):
            telos.cmd_propose(SimpleNamespace(description=[]))
        assert calls == [("telos-propose",)]

    def test_proposal_state(self):
        task = Path("board/propose/t")
        (task / "subtasks").mkdir(parents=True)
        (task / "idea.md").write_text("x")
        assert telos.Task(str(task)).proposal_state == "idea"
        (task / "description.md").write_text("x")
        (task / "plan.md").write_text("x")
        assert telos.Task(str(task)).proposal_state == "revisited"
        (task / "subtasks").rmdir()
        assert telos.Task(str(task)).proposal_state == "proposed"
        (task / ".claude" / ".cc-writes").mkdir(parents=True)
        assert telos.Task(str(task)).proposal_state == "proposed"
        (task / "implementation.md").write_text("x")
        assert telos.Task(str(task)).proposal_state == "revisited"


class TestIdeaLs(InTempDir):
    def test_ls_lists_only_raw_ideas(self):
        telos.Telos().update()
        for name, files in {"raw": ["idea.md"], "sharp": ["idea.md", "description.md"]}.items():
            Path("board/propose", name).mkdir()
            for file in files:
                Path("board/propose", name, file).write_text("x")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            telos.cmd_idea(SimpleNamespace(description=["ls"]))
        assert out.getvalue().split() == ["raw"]


class TestPlan(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()

    def backlog(self, words, creates):
        """Run cmd_backlog; `creates` maps skill name -> dir to create."""
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            if name in creates:
                _make_task(creates[name])
            return 0

        out = io.StringIO()
        with mock.patch.object(telos.Telos, "run_skill", fake_run_skill), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = telos.cmd_plan(SimpleNamespace(slug=words))
        return code, calls, out.getvalue()

    def test_menu_tags_proposal_state(self):
        for name, files in {
            "a_revisited": ["description.md", "implementation.md"],
            "z_proposed": ["description.md", "type.md"],
            "m_idea": ["idea.md"],
        }.items():
            task = Path("board/propose", name)
            task.mkdir()
            for filename in files:
                (task / filename).write_text("x")
        menus = []

        def fake_menu(names, prompt, **kwargs):
            menus.append(kwargs["labels"])
            return names[0]

        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(telos, "select_menu", fake_menu), mock.patch.object(
            telos.Telos, "run_skill", fake_run_skill
        ):
            telos.cmd_plan(SimpleNamespace(slug=[]))
        assert [label.split("  ")[-1] for label in menus[0]] == [
            "(proposed)",
            "(revisited)",
        ]
        assert calls == [("telos-plan", "z_proposed")]

    def test_description_chains_propose_and_backlog(self):
        code, calls, out = self.backlog(
            ["add", "caching"],
            {
                "telos-propose": "board/propose/x",
                "telos-plan": "board/backlog/x",
            },
        )
        assert code == 0
        assert calls == [
            ("telos-propose", "add caching"),
            ("telos-plan", "x"),
        ]
        assert Path("board/propose/x/description.md").exists()

    def test_raw_idea_is_refused(self):
        idea = Path("board/propose/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        with self.assertRaises(SystemExit) as exit_info:
            self.backlog(["caching"], {})
        assert exit_info.exception.code == 1

    def test_stops_when_propose_creates_nothing(self):
        code, calls, err = self.backlog(["caching"], {})
        assert code == 1
        assert [c[0] for c in calls] == ["telos-propose"]
        assert "error: propose stopped, no task created" in err
        assert 'fix: telos propose "caching"' in err

    def test_stops_when_backlog_creates_nothing(self):
        code, calls, err = self.backlog(
            ["caching"], {"telos-propose": "board/propose/x"}
        )
        assert code == 1
        assert "error: plan stopped, task left in board/propose/x" in err
        assert "fix: telos plan x" in err

    def test_known_slug_runs_backlog_only(self):
        Path("board/propose/x").mkdir(parents=True)
        code, calls, out = self.backlog(["x"], {})
        assert code == 0
        assert calls == [("telos-plan", "x")]


class TestAdd(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()
        for slug in ("a", "b"):
            Path("board/backlog", slug).mkdir(parents=True)

    def todo(self, run_skill, answer=None, words=None, settle=()):
        """Run cmd_todo with `run_skill` faked; `answer` is the menu input."""
        with mock.patch.object(telos, "settle_steps", return_value=list(settle)), \
            mock.patch.object(telos.Telos, "run_skill", run_skill), \
            mock.patch("builtins.input", return_value=answer), \
            contextlib.redirect_stdout(io.StringIO()):
            return telos.cmd_ready(SimpleNamespace(slug=words))

    def recorder(self, calls, results=None):
        """Fake run_skill: record (skill name, slug) and return the
        configured exit code."""

        def fake_run_skill(self, name, slug, **kwargs):
            calls.append((name, slug))
            return (results or {}).get(slug, 0)

        return fake_run_skill

    def test_all_runs_one_session(self):
        calls = []
        assert self.todo(self.recorder(calls, {"all": 3}), answer="") == 3
        assert calls == [("telos-ready", "all")]

    def test_pick_one(self):
        calls = []
        assert self.todo(self.recorder(calls), answer="3") == 0
        assert calls == [("telos-ready", "b")]

    def test_single_task_shows_menu(self):
        Path("board/backlog/b").rmdir()
        calls = []
        assert self.todo(self.recorder(calls), answer="") == 0
        assert calls == [("telos-ready", "a")]
        calls.clear()
        assert self.todo(self.recorder(calls), answer="2") == 0
        assert calls == []

    def test_none_runs_nothing(self):
        calls = []
        assert self.todo(self.recorder(calls), answer="4") == 0
        assert calls == []

    def chain(self, creates, **kwargs):
        """Run `telos ready "add caching"`; `creates` maps skill -> dirs to make."""
        calls = []

        def fake_run_skill(self, name, *args, **kw):
            calls.append((name, args[0]))
            paths = creates.get(name, [])
            if paths == "each":  # todo accepts the task it was asked for
                paths = [f"board/todo/{args[0]}"]
            for path in paths:
                _make_task(path)
            return 0

        out = io.StringIO()
        with mock.patch.object(telos, "settle_steps", return_value=kwargs.get("settle", [])), \
            mock.patch.object(telos.Telos, "run_skill", fake_run_skill), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = telos.cmd_ready(SimpleNamespace(slug=["add", "caching"]))
        return code, calls, out.getvalue()

    def test_description_chains_to_todo(self):
        code, calls, out = self.chain({
            "telos-propose": ["board/propose/x"],
            "telos-plan": ["board/backlog/x"],
            "telos-ready": ["board/todo/x"],
        })
        assert code == 0
        assert calls == [
            ("telos-propose", "add caching"),
            ("telos-plan", "x"),
            ("telos-ready", "x"),
        ]

    def test_description_split_runs_todo_per_task(self):
        code, calls, out = self.chain({
            "telos-propose": ["board/propose/x"],
            "telos-plan": ["board/backlog/x1", "board/backlog/x2"],
            "telos-ready": "each",
        })
        assert code == 0
        assert [c[:2] for c in calls if c[0] == "telos-ready"] == [
            ("telos-ready", "x1"),
            ("telos-ready", "x2"),
        ]

    def test_stops_at_each_stage(self):
        code, calls, err = self.chain({})
        assert code == 1
        assert [c[0] for c in calls] == ["telos-propose"]
        assert "error: propose stopped, no task created" in err

    def test_stops_when_backlog_rejected(self):
        code, calls, err = self.chain({"telos-propose": ["board/propose/x"]})
        assert code == 1
        assert [c[0] for c in calls] == ["telos-propose", "telos-plan"]
        assert "fix: telos plan x" in err

    def test_stops_when_todo_rejected(self):
        code, calls, err = self.chain({
            "telos-propose": ["board/propose/x"],
            "telos-plan": ["board/backlog/x"],
        })
        assert code == 1
        assert "error: plan stopped, task left in board/backlog/x" in err
        assert "fix: telos ready x" in err

    def test_settle_steps_block_before_any_skill(self):
        with self.assertRaises(SystemExit) as raised:
            self.chain({}, settle=["commit src"])
        assert raised.exception.code == 1

    def test_known_slug_runs_todo_only(self):
        calls = []
        assert self.todo(self.recorder(calls), words=["a"]) == 0
        assert calls == [("telos-ready", "a")]

    def test_near_miss_suggests_backlog_task(self):
        Path("board/backlog/caches").mkdir(parents=True)
        calls, out = [], io.StringIO()
        with mock.patch.object(telos, "settle_steps", return_value=[]), \
            mock.patch.object(telos.Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(out):
            self.assert_error(
                lambda: telos.cmd_ready(SimpleNamespace(slug=["cache"])),
                "no backlog task cache",
                "telos ready caches",
            )
        assert calls == []

    def test_ambiguous_near_miss_falls_through(self):
        Path("board/backlog/caches").mkdir(parents=True)
        Path("board/backlog/cache").mkdir(parents=True)
        calls = []
        with mock.patch.object(telos, "settle_steps", return_value=[]), \
            mock.patch.object(telos.Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(io.StringIO()):
            telos.cmd_ready(SimpleNamespace(slug=["CACHE"]))
        assert [c[0] for c in calls] == ["telos-propose"]


class TestDrop(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()
        make_task("todo", "A")
        make_task("review", "B", dependencies=["A"])
        make_task("backlog", "C", dependencies=["B"])
        make_task("done", "U")
        Path("board/todo/A", telos.DEPENDENCIES_FILE).write_text("U\n")
        Path("board/review/B/src").mkdir()

    def drop(self, slug, answer="y"):
        out = io.StringIO()
        with (
            mock.patch("builtins.input", side_effect=answer) as ask,
            contextlib.redirect_stdout(out),
        ):
            code = telos.cmd_drop(SimpleNamespace(slug=slug))
        return code, out.getvalue(), ask

    def assert_nothing_moved(self):
        for board, name in (("todo", "A"), ("review", "B"), ("backlog", "C")):
            assert Path("board", board, name).is_dir()
        assert not Path("board/dropped").exists()

    def test_drops_transitive_dependents(self):
        code, _, _ = self.drop("A")
        assert code == 0
        for name in "ABC":
            assert Path("board/dropped", name).is_dir()
        assert Path("board/done/U").is_dir()
        assert not Path("board/dropped/B/src").exists()

    def test_declined(self):
        code, _, _ = self.drop("A", answer="n")
        assert code == 1
        self.assert_nothing_moved()

    def test_eof_counts_as_no(self):
        code, _, _ = self.drop("A", answer=EOFError)
        assert code == 1
        self.assert_nothing_moved()

    def test_no_dependents_no_prompt(self):
        code, _, ask = self.drop("C")
        assert code == 0
        ask.assert_not_called()
        assert Path("board/dropped/C").is_dir()

    def test_refused_mid_merge(self):
        with mock.patch.object(
            telos, "merging_task", return_value=telos.Task("board/review/B")
        ):
            self.assert_error(lambda: self.drop("A"), "is being merged", "telos reject")
        self.assert_nothing_moved()

    def test_path_outside_board_is_unknown(self):
        self.assert_error(lambda: self.drop("../todo"), "../todo", "telos tree")
        self.assert_nothing_moved()


class TestPop(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()

    def task(self, board, name, depends_on=None):
        make_task(board, name, dependencies=[depends_on] if depends_on else ())

    def pop(self, slug):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = telos.cmd_unready(SimpleNamespace(slug=slug))
        return code, out.getvalue()

    def test_moves_transitive_dependents(self):
        self.task("todo", "A")
        self.task("todo", "B", depends_on="A")
        self.task("todo", "C", depends_on="B")
        code, _ = self.pop("A")
        assert code == 0
        for name in "ABC":
            assert Path("board/backlog", name).is_dir()
            assert not Path("board/todo", name).exists()

    def test_refused_with_active_dependent(self):
        self.task("todo", "A")
        self.task("inprogress", "B", depends_on="A")
        self.task("todo", "C", depends_on="A")
        self.assert_error(lambda: self.pop("A"), "B (inprogress) depend on it", "telos drop B")
        assert Path("board/todo/A").is_dir() and Path("board/todo/C").is_dir()
        for name in "AC":
            assert not Path("board/backlog", name).exists()

    def test_refused_when_backlog_has_same_name(self):
        self.task("todo", "A")
        self.task("todo", "B", depends_on="A")
        self.task("backlog", "B")
        self.assert_error(lambda: self.pop("A"), "B already in board/backlog", "board/backlog/B")
        assert Path("board/todo/A").is_dir() and Path("board/todo/B").is_dir()
        assert not Path("board/backlog/A").exists()

    def test_unknown_task_exits(self):
        self.assert_error(lambda: self.pop("nope"), "nope", "telos tree")


class TestRevisit(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()

    def revisit(self, slug, answer="y"):
        out = io.StringIO()
        with mock.patch("builtins.input", return_value=answer) as asked:
            with contextlib.redirect_stdout(out):
                code = telos.cmd_revisit(SimpleNamespace(slug=slug))
        self.asked = asked
        return code, out.getvalue()

    def test_lone_task_moves_without_confirmation(self):
        make_task("todo", "A")
        code, out = self.revisit("A")
        assert code == 0
        assert not self.asked.called
        assert "A: todo -> propose" in out
        assert "next: telos propose A" in out
        assert Path("board/propose/A").is_dir()

    def test_closed_stdin_counts_as_no(self):
        make_task("todo", "A")
        make_task("review", "B", dependencies=["A"])
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=EOFError):
            with contextlib.redirect_stdout(out):
                code = telos.cmd_revisit(SimpleNamespace(slug="A"))
        assert code == 0
        assert "nothing moved" in out.getvalue()
        assert Path("board/todo/A").is_dir()

    def test_declined_moves_nothing(self):
        make_task("todo", "A")
        make_task("review", "B", dependencies=["A"])
        code, out = self.revisit("A", answer="n")
        assert code == 0
        assert "nothing moved" in out
        assert Path("board/todo/A").is_dir() and Path("board/review/B").is_dir()
        assert not Path("board/propose/A").exists()

    def test_clone_and_branch_removed(self):
        make_src()
        subprocess.run(["git", "-C", "src", "branch", "A"], check=True)
        make_task("inprogress", "A")
        Path("board/inprogress/A/src").mkdir()
        code, out = self.revisit("A")
        assert code == 0
        assert self.asked.called
        assert not Path("board/propose/A/src").exists()
        branches = subprocess.run(
            ["git", "-C", "src", "branch", "--list", "A"],
            capture_output=True, text=True, check=True,
        ).stdout
        assert branches.strip() == ""

    def test_menu_skips_propose_tasks(self):
        make_task("propose", "P")
        make_task("todo", "T")
        offered = []

        def fake_menu(names, prompt, **kwargs):
            offered.extend(names)
            return None

        with mock.patch.object(telos, "select_menu", fake_menu):
            code = telos.cmd_revisit(SimpleNamespace(slug=None))
        assert code == 0
        assert offered == ["T"]

    def test_menu_with_only_propose_tasks_has_nothing_to_revisit(self):
        make_task("propose", "P")
        code, out = self.revisit(None)
        assert code == 0
        assert "nothing to revisit" in out
        assert not self.asked.called

    def test_already_in_propose(self):
        make_task("propose", "A")
        code, out = self.revisit("A")
        assert code == 0
        assert "next: telos propose A" in out

    def test_archived_and_unknown_exit(self):
        Path("board/archive/A").mkdir(parents=True)
        for slug in ("A", "nope"):
            self.assert_error(
                lambda: self.revisit(slug),
                slug,
                "telos idea" if slug == "A" else "telos tree",
            )

    def test_refused_while_merging(self):
        make_task("done", "A")
        make_task("todo", "B", dependencies=["A"])
        t = telos.Telos()
        with mock.patch.object(telos, "merging_task", return_value=t.board.done.task("A")):
            self.assert_error(lambda: self.revisit("A"), "is being merged", "telos reject")
        assert Path("board/done/A").is_dir() and Path("board/todo/B").is_dir()

    def make_origin_task(self, board, name, origin="O", **kwargs):
        path = make_task(board, name, **kwargs)
        origin_dir = path / "origin" / origin
        origin_dir.mkdir(parents=True)
        (origin_dir / "description.md").write_text("the idea\n")
        (origin_dir / "type.md").write_text("feature\n")
        return path

    def test_siblings_merge_into_origin(self):
        self.make_origin_task("backlog", "A")
        self.make_origin_task("inprogress", "B", dependencies=["A"])
        Path("board/inprogress/B/src").mkdir()
        make_task("todo", "C", dependencies=["B"])
        code, out = self.revisit("A")
        assert code == 0
        assert out.rstrip().endswith("next: telos propose O  (or /telos-propose O in chat)")
        origin = Path("board/propose/O")
        assert (origin / "description.md").read_text() == "the idea\n"
        assert (origin / "type.md").is_file()
        for name in ("A", "B"):
            assert (origin / "subtasks" / name).is_dir()
            assert not (origin / "subtasks" / name / "src").exists()
            assert not (origin / "subtasks" / name / "origin").exists()
        assert not (origin / "archived.md").exists()
        assert Path("board/propose/C").is_dir()
        for board in ("backlog", "todo", "inprogress", "review", "done"):
            assert not list(Path("board", board).glob("[A-Z]"))

    def test_done_sibling_refuses(self):
        self.make_origin_task("backlog", "A")
        self.make_origin_task("done", "B")
        self.assert_error(lambda: self.revisit("A"), "tasks of O are done: B", "telos merge B")
        assert Path("board/backlog/A").is_dir() and Path("board/done/B").is_dir()
        assert not Path("board/propose/O").exists()

    def test_archived_sibling_listed(self):
        self.make_origin_task("backlog", "A")
        archived = self.make_origin_task("backlog", "Z")
        Path("board/archive").mkdir(parents=True)
        archived.rename("board/archive/Z")
        code, _ = self.revisit("A")
        assert code == 0
        assert Path("board/propose/O/archived.md").read_text() == "Z\n"

    def test_origin_already_in_propose(self):
        self.make_origin_task("backlog", "A")
        make_task("propose", "O")
        self.assert_error(lambda: self.revisit("A"), "O already in board/propose", "board/propose/O")
        assert Path("board/backlog/A").is_dir()

    def test_origin_declined(self):
        self.make_origin_task("backlog", "A")
        code, out = self.revisit("A", answer="n")
        assert code == 0
        assert "nothing moved" in out
        assert Path("board/backlog/A/origin").is_dir()
        assert not Path("board/propose/O").exists()


class TestConfigDuplicateKeys(InTempDir):
    def load_config(self, text):
        Path(telos.CONFIG_PATH).write_text(text)
        return telos.Telos()

    def test_top_level_duplicate_exits_with_line(self):
        err = self.fail_message("env: {}\nproject: {}\nenv:\n  WEBCORE_PATH: ~/x\n")
        assert 'duplicate key "env"' in err and "at line 3" in err

    def test_nested_duplicate_exits(self):
        with self.assertRaises(SystemExit):
            self.load_config("sandbox:\n  allow: []\n  allow: []\n")

    def fail_message(self, text):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as raised:
            self.load_config(text)
        assert raised.exception.code == 1
        return buf.getvalue()

    def test_duplicate_prints_fix_line(self):
        err = self.fail_message("env: {}\nenv: {}\n")
        assert f"error: {telos.CONFIG_PATH}:" in err
        assert f"fix: merge the duplicate entries in {telos.CONFIG_PATH} into one" in err

    def test_other_yaml_errors_exit_with_fix(self):
        err = self.fail_message("env: [\n")
        assert f"error: {telos.CONFIG_PATH} is not valid YAML" in err
        assert f"fix: fix the syntax in {telos.CONFIG_PATH}" in err

    def test_unreadable_config_exits_with_fix(self):
        Path(telos.CONFIG_PATH).write_text("")
        buf = io.StringIO()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("denied")), \
                contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as raised:
            telos.Telos()
        assert raised.exception.code == 1
        assert f"error: cannot read {telos.CONFIG_PATH}" in buf.getvalue()
        assert f"fix: check that {telos.CONFIG_PATH} exists and is readable: chmod u+r {telos.CONFIG_PATH}" in buf.getvalue()

    def test_config_without_duplicates_loads(self):
        loaded = self.load_config("env:\n  WEBCORE_PATH: ~/x\n")
        assert loaded.config["env"] == {"WEBCORE_PATH": "~/x"}


class TestConfigSavePreserves(InTempDir):
    def test_save_keeps_comments_and_key_order(self):
        text = "# my config\nsandbox:\n  allow: []  # extra dirs\nagent:\n  default: claude\n"
        Path(telos.CONFIG_PATH).write_text(text)
        telos.Telos().save()
        saved = Path(telos.CONFIG_PATH).read_text()
        assert "# my config" in saved
        assert "# extra dirs" in saved
        assert saved.index("sandbox:") < saved.index("agent:")


class TestNextHint(unittest.TestCase):
    def test_skill_command_names_chat_skill(self):
        assert telos.next_hint("plan", "x") == "next: telos plan x  (or /telos-plan x in chat)"

    def test_command_without_skill_has_no_suffix(self):
        assert telos.next_hint("merge", "x") == "next: telos merge x"
