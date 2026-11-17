from pathlib import Path

from fakes import FakeAgent
from telos_loader import InTempDir
from telos.agents import AGENTS
from telos.config import CONFIG_PATH, LEGACY_CONFIG_PATH
from telos.telos import Telos


class TestAgentSeam(InTempDir):
    def test_fake_agent_records_the_prompt(self):
        agent = FakeAgent()
        Telos(agents={"claude": agent}).run_skill("telos-idea", "x")
        assert agent.prompts == ["/telos-idea x"]

    def test_real_agents_build_their_cli_argv(self):
        assert AGENTS["claude"].argv("/p", "m", ".") == ["claude", "/p", "--model", "m"]
        assert AGENTS["copilot"].argv("/p", None, "/root") == [
            "copilot", "-i", "/p", "--add-dir", "/root",
        ]

    def test_real_agents_build_their_headless_argv(self):
        claude = AGENTS["claude"].argv("/p", "m", ".", headless=True)
        assert claude == [
            "claude", "-p", "/p", "--dangerously-skip-permissions", "--model", "m",
        ]
        copilot = AGENTS["copilot"].argv("/p", None, "/root", headless=True)
        assert copilot == [
            "copilot", "-p", "/p", "--allow-all", "--no-ask-user", "--add-dir", "/root",
        ]

    def test_real_agents_name_their_state_paths(self):
        assert AGENTS["claude"].state_paths == ["~/.claude", "~/.claude.json"]
        assert AGENTS["copilot"].state_paths == ["~/.copilot"]

    def test_unknown_agent_exits(self):
        self.assert_error(
            lambda: Telos(agents={}).run_skill("telos-idea"),
            "unknown agent",
            CONFIG_PATH,
        )

    def test_unknown_agent_in_a_legacy_workspace_names_the_legacy_file(self):
        Path(LEGACY_CONFIG_PATH).write_text("")
        self.assert_error(
            lambda: Telos(agents={}).run_skill("telos-idea"),
            "unknown agent",
            LEGACY_CONFIG_PATH,
        )
