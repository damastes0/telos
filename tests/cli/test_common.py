import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import load_yaml, InTempDir, make_src, make_task
from telos.cli import common, rules


def _menu(answers, **kw):
    """Run select_menu(["a", "b", "c"]) with `answers` typed at the prompt."""
    with mock.patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(io.StringIO()):
        return common.select_menu(["a", "b", "c"], "pick", **kw)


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
            common.Task(str(make_task("backlog", name, type=kind, priority=priority)))
            for name, (priority, kind) in specs.items()
        ]

        ordered = [task.name for task in common.menu_order(tasks)]
        assert ordered == ["urgent_one", "bug_fix", "alpha", "beta", "typed_only", "zeta"]

        labels = {task.name: common.menu_label(task) for task in tasks}
        assert labels["zeta"] == "zeta"
        assert labels["typed_only"] == "typed_only  [bug]"
        assert labels["bug_fix"] == "bug_fix  [P1 bug]"


class TestSelectMenu(InTempDir):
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
            pick = common.select_menu(["a_b", "c_d"], "pick", allow_none=True, labels=["a b", "c d"])
        assert pick == "c_d"
        assert "1. a b" in buf.getvalue() and "a_b" not in buf.getvalue()
        assert "3. None" in buf.getvalue()


class TestRunSkillModel(InTempDir):
    def model_for(self, name, **kwargs):
        """The --model run_skill passes to claude for skill `name`."""
        with mock.patch.object(subprocess, "run") as run:
            common.Telos().run_skill(name, interactive=False, **kwargs)
        cmd = run.call_args_list[-1].args[0]
        return cmd[cmd.index("--model") + 1] if "--model" in cmd else None

    def test_no_model_configured_passes_no_model_flag(self):
        assert self.model_for("telos-init") is None

    def test_agent_model_is_default_for_skills_not_listed(self):
        Path(common.CONFIG_PATH).write_text("agent:\n  claude:\n    model: haiku\n")
        assert self.model_for("telos-rebase") == "haiku"
        assert self.model_for("telos-ready") == "haiku"

    def test_skill_model_beats_agent_model(self):
        Path(common.CONFIG_PATH).write_text(
            "agent:\n  claude:\n    model: haiku\nskills:\n  review:\n    model: sonnet\n"
        )
        assert self.model_for("telos-review") == "sonnet"
        assert self.model_for("telos-ready") == "haiku"

    def test_skill_agent_beats_default_agent(self):
        Path(common.CONFIG_PATH).write_text(
            "agent:\n  default: claude\n  copilot:\n    model: sonnet\n"
            "skills:\n  ready:\n    agent: copilot\n"
        )
        with mock.patch.object(subprocess, "run") as run:
            common.Telos().run_skill("telos-ready", interactive=False)
            assert run.call_args.args[0][0] == "copilot"
            common.Telos().run_skill("telos-idea", interactive=False)
            assert run.call_args.args[0][0] == "claude"
        assert self.model_for("telos-ready") == "sonnet"

    def test_copilot_argv_has_no_claude_only_flags(self):
        Path(common.CONFIG_PATH).write_text("agent:\n  default: copilot\n")
        with mock.patch.object(subprocess, "run") as run:
            common.Telos().run_skill("telos-ready", interactive=False)
        cmd = run.call_args.args[0]
        assert cmd[:2] == ["copilot", "-p"]
        for flag in ("--settings", "--append-system-prompt", "--allowedTools"):
            assert flag not in cmd

    def test_copilot_sandboxes_task_run_in_task_dir(self):
        Path(common.CONFIG_PATH).write_text("agent:\n  default: copilot\n")
        os.makedirs("task")
        err = io.StringIO()
        with mock.patch.object(subprocess, "run") as run, \
                contextlib.redirect_stderr(err):
            common.Telos().run_skill("telos-ready", allowed_dirs=["task"], interactive=False)
        cmd = run.call_args.args[0]
        assert cmd[0] == "copilot" and os.path.abspath("task") in cmd
        assert "--sandbox" in cmd and "--allow-all-tools" in cmd
        assert run.call_args.kwargs["cwd"] == os.path.abspath("task")
        assert err.getvalue() == ""
        for flag in ("--settings", "--append-system-prompt", "--allowedTools"):
            assert flag not in cmd

    def test_copilot_add_dirs_are_resolved_and_warn_read_only(self):
        Path(common.CONFIG_PATH).write_text("agent:\n  default: copilot\n")
        for name in ("board/review/t", "board/todo/t"):
            Path(name).mkdir(parents=True)
        err = io.StringIO()
        with mock.patch.object(subprocess, "run") as run, \
                contextlib.redirect_stderr(err):
            common.Telos().run_skill(
                "telos-ready", allowed_dirs=["board/*/t"], interactive=False
            )
        cmd = run.call_args.args[0]
        add_dirs = [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "--add-dir"]
        assert f"{os.getcwd()}/board/todo/t" in add_dirs
        assert all(os.path.isabs(d) and "*" not in d for d in add_dirs)
        assert "stay read-only (unlike claude)" in err.getvalue()

    def test_copilot_warns_when_sandbox_allow_is_set(self):
        Path(common.CONFIG_PATH).write_text(
            "agent:\n  default: copilot\nsandbox:\n  allow: [/venv]\n"
        )
        os.makedirs("task")
        err = io.StringIO()
        with mock.patch.object(subprocess, "run"), \
                contextlib.redirect_stderr(err):
            common.Telos().run_skill("telos-ready", allowed_dirs=["task"], interactive=False)
        assert "/venv stay read-only" in err.getvalue()

    def test_unknown_agent_exits(self):
        Path(common.CONFIG_PATH).write_text("agent:\n  default: nope\n")
        self.assert_error(
            lambda: common.Telos().run_skill("telos-ready", interactive=False),
            "unknown agent nope",
            common.CONFIG_PATH,
        )

    def test_agent_model_is_per_agent(self):
        Path(common.CONFIG_PATH).write_text(
            "agent:\n  claude:\n    model: haiku\nskills:\n  ready:\n    agent: copilot\n"
        )
        assert self.model_for("telos-ready") is None
        assert self.model_for("telos-idea") == "haiku"

    def test_legacy_agent_model_becomes_claude_model(self):
        Path(common.CONFIG_PATH).write_text(
            "agent:\n  model: haiku\nskills:\n  ready:\n    agent: copilot\n"
        )
        config = common.Telos().config
        assert config["agent"]["claude"]["model"] == "haiku"
        assert "model" not in config["agent"]
        assert self.model_for("telos-ready") is None
        assert self.model_for("telos-idea") == "haiku"

    def test_choose_agents_branches(self):
        assert common.choose_agents([]) == ([], None)
        assert common.choose_agents(["claude"]) == (["claude"], "claude")
        both = ["claude", "copilot"]
        with mock.patch("builtins.input", side_effect=["copilot", ""]):
            assert common.choose_agents(both) == (["copilot"], "copilot")
        with mock.patch("builtins.input", side_effect=["", "copilot"]):
            assert common.choose_agents(both) == (both, "copilot")
        with mock.patch("builtins.input", side_effect=["", "bogus"]):
            assert common.choose_agents(both) == (both, "claude")

    def test_detect_agents_uses_registry_and_path(self):
        found = lambda cli: "/bin/copilot" if cli == "copilot" else None
        with mock.patch.object(shutil, "which", found):
            assert common.detect_agents() == ["copilot"]

    def test_empty_agent_stanzas_are_not_saved(self):
        t = common.Telos()
        t.config["agent"].update(default="claude", claude={}, copilot={"model": "x"})
        t.save()
        agent = common.Telos().config["agent"]
        assert "claude" not in agent and agent["copilot"] == {"model": "x"}

    def test_skill_model_alone_leaves_other_skills_unset(self):
        Path(common.CONFIG_PATH).write_text("skills:\n  ready:\n    model: opus\n")
        assert self.model_for("telos-ready") == "opus"
        assert self.model_for("telos-idea") is None

    def test_partial_config_falls_back_to_defaults(self):
        Path(common.CONFIG_PATH).write_text("sandbox:\n  allow: [~/venv]\n")
        config = common.Telos().config
        assert config["sandbox"]["allow"] == ["~/venv"]
        assert config["src"]["branch"] == "develop"
        assert self.model_for("telos-init") is None


