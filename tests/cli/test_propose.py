import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir
from telos.task import Task
from telos.cli import propose
from telos.telos import Telos


def test_propose_skill_plans_small_tasks():
    skill = Path(propose.__file__).parent.parent / "templates/skills/telos-propose/SKILL.md.j2"
    text = skill.read_text()
    assert "`<small task>`" in text
    assert "plan it as one unit" in text
    assert "implementation.md" in text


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
        idea = Path("board/ideas/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "proposing idea `caching`" in out
        assert idea.exists() and not Path("board/propose/caching").exists()

    def test_idea_moves_once_described(self):
        idea = Path("board/ideas/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")

        def sharpen(self, name, *args, **kwargs):
            (idea / "description.md").write_text("sharp")

        with mock.patch.object(Telos, "run_skill", sharpen), contextlib.redirect_stdout(io.StringIO()):
            propose.cmd_propose(SimpleNamespace(description=["caching"]))
        assert not idea.exists()
        assert Path("board/propose/caching/idea.md").exists()

    def test_idea_move_refuses_clash(self):
        idea = Path("board/ideas/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        Path("board/propose/caching").mkdir(parents=True)

        def sharpen(self, name, *args, **kwargs):
            (idea / "description.md").write_text("sharp")

        with mock.patch.object(Telos, "run_skill", sharpen), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                propose.cmd_propose(SimpleNamespace(description=["caching"]))
        assert idea.exists()

    def test_propose_revisits_existing_proposal(self):
        task = Path("board/propose/caching")
        task.mkdir(parents=True)
        (task / "idea.md").write_text("cache things")
        (task / "description.md").write_text("sharp")
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "revisiting proposal `caching`" in out

    def menu(self, answer, editor="a new task"):
        """Run the bare menu with `answer` typed; the printed menu and skill calls."""
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))

        out = io.StringIO()
        with mock.patch("builtins.input", return_value=answer), mock.patch.object(
            Telos, "run_skill", fake_run_skill
        ), mock.patch.object(propose, "editor_text", return_value=editor), contextlib.redirect_stdout(out):
            propose.cmd_propose(SimpleNamespace(description=[]))
        return calls, out.getvalue()

    def make(self, board, name, *files):
        task = Path("board", board, name)
        task.mkdir(parents=True)
        for filename in files:
            (task / filename).write_text("x")

    def test_menu_sections(self):
        self.make("ideas", "abc", "idea.md", "priority.md")
        self.make("ideas", "foo", "idea.md")
        self.make("propose", "bar", "description.md", "type.md")
        self.make("propose", "xyz", "description.md", "implementation.md")
        calls, out = self.menu("3")
        assert calls == [("telos-propose", "bar")]
        assert out.index("work on idea:") < out.index("abc") < out.index("update proposed tasks:")
        assert "  1. abc" in out and "  2. foo" in out
        assert "abc  (revisited)" not in out
        assert "  4. xyz  (revisited)" in out and "bar  (" not in out
        assert "  0. create new task\n\nwork on idea:" in out

    def test_menu_default_creates_new_task(self):
        self.make("ideas", "abc", "idea.md")
        assert self.menu("")[0] == [("telos-propose", "a new task")]
        assert self.menu("0")[0] == [("telos-propose", "a new task")]

    def test_menu_zero_with_empty_editor_cancels(self):
        self.make("ideas", "abc", "idea.md")
        with mock.patch.object(Telos, "run_skill") as run_skill:
            self.assert_error(
                lambda: self.menu("0", editor=""),
                "propose cancelled: empty description",
                'telos propose "<text>"',
            )
        run_skill.assert_not_called()

    def test_menu_leaves_out_empty_section(self):
        self.make("ideas", "abc", "idea.md")
        _, out = self.menu("")
        assert "work on idea:" in out and "update proposed tasks:" not in out

    def test_menu_both_empty_skips_menu(self):
        calls, out = self.menu("")
        assert calls == [("telos-propose", "a new task")] and out == ""

    def test_proposal_state(self):
        task = Path("board/propose/t")
        (task / "subtasks").mkdir(parents=True)
        (task / "idea.md").write_text("x")
        (task / "description.md").write_text("x")
        (task / "plan.md").write_text("x")
        assert Task(str(task)).proposal_state == "revisited"
        (task / "subtasks").rmdir()
        assert Task(str(task)).proposal_state == "proposed"
        (task / ".claude" / ".cc-writes").mkdir(parents=True)
        assert Task(str(task)).proposal_state == "proposed"
        (task / "implementation.md").write_text("x")
        assert Task(str(task)).proposal_state == "revisited"
