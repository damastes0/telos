import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, git, make_src, make_task
from telos.cli import accept, apply
from telos.telos import Telos


class TestApply(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()
        self.skills = []
        self.agent = None

    def apply(self, slug, answer="y"):
        out = io.StringIO()
        with (
            mock.patch("builtins.input", side_effect=[answer]),
            mock.patch.object(Telos, "run_skill", self.skill),
            contextlib.redirect_stdout(out),
        ):
            code = apply.cmd_apply(SimpleNamespace(slug=slug))
        return code, out.getvalue()

    def skill(self, name, *args):
        self.skills.append((name, args))
        if self.agent:
            self.agent(args[0])

    def test_moves_task_to_manual(self):
        make_src()
        make_task("backlog", "A")
        code, _ = self.apply("A")
        assert code == 0
        assert Path("board/manual/A").is_dir()
        assert not Path("board/backlog/A").exists()

    def test_refused_with_unmet_dependency(self):
        make_task("ready", "A", dependencies=["U"])
        self.assert_error(lambda: self.apply("A"), "dependencies are not done", "telos ready")
        assert Path("board/ready/A").is_dir()

    def test_stacking_needs_confirmation(self):
        make_src()
        make_task("manual", "M")
        make_task("ready", "A")
        code, _ = self.apply("A", answer="n")
        assert code == 1
        assert Path("board/ready/A").is_dir()

    def test_inprogress_clone_work_lands_in_src(self):
        make_src()
        make_task("inprogress", "A")
        task = Telos().board.inprogress.task("A")
        task.src.clone("src", "develop", "A")
        Path(task.src.path, "f.txt").write_text("hi\n")
        code, _ = self.apply("A")
        assert code == 0
        assert Path("src/f.txt").read_text() == "hi\n"
        assert not Path("board/manual/A/src").exists()

    def test_accept_archives_manual_task(self):
        make_src()
        make_task("manual", "A")
        assert accept.cmd_accept(SimpleNamespace(slug="A")) == 0
        assert not Path("board/manual/A").exists()

    def test_clone_work_conflicting_with_local_edits_leaves_src_untouched(self):
        make_src()
        Path("src/f.txt").write_text("base\n")
        git("src", "add", "f.txt")
        git("src", "commit", "-q", "-m", "f")
        make_task("inprogress", "A")
        task = Telos().board.inprogress.task("A")
        task.src.clone("src", "develop", "A")
        Path(task.src.path, "f.txt").write_text("clone\n")
        Path("src/f.txt").write_text("uncommitted\n")
        code, out = self.apply("A")
        assert code == 1
        assert "does not apply" in out
        assert Path("src/f.txt").read_text() == "uncommitted\n"
        assert git("src", "status", "--porcelain").strip() == "M f.txt"
        assert Path("board/manual/A/src").is_dir()

    def test_skill_runs_on_the_manual_task_and_work_lands(self):
        make_src()
        make_task("ready", "A")

        def implement(slug):
            Path(f"board/manual/{slug}/src/new.txt").write_text("done\n")
            Path(f"board/manual/{slug}/next").write_text("review\n")

        self.agent = implement
        code, _ = self.apply("A")
        assert code == 0
        assert self.skills == [("telos-apply", ("A",))]
        assert Path("src/new.txt").read_text() == "done\n"
        assert not Path("board/manual/A/src").exists()
        assert not Path("board/manual/A/next").exists()
        assert Path("board/manual/A").is_dir()

    def test_backlog_task_without_implementation_still_runs_the_skill(self):
        make_src()
        make_task("backlog", "A")
        assert not Path("board/backlog/A/implementation.md").exists()
        code, _ = self.apply("A")
        assert code == 0
        assert self.skills == [("telos-apply", ("A",))]

    def test_skill_plans_when_implementation_is_missing(self):
        skill = Path(apply.__file__).parent.parent / "templates/skills/telos-apply/SKILL.md.j2"
        assert "If `implementation.md` is missing" in skill.read_text()

    def test_blocked_skill_keeps_the_clone(self):
        make_src()
        make_task("ready", "A")
        self.agent = lambda slug: Path(f"board/manual/{slug}/blocked.md").write_text("# Blocked\n")
        code, out = self.apply("A")
        assert code == 1
        assert "blocked" in out
        assert Path("board/manual/A/src").is_dir()

    def test_rebase_conflict_goes_to_the_rebase_skill(self):
        make_src()
        Path("src/f.txt").write_text("base\n")
        git("src", "add", "f.txt")
        git("src", "commit", "-q", "-m", "f")
        make_task("inprogress", "A")
        task = Telos().board.inprogress.task("A")
        task.src.clone("src", "develop", "A")
        Path(task.src.path, "f.txt").write_text("clone\n")
        task.src.commit("A")
        Path("src/f.txt").write_text("local\n")
        git("src", "commit", "-q", "-am", "local")
        self.apply("A")
        assert ("telos-rebase", ("A", "develop")) in self.skills
        # the mock resolved nothing: the task restarted from the base
        assert Path("src/f.txt").read_text() == "local\n"

    def test_unknown_slug(self):
        self.assert_error(lambda: self.apply("no_such_task"), "does not exist", "telos tree")

    def test_unknown_project(self):
        make_task("ready", "A")
        Path("board/ready/A/project.md").write_text("nowhere\n")
        self.assert_error(lambda: self.apply("A"), "project nowhere is unknown", "project.md")
        assert Path("board/ready/A").is_dir()

    def test_no_selection_from_menu(self):
        make_task("ready", "A")
        with mock.patch.object(apply, "choose_task", return_value=None):
            self.assert_error(lambda: self.apply(""), "no task selected", "telos apply")

    def test_accept_slug_not_in_manual(self):
        make_task("ready", "A")
        self.assert_error(
            lambda: accept.cmd_accept(SimpleNamespace(slug="A")), "does not exist", "telos tree"
        )
        assert Path("board/ready/A").is_dir()

    def test_accept_refuses_uncommitted_changes(self):
        make_src()
        make_task("manual", "A")
        Path("src/f.txt").write_text("wip\n")
        self.assert_error(
            lambda: accept.cmd_accept(SimpleNamespace(slug="A")), "uncommitted changes", "commit"
        )
        assert Path("board/manual/A").is_dir()
