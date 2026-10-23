import json
import os
import sys


def claude_cmd(prompt, model, headless, sandbox, root) -> list[str]:
    cmd = ["claude"]
    if headless:
        cmd += ["-p"]
    cmd += [prompt]
    if model:
        cmd += ["--model", model]
    if sandbox:
        settings, allowed_dirs, _ = sandbox
        # cwd is a task dir: skills and spec files name paths from the root
        note = (
            f"Project root: {root}. Paths in skills and spec files "
            "(board/..., spec/...) are relative to it, not to your cwd."
        )
        cmd += ["--settings", json.dumps(settings), "--add-dir", root]
        cmd += ["--append-system-prompt", note]
        # absolute (`//path`): relative rules follow the agent's cwd, so
        # they stop matching once it cds into a task's src clone
        rules = [f"Edit(/{os.path.abspath(d)}/**)" for d in allowed_dirs]
        cmd += ["--allowedTools", ",".join(rules)]
    return cmd


def copilot_cmd(prompt, model, headless, sandbox, root) -> list[str]:
    cmd = ["copilot", "-p" if headless else "-i", prompt, "--add-dir", root]
    if sandbox:
        settings, allowed_dirs, extra_allow = sandbox
        # --sandbox: writes only in cwd (the task dir), everything else read-only
        cmd += ["--sandbox"]
        # copilot's sandbox keeps the extra dirs read-only, unlike claude
        extra = allowed_dirs[1:] + extra_allow
        if extra:
            print(
                "warning: copilot's sandbox only allows writes to the task dir; "
                f"{', '.join(extra)} stay read-only (unlike claude)",
                file=sys.stderr,
            )
        for allowed in allowed_dirs:
            cmd += ["--add-dir", os.path.abspath(allowed)]
        # a task run is unattended: without this it stops at each tool prompt
        cmd += ["--allow-all-tools"]
    if model:
        cmd += ["--model", model]
    return cmd


class Agent:
    """Seam for an agent CLI: builds its argv. Launching stays in `run_skill`."""

    def argv(self, prompt, model, headless, sandbox, root) -> list[str]:
        raise NotImplementedError


class ClaudeAgent(Agent):
    def argv(self, prompt, model, headless, sandbox, root) -> list[str]:
        return claude_cmd(prompt, model, headless, sandbox, root)


class CopilotAgent(Agent):
    def argv(self, prompt, model, headless, sandbox, root) -> list[str]:
        return copilot_cmd(prompt, model, headless, sandbox, root)


# agent name -> Agent; adding an agent is one entry here, init detects the CLIs
# from these keys
AGENTS = {"claude": ClaudeAgent(), "copilot": CopilotAgent()}
