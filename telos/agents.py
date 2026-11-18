import shutil


class Agent:
    state_paths: list[str] = []

    def argv(self, prompt, model, root, headless=False) -> list[str]:
        raise NotImplementedError


class ClaudeAgent(Agent):
    state_paths = ["~/.claude", "~/.claude.json"]

    def argv(self, prompt, model, root, headless=False) -> list[str]:
        cmd = ["claude", prompt]
        if headless:
            cmd = ["claude", "-p", prompt, "--dangerously-skip-permissions"]
        if model:
            cmd += ["--model", model]
        return cmd


class CopilotAgent(Agent):
    state_paths = ["~/.copilot"]

    def argv(self, prompt, model, root, headless=False) -> list[str]:
        cmd = ["copilot", "-i", prompt]
        if headless:
            cmd = ["copilot", "-p", prompt, "--allow-all", "--no-ask-user"]
        cmd += ["--add-dir", root]
        if model:
            cmd += ["--model", model]
        return cmd


class Agents:
    def __init__(self, agents: dict[str, Agent] | None = None):
        if agents is None:
            agents = {"claude": ClaudeAgent(), "copilot": CopilotAgent()}
        self.agents = agents

    def __contains__(self, name) -> bool:
        return name in self.agents

    def __getitem__(self, name) -> Agent:
        return self.agents[name]

    def __iter__(self):
        return iter(self.agents)

    def detect(self) -> list[str]:
        return [name for name in self.agents if shutil.which(name)]
