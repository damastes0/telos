import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, make_task, make_task_dir
from telos.cli import plan
from telos.telos import Telos


def test_plan_skill_writes_implementation():
    skill = Path(plan.__file__).parent.parent / "templates/skills/telos-plan/SKILL.md.j2"
    assert "/<slug>/implementation.md" in skill.read_text()


class TestPlan(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def backlog(self, words, creates):
        """Run cmd_backlog; `creates` maps skill name -> dir to create."""
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            if name in creates:
                make_task_dir(creates[name])
            return 0

        out = io.StringIO()
        with mock.patch.object(Telos, "run_skill", fake_run_skill), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = plan.cmd_plan(SimpleNamespace(slug=words))
        return code, calls, out.getvalue()

    def test_menu_tags_proposal_state(self):
        for name, files in {
            "a_revisited": ["description.md", "implementation.md"],
            "z_proposed": ["description.md", "type.md"],
            "m_idea": ["idea.md"],
        }.items():
            task = Path("board/propose", name)
            task.mkdir()
            for filename in files:
                (task / filename).write_text("x")
        menus = []

        def fake_menu(names, prompt, **kwargs):
            menus.append(kwargs["labels"])
            return names[0]

        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(plan, "select_menu", fake_menu), mock.patch.object(
            Telos, "run_skill", fake_run_skill
        ):
            plan.cmd_plan(SimpleNamespace(slug=[]))
        assert [label.split("  ")[-1] for label in menus[0]] == [
            "(proposed)",
            "(revisited)",
        ]
        assert calls == [("telos-plan", "z_proposed")]

    def test_description_chains_propose_and_backlog(self):
        code, calls, out = self.backlog(
            ["add", "caching"],
            {
                "telos-propose": "board/propose/x",
                "telos-plan": "board/backlog/x",
            },
        )
        assert code == 0
        assert calls == [
            ("telos-propose", "add caching"),
            ("telos-plan", "x"),
        ]
        assert Path("board/propose/x/description.md").exists()

    def test_raw_idea_is_refused(self):
        idea = Path("board/ideas/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        with self.assertRaises(SystemExit) as exit_info:
            self.backlog(["caching"], {})
        assert exit_info.exception.code == 1

    def test_stops_when_propose_creates_nothing(self):
        code, calls, err = self.backlog(["add", "caching"], {})
        assert code == 1
        assert [c[0] for c in calls] == ["telos-propose"]
        assert "error: propose stopped, no task created" in err
        assert 'fix: telos propose "add caching"' in err

    def test_stops_when_backlog_creates_nothing(self):
        code, calls, err = self.backlog(
            ["add", "caching"], {"telos-propose": "board/propose/x"}
        )
        assert code == 1
        assert "error: plan stopped, task left in board/propose/x" in err
        assert "fix: telos plan x" in err

    def test_known_slug_runs_backlog_only(self):
        Path("board/propose/x").mkdir(parents=True)
        code, calls, out = self.backlog(["x"], {})
        assert code == 0
        assert calls == [("telos-plan", "x")]

    def test_no_selection(self):
        make_task("propose", "P")
        Path("board/propose/P/description.md").write_text("# P\n")
        with mock.patch.object(plan, "select_menu", return_value=None):
            self.assert_error(
                lambda: plan.cmd_plan(SimpleNamespace(slug=[])),
                "no task selected",
                "telos plan <slug>",
            )

    def test_plan_refuses_a_raw_idea(self):
        make_task("ideas", "raw")
        Path("board/ideas/raw/idea.md").write_text("an idea\n")
        self.assert_error(
            lambda: plan.cmd_plan(SimpleNamespace(slug=["raw"])),
            "raw is a raw idea",
            "telos propose raw",
        )

    def test_unknown_single_word_refused(self):
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append(name)
            return 0

        with mock.patch.object(Telos, "run_skill", fake_run_skill):
            self.assert_error(
                lambda: plan.cmd_plan(SimpleNamespace(slug=["typo"])),
                "task typo does not exist",
                "telos tree",
            )
        assert calls == []

    def test_several_words_still_chain(self):
        code, calls, _ = self.backlog(
            ["add", "caching"],
            {"telos-propose": "board/propose/x", "telos-plan": "board/backlog/x"},
        )
        assert code == 0
        assert [c[0] for c in calls] == ["telos-propose", "telos-plan"]
