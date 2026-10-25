from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fakes import FakeAgent, FakeBoard, FakeVcs
from telos_loader import InTempDir, load_yaml, make_src
from telos.agents import AGENTS
from telos.cli import run
from telos.cli.common import Telos
from telos.config import CONFIG_PATH


class TestAgentSeam(InTempDir):
    def test_fake_agent_records_the_prompt(self):
        agent = FakeAgent()
        Telos(agents={"claude": agent}).run_skill("telos-idea", "x", interactive=False)
        assert agent.prompts == ["/telos-idea x"]

    def test_real_agents_build_their_cli_argv(self):
        assert AGENTS["claude"].argv("/p", "m", True, None, ".") == [
            "claude", "-p", "/p", "--model", "m",
        ]
        assert AGENTS["copilot"].argv("/p", None, True, None, ".")[:3] == [
            "copilot", "-p", "/p",
        ]

    def test_unknown_agent_exits(self):
        self.assert_error(
            lambda: Telos(agents={}).run_skill("telos-idea", interactive=False),
            "unknown agent",
            CONFIG_PATH,
        )


class TestVcsSeam(InTempDir):
    def test_fake_vcs_runs_no_git(self):
        telos_obj = Telos(vcs=lambda path: FakeVcs(path, stdout=" M file\n"))
        repo = telos_obj.repo("src")
        assert not repo.is_clean()
        assert repo.commands == [("status", "--porcelain")]


class TestBoardSeam(InTempDir):
    def test_fake_board_records_moves(self):
        Path("board/todo/example").mkdir(parents=True)
        todo = FakeBoard("todo", "board/todo")
        inprogress = FakeBoard("inprogress", "board/inprogress")
        moved = inprogress.move(todo.task("example"))
        assert inprogress.moved == ["example"]
        assert moved.path == "board/inprogress/example"
        assert todo.task("example") is None

    def test_move_refuses_when_the_target_task_exists(self):
        Path("board/todo/example").mkdir(parents=True)
        Path("board/inprogress/example").mkdir(parents=True)
        todo = FakeBoard("todo", "board/todo")
        inprogress = FakeBoard("inprogress", "board/inprogress")
        self.assert_error(
            lambda: inprogress.move(todo.task("example")),
            "already exists",
            "rename or remove board/inprogress/example",
        )
        assert Path("board/todo/example").is_dir()
        assert not Path("board/inprogress/example/example").exists()


class TestRunEndToEnd(InTempDir):
    def test_run_drives_a_task_with_the_fake_agent(self):
        make_src()
        Telos().update()
        Path("board/todo/example").mkdir(parents=True)
        agent = FakeAgent(next_board="review")
        args = SimpleNamespace(interactive=False, force=False, task="example")

        real_telos = Telos

        def telos_with_fake_agent():
            return real_telos(agents={"claude": agent, "copilot": agent})

        with mock.patch.object(run, "Telos", telos_with_fake_agent):
            run.cmd_run(args)

        assert agent.prompts[0] == "/telos-inprogress example"
        assert Path("board/review/example").is_dir()


class TestConfig(InTempDir):
    def test_skill_model_without_agent_section_loads(self):
        Path(CONFIG_PATH).write_text("skills:\n  ready:\n    model: haiku\n")
        assert Telos().settings.skills["ready"].model == "haiku"
        assert Telos().model("ready") == "haiku"

    def test_legacy_agent_model_is_the_claude_model(self):
        Path(CONFIG_PATH).write_text("agent:\n  model: haiku\n")
        assert Telos().settings.agent_settings("claude").model == "haiku"

    def test_save_keeps_comments_and_order(self):
        Path(CONFIG_PATH).write_text("# mine\nenv:\n  A: b\nsandbox:\n  allow: []\n")
        Telos().save()
        saved = Path(CONFIG_PATH).read_text()
        assert saved.startswith("# mine\nenv:")
        assert load_yaml(saved)["env"] == {"A": "b"}
