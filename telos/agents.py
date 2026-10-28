class Agent:
    """Seam for an agent CLI: builds its argv. Launching stays in `run_skill`."""

    def argv(self, prompt, model, root) -> list[str]:
        raise NotImplementedError


class ClaudeAgent(Agent):
    def argv(self, prompt, model, root) -> list[str]:
        cmd = ["claude", prompt]
        if model:
            cmd += ["--model", model]
        return cmd


class CopilotAgent(Agent):
    def argv(self, prompt, model, root) -> list[str]:
        cmd = ["copilot", "-i", prompt, "--add-dir", root]
        if model:
            cmd += ["--model", model]
        return cmd


# agent name -> Agent; adding an agent is one entry here, init detects the CLIs
# from these keys
AGENTS = {"claude": ClaudeAgent(), "copilot": CopilotAgent()}
