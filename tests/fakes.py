"""Fakes for the Agent, Vcs and Board seams."""

import subprocess
import sys

from telos.agents import Agent
from telos.board import Board
from telos.vcs import Vcs


class FakeAgent(Agent):
    """Records each prompt; the launched process only writes `next` (the board
    the test asks for) into the task dir, which is the agent's cwd."""

    def __init__(self, next_board="review"):
        self.next_board = next_board
        self.prompts = []

    def argv(self, prompt, model, headless, sandbox, root):
        self.prompts.append(prompt)
        script = f"open('next', 'w').write({self.next_board!r})"
        return [sys.executable, "-c", script]


class FakeVcs(Vcs):
    """Runs no git: records the commands and answers with canned output."""

    def __init__(self, path, stdout="", returncode=0):
        super().__init__(path)
        self.stdout = stdout
        self.returncode = returncode
        self.commands = []

    def git(self, *args, check=False, **kwargs):
        self.commands.append(args)
        return subprocess.CompletedProcess(
            args, self.returncode, stdout=self.stdout, stderr=""
        )


class FakeBoard(Board):
    """Records the moves it makes."""

    def __init__(self, name, path):
        super().__init__(name, path)
        self.moved = []

    def move(self, task):
        self.moved.append(task.name)
        return super().move(task)