class TestSkillEnv(InTempDir):
    def env(self, config="env:\n  WEBCORE_PATH: ~/x\n", **shell):
        if config:
            Path(common.CONFIG_PATH).write_text(config)
        with mock.patch.dict(os.environ, shell):
            if "WEBCORE_PATH" not in shell:
                os.environ.pop("WEBCORE_PATH", None)
            return common.Telos().skill_env()

    def test_config_value_set_and_home_expanded(self):
        assert self.env()["WEBCORE_PATH"] == os.path.expanduser("~/x")

    def test_shell_value_wins(self):
        assert self.env(WEBCORE_PATH="/shell")["WEBCORE_PATH"] == "/shell"

    def test_no_env_section(self):
        assert "WEBCORE_PATH" not in self.env(config="")


class TestRunSkillSandbox(InTempDir):
    def run_call(self, **kwargs):
        with mock.patch.object(subprocess, "run") as run:
            common.Telos().run_skill("telos-review", interactive=False, **kwargs)
        return run.call_args_list[-1]

    def test_allowed_dirs_scope_bash_writes(self):
        Path(common.CONFIG_PATH).write_text("sandbox:\n  allow: [/venv]\n")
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
        with mock.patch.object(subprocess, "run") as run, mock.patch.object(
            sys.stdin, "isatty", return_value=True
        ):
            common.Telos().run_skill("telos-review")
        cmd = run.call_args.args[0]
        assert "--settings" not in cmd
        assert "-p" not in cmd


