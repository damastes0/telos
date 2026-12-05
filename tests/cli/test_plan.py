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

        def fake_menu(names, prompt, labels):
            menus.append(labels)
            return names[:1]

        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(plan, "multi_select_menu", fake_menu), mock.patch.object(
            Telos, "run_skill", fake_run_skill
        ):
            plan.cmd_plan(SimpleNamespace(slug=[]))
        assert [label.split("  ")[-1] for label in menus[0]] == [
            "(proposed)",
            "(revisited)",
        ]
        assert calls == [("telos-plan", "z_proposed")]

    def test_menu_plans_every_picked_slug_in_order(self):
        for name in ("a_one", "b_two"):
            make_task("propose", name)
            Path("board/propose", name, "description.md").write_text("x")
        calls = []

        def fake_run_skill(self, *args, **kwargs):
            calls.append(args)
            return 0

        with mock.patch.object(
            plan, "multi_select_menu", return_value=["b_two", "a_one"]
        ), mock.patch.object(Telos, "run_skill", fake_run_skill):
            plan.cmd_plan(SimpleNamespace(slug=[]))
        assert calls == [("telos-plan", "b_two", "a_one")]

    def test_raw_idea_is_refused(self):
        idea = Path("board/ideas/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        with self.assertRaises(SystemExit) as exit_info:
            self.backlog(["caching"], {})
        assert exit_info.exception.code == 1

    def test_text_naming_no_task_fails(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), mock.patch.object(
            Telos, "run_skill"
        ) as skill, self.assertRaises(SystemExit):
            plan.cmd_plan(SimpleNamespace(slug=["add", "caching"]))
        skill.assert_not_called()
        assert 'error: no task "add caching" in board/propose' in err.getvalue()
        assert 'fix: telos propose "add caching"' in err.getvalue()

    def test_known_slug_runs_backlog_only(self):
        Path("board/propose/x").mkdir(parents=True)
        code, calls, out = self.backlog(["x"], {})
        assert code == 0
        assert calls == [("telos-plan", "x")]

    def test_no_selection(self):
        make_task("propose", "P")
        Path("board/propose/P/description.md").write_text("# P\n")
        with mock.patch.object(plan, "multi_select_menu", return_value=[]):
            self.assert_error(
                lambda: plan.cmd_plan(SimpleNamespace(slug=[])),
                "no task selected",
                "telos plan <slug>",
            )

    def test_empty_propose_has_nothing_to_plan(self):
        code, calls, out = self.backlog([], {})
        assert code == 0
        assert calls == []
        assert out == "nothing to plan\n"

    def test_backlog_task_points_to_revisit(self):
        make_task("backlog", "planned")
        self.assert_error(
            lambda: plan.cmd_plan(SimpleNamespace(slug=["planned"])),
            "planned is already planned in board/backlog",
            "telos revisit planned",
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
                'no task "typo" in board/propose',
                'telos propose "typo"',
            )
        assert calls == []
