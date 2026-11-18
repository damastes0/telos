import shutil
from unittest import mock

from fakes import FakeAgent
from telos_loader import InTempDir
from telos.agents import Agents
from telos.config import CONFIG_PATH
from telos.telos import Telos


class TestAgentSeam(InTempDir):
    def test_fake_agent_records_the_prompt(self):
        agent = FakeAgent()
        Telos(agents=Agents({"claude": agent})).run_skill("telos-idea", "x")
        assert agent.prompts == ["/telos-idea x"]

    def test_real_agents_build_their_cli_argv(self):
        assert Agents()["claude"].argv("/p", "m", ".") == ["claude", "/p", "--model", "m"]
        assert Agents()["copilot"].argv("/p", None, "/root") == [
            "copilot", "-i", "/p", "--add-dir", "/root",
        ]

    def test_real_agents_build_their_headless_argv(self):
        claude = Agents()["claude"].argv("/p", "m", ".", headless=True)
        assert claude == [
            "claude", "-p", "/p", "--dangerously-skip-permissions", "--model", "m",
        ]
        copilot = Agents()["copilot"].argv("/p", None, "/root", headless=True)
        assert copilot == [
            "copilot", "-p", "/p", "--allow-all", "--no-ask-user", "--add-dir", "/root",
        ]

    def test_detect_uses_registry_and_path(self):
        found = lambda cli: "/bin/copilot" if cli == "copilot" else None
        with mock.patch.object(shutil, "which", found):
            assert Agents().detect() == ["copilot"]

    def test_real_agents_name_their_state_paths(self):
        assert Agents()["claude"].state_paths == ["~/.claude", "~/.claude.json"]
        assert Agents()["copilot"].state_paths == ["~/.copilot"]

    def test_unknown_agent_exits(self):
        self.assert_error(
            lambda: Telos(agents={}).run_skill("telos-idea"),
            "unknown agent",
            CONFIG_PATH,
        )