class TestConfigDuplicateKeys(InTempDir):
    def load_config(self, text):
        Path(common.CONFIG_PATH).write_text(text)
        return common.Telos()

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
        assert f"error: {common.CONFIG_PATH}:" in err
        assert f"fix: merge the duplicate entries in {common.CONFIG_PATH} into one" in err

    def test_other_yaml_errors_exit_with_fix(self):
        err = self.fail_message("env: [\n")
        assert f"error: {common.CONFIG_PATH} is not valid YAML" in err
        assert f"fix: fix the syntax in {common.CONFIG_PATH}" in err

    def test_unreadable_config_exits_with_fix(self):
        Path(common.CONFIG_PATH).write_text("")
        buf = io.StringIO()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("denied")), \
                contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as raised:
            common.Telos()
        assert raised.exception.code == 1
        assert f"error: cannot read {common.CONFIG_PATH}" in buf.getvalue()
        assert f"fix: check that {common.CONFIG_PATH} exists and is readable: chmod u+r {common.CONFIG_PATH}" in buf.getvalue()

    def test_config_without_duplicates_loads(self):
        loaded = self.load_config("env:\n  WEBCORE_PATH: ~/x\n")
        assert loaded.config["env"] == {"WEBCORE_PATH": "~/x"}


class TestConfigSavePreserves(InTempDir):
    def test_save_keeps_comments_and_key_order(self):
        text = "# my config\nsandbox:\n  allow: []  # extra dirs\nagent:\n  default: claude\n"
        Path(common.CONFIG_PATH).write_text(text)
        common.Telos().save()
        saved = Path(common.CONFIG_PATH).read_text()
        assert "# my config" in saved
        assert "# extra dirs" in saved
        assert saved.index("sandbox:") < saved.index("agent:")


class TestNextHint(unittest.TestCase):
    def test_skill_command_names_chat_skill(self):
        assert common.next_hint("plan", "x") == "next: telos plan x  (or /telos-plan x in chat)"

    def test_command_without_skill_has_no_suffix(self):
        assert common.next_hint("merge", "x") == "next: telos merge x"


class TestProjectConfig(InTempDir):
    def test_legacy_src_is_the_src_project(self):
        Path(".telos.yaml").write_text("src: {repo: git@x:a.git, branch: main}\n")
        projects = common.Telos().projects
        self.assertEqual(projects["src"], {"repo": "git@x:a.git", "branch": "main", "mode": "rw"})

    def test_project_map_defaults_to_rw(self):
        Path(".telos.yaml").write_text("project:\n  src: {repo: a, branch: main}\n  lib: {repo: b}\n")
        t = common.Telos()
        self.assertEqual(t.projects["lib"], {"repo": "b", "branch": "develop", "mode": "rw"})
        self.assertEqual(t.config["src"]["branch"], "main")

    def test_save_writes_project_only(self):
        Path(".telos.yaml").write_text("src: {repo: a, branch: main}\n")
        common.Telos().save()
        saved = load_yaml(Path(".telos.yaml").read_text())
        self.assertNotIn("src", saved)
        self.assertEqual(saved["project"]["src"]["branch"], "main")

    def test_bad_mode_exits(self):
        Path(".telos.yaml").write_text("project:\n  src: {mode: rx}\n")
        self.assert_error(common.Telos, "project src: mode 'rx'", "project.src.mode")


