import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir
from telos.board import Task
from telos.cli import propose
from telos.cli.common import Telos


class TestPropose(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def propose(self, words):
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        out = io.StringIO()
        with mock.patch.object(Telos, "run_skill", fake_run_skill), contextlib.redirect_stdout(out):
            propose.cmd_propose(SimpleNamespace(description=words))
        return calls, out.getvalue()

    def test_propose_fresh_one_word(self):
        proposed = Path("board/propose")
        before = sorted(proposed.iterdir()) if proposed.exists() else []
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "new task from description" in out
        assert (sorted(proposed.iterdir()) if proposed.exists() else []) == before

    def test_propose_existing_idea(self):
        idea = Path("board/propose/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "proposing idea `caching`" in out

    def test_propose_revisits_existing_proposal(self):
        task = Path("board/propose/caching")
        task.mkdir(parents=True)
        (task / "idea.md").write_text("cache things")
        (task / "description.md").write_text("sharp")
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "revisiting proposal `caching`" in out

    def test_menu_lists_every_task_by_state(self):
        for name, files in {
            "z_idea": ["idea.md"],
            "m_proposed": ["description.md", "type.md"],
            "a_revisited": ["description.md", "implementation.md"],
        }.items():
            task = Path("board/propose", name)
            task.mkdir()
            for filename in files:
                (task / filename).write_text("x")
        menus = []

        def fake_menu(names, prompt, **kwargs):
            menus.append(kwargs["labels"])
            return names[1]

        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(propose, "select_menu", fake_menu), mock.patch.object(
            Telos, "run_skill", fake_run_skill
        ):
            propose.cmd_propose(SimpleNamespace(description=[]))
        assert [label.split("  ")[-1] for label in menus[0]] == [
            "(idea)",
            "(proposed)",
            "(revisited)",
        ]
        assert calls == [("telos-propose", "m_proposed")]

    def test_propose_none_starts_session(self):
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(propose, "select_menu", lambda *a, **k: None), mock.patch(
            "builtins.input", side_effect=AssertionError("input() called")
        ), mock.patch.object(Telos, "run_skill", fake_run_skill):
            propose.cmd_propose(SimpleNamespace(description=[]))
        assert calls == [("telos-propose",)]

    def test_proposal_state(self):
        task = Path("board/propose/t")
        (task / "subtasks").mkdir(parents=True)
        (task / "idea.md").write_text("x")
        assert Task(str(task)).proposal_state == "idea"
        (task / "description.md").write_text("x")
        (task / "plan.md").write_text("x")
        assert Task(str(task)).proposal_state == "revisited"
        (task / "subtasks").rmdir()
        assert Task(str(task)).proposal_state == "proposed"
        (task / ".claude" / ".cc-writes").mkdir(parents=True)
        assert Task(str(task)).proposal_state == "proposed"
        (task / "implementation.md").write_text("x")
        assert Task(str(task)).proposal_state == "revisited"
