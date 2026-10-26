from fakes import FakeAgent
from telos_loader import InTempDir
from telos.agents import AGENTS
from telos.config import CONFIG_PATH
from telos.telos import Telos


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
