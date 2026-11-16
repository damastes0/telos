"""Fakes for the Agent and Board seams."""

import glob
import sys

from telos.agents import Agent
from telos.board import Board


class FakeAgent(Agent):
    """Records each prompt; the launched process writes `next` (the board the
    test asks for) into the task dir named by the prompt's last word."""

    def __init__(self, next_board="review"):
        self.next_board = next_board
        self.prompts = []

    def argv(self, prompt, model, root, headless=False):
        self.prompts.append(prompt)
        task_dirs = glob.glob(f"board/*/{prompt.split()[-1]}")
        if not task_dirs:
            return [sys.executable, "-c", "pass"]
        next_path = f"{task_dirs[0]}/next"
        script = f"open({next_path!r}, 'w').write({self.next_board!r})"
        return [sys.executable, "-c", script]


class FakeBoard(Board):
    """Records the moves it makes."""

    def __init__(self, name, path):
        super().__init__(name, path)
        self.moved = []

    def move(self, task):
        self.moved.append(task.name)
        return super().move(task)
