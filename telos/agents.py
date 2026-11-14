class Agent:
    """Seam for an agent CLI: builds its argv. Launching stays in `run_skill`."""

    # the agent's own files: they stay writable when a stage is sandboxed
    state_paths: list[str] = []

    def argv(self, prompt, model, root, headless=False) -> list[str]:
        raise NotImplementedError


class ClaudeAgent(Agent):
    state_paths = ["~/.claude", "~/.claude.json"]

    def argv(self, prompt, model, root, headless=False) -> list[str]:
        cmd = ["claude", prompt]
        if headless:
            # nobody answers a prompt: the sandbox is the limit, not approvals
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


# agent name -> Agent; adding an agent is one entry here, init detects the CLIs
# from these keys
AGENTS = {"claude": ClaudeAgent(), "copilot": CopilotAgent()}