def make(done, branches, deps, projects=None):
    """A fake telos exposing only what start_branch touches, plus a task."""
    projects = projects or {}

    def dep(slug):
        if slug in done:
            return SimpleNamespace(project=projects.get(slug, "src"))

    fake_telos = SimpleNamespace(
        board=SimpleNamespace(done=SimpleNamespace(task=lambda slug: dep(slug))),
        repo=lambda name: SimpleNamespace(has_branch=lambda b: b in branches),
        base_branch=lambda project: "develop",
    )
    task = SimpleNamespace(dependencies=deps, project="src")
    return fake_telos, task


class TestStartBranch(unittest.TestCase):
    def test_dependency_not_done_waits(self):
        fake_telos, task = make(done={"A"}, branches=set(), deps=["A", "B"])
        self.assertIsNone(common.start_branch(fake_telos, task))

    def test_no_dependency_branch_uses_configured_branch(self):
        fake_telos, task = make(done={"A", "B"}, branches=set(), deps=["A", "B"])
        self.assertEqual(common.start_branch(fake_telos, task), "develop")

    def test_one_dependency_branch_is_used(self):
        fake_telos, task = make(done={"A", "B"}, branches={"B"}, deps=["A", "B"])
        self.assertEqual(common.start_branch(fake_telos, task), "B")

    def test_two_dependency_branches_wait(self):
        fake_telos, task = make(done={"A", "B"}, branches={"A", "B"}, deps=["A", "B"])
        self.assertIsNone(common.start_branch(fake_telos, task))

    def test_cross_project_dependency_in_done_waits(self):
        fake_telos, task = make(
            done={"A"}, branches=set(), deps=["A"], projects={"A": "lib"}
        )
        self.assertIsNone(common.start_branch(fake_telos, task))

    def test_cross_project_dependency_archived_is_met(self):
        fake_telos, task = make(done=set(), branches=set(), deps=[])
        self.assertEqual(common.start_branch(fake_telos, task), "develop")


class TestDependencyErrors(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        common.Telos().update()

    def test_duplicate_task_in_two_boards(self):
        make_task("backlog", "A")
        make_task("todo", "A")
        t = common.Telos()
        self.assert_error(
            lambda: common.dependencies_tree(t.board.backlog, t.board.todo),
            "task A exists in both backlog and todo",
            "board/backlog/A or board/todo/A",
        )

    def test_missing_dependency(self):
        make_task("todo", "A", dependencies=["ghost"])
        t = common.Telos()
        self.assert_error(
            lambda: common.dependencies_tree(t.board.todo),
            "dependency ghost of task A",
            "board/todo/A/dependencies.md",
        )

    def test_dependency_cycle(self):
        make_task("todo", "A", dependencies=["B"])
        make_task("todo", "B", dependencies=["A"])
        t = common.Telos()
        self.assert_error(
            lambda: common.dependencies_tree(t.board.todo),
            "dependency cycle",
            "dependencies.md",
        )

    def test_board_move_onto_existing_task(self):
        make_task("todo", "A")
        make_task("backlog", "A")
        t = common.Telos()
        self.assert_error(
            lambda: t.board.backlog.move(t.board.todo.task("A")),
            "cannot move A",
            "board/backlog/A",
        )


class TestRunHelpers(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        common.Telos().update()
        Path("board/todo/example").mkdir(parents=True)

    def test_say_colors_only_on_a_terminal(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with mock.patch.object(out, "isatty", return_value=True):
                with mock.patch.dict("os.environ", {"NO_COLOR": ""}):
                    common.say("stop", "boom")
                with mock.patch.dict("os.environ", {"NO_COLOR": "1"}):
                    common.say("stop", "plain")
        lines = out.getvalue().splitlines()
        assert lines == ["\033[31mboom\033[0m", "plain"]

    def test_cross_project_dependency_waits_until_archived(self):
        Path("board/done/lib_dep").mkdir(parents=True)
        Path("board/done/lib_dep/project.md").write_text("lib\n")
        Path("board/todo/example/dependencies.md").write_text("lib_dep\n")

        plan = common.build_plan(common.Telos())
        assert [task.name for _, task in plan] == []

        # archiving removes the name from dependencies.md
        Path("board/todo/example/dependencies.md").write_text("")
        plan = common.build_plan(common.Telos())
        assert [task.name for _, task in plan] == ["example"]
