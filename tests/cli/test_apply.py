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

    def skill(self, name, *args, **kwargs):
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

    def test_refused_with_unmerged_dependency(self):
        make_src()
        git("projects/main", "branch", "U")
        make_task("done", "U")
        make_task("ready", "A", dependencies=["U"])
        self.assert_error(lambda: self.apply("A"), "U is not merged yet", "telos merge U")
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
        task.src.clone("projects/main", "develop", "A")
        Path(task.src.path, "f.txt").write_text("hi\n")
        code, _ = self.apply("A")
        assert code == 0
        assert Path("projects/main/f.txt").read_text() == "hi\n"
        assert not Path("board/manual/A/src").exists()

    def test_inprogress_clone_binary_file_lands_in_src(self):
        make_src()
        make_task("inprogress", "A")
        task = Telos().board.inprogress.task("A")
        task.src.clone("projects/main", "develop", "A")
        Path(task.src.path, "f.bin").write_bytes(bytes(range(256)))
        code, _ = self.apply("A")
        assert code == 0
        assert Path("projects/main/f.bin").read_bytes() == bytes(range(256))

    def test_accept_archives_manual_task(self):
        make_src()
        make_task("manual", "A")
        assert accept.cmd_accept(SimpleNamespace(slug="A")) == 0
        assert not Path("board/manual/A").exists()

    def test_clone_work_conflicting_with_local_edits_leaves_src_untouched(self):
        make_src()
        Path("projects/main/f.txt").write_text("base\n")
        git("projects/main", "add", "f.txt")
        git("projects/main", "commit", "-q", "-m", "f")
        make_task("inprogress", "A")
        task = Telos().board.inprogress.task("A")
        task.src.clone("projects/main", "develop", "A")
        Path(task.src.path, "f.txt").write_text("clone\n")
        Path("projects/main/f.txt").write_text("uncommitted\n")
        code, out = self.apply("A")
        assert code == 1
        assert "does not apply" in out
        assert Path("projects/main/f.txt").read_text() == "uncommitted\n"
        assert git("projects/main", "status", "--porcelain").strip() == "M f.txt"
        assert Path("board/manual/A/src").is_dir()

    def test_skill_works_directly_in_src(self):
        make_src()
        make_task("ready", "A")

        def implement(slug):
            Path("projects/main/new.txt").write_text("done\n")
            Path(f"board/manual/{slug}/next").write_text("review\n")

        self.agent = implement
        code, _ = self.apply("A")
        assert code == 0
        assert self.skills == [("telos-apply", ("A",))]
        assert Path("projects/main/new.txt").read_text() == "done\n"
        assert not Path("board/manual/A/src").exists()
        assert not Path("board/manual/A/next").exists()
        assert Path("board/manual/A").is_dir()

    def test_next_archive_archives_task_with_uncommitted_changes(self):
        make_src()
        make_task("ready", "A")

        def implement(slug):
            Path("projects/main/new.txt").write_text("done\n")
            Path(f"board/manual/{slug}/next").write_text("archive\n")

        self.agent = implement
        code, _ = self.apply("A")
        assert code == 0
        assert not Path("board/manual/A").exists()
        assert "?? new.txt" in git("projects/main", "status", "--porcelain")

    def test_blocked_task_is_not_archived(self):
        make_src()
        make_task("ready", "A")

        def block(slug):
            Path(f"board/manual/{slug}/next").write_text("archive\n")
            Path(f"board/manual/{slug}/blocked.md").write_text("# Blocked\n")

        self.agent = block
        code, _ = self.apply("A")
        assert code == 1
        assert Path("board/manual/A").is_dir()

    def test_task_without_implementation_goes_back_to_propose(self):
        make_src()
        make_task("backlog", "A", implementation=False)
        self.assert_error(
            lambda: self.apply("A"), "A has no implementation.md, it was moved back to propose", "telos plan A"
        )
        assert Path("board/propose/A").is_dir()
        assert not Path("board/backlog/A").exists()
        assert self.skills == []

    def test_task_without_implementation_with_dependents_asks_first(self):
        make_src()
        make_task("backlog", "A", implementation=False)
        make_task("backlog", "B", dependencies=["A"])
        self.assert_error(lambda: self.apply("A", answer="n"), "A has no implementation.md", "telos plan A")
        assert Path("board/backlog/A").is_dir()
        assert Path("board/backlog/B").is_dir()
        assert self.skills == []

    def test_manual_task_without_implementation_is_not_moved(self):
        make_src()
        make_task("manual", "A", implementation=False)
        self.assert_error(lambda: self.apply("A"), "A has no implementation.md", "telos plan A")
        assert Path("board/manual/A").is_dir()
        assert self.skills == []

    def test_skill_assumes_implementation_exists(self):
        skill = Path(apply.__file__).parent.parent / "templates/skills/telos-apply/SKILL.md.j2"
        assert "`implementation.md` is missing" not in skill.read_text()

    def test_blocked_skill_is_reported(self):
        make_src()
        make_task("ready", "A")
        self.agent = lambda slug: Path(f"board/manual/{slug}/blocked.md").write_text("# Blocked\n")
        code, out = self.apply("A")
        assert code == 1
        assert "blocked" in out

    def test_rebase_conflict_goes_to_the_rebase_skill(self):
        make_src()
        Path("projects/main/f.txt").write_text("base\n")
        git("projects/main", "add", "f.txt")
        git("projects/main", "commit", "-q", "-m", "f")
        make_task("inprogress", "A")
        task = Telos().board.inprogress.task("A")
        task.src.clone("projects/main", "develop", "A")
        Path(task.src.path, "f.txt").write_text("clone\n")
        task.src.commit("A")
        Path("projects/main/f.txt").write_text("local\n")
        git("projects/main", "commit", "-q", "-am", "local")
        self.apply("A")
        assert ("telos-run", ("rebase", "A", "develop")) in self.skills
        # the mock resolved nothing: the task restarted from the base
        assert Path("projects/main/f.txt").read_text() == "local\n"

    def test_unknown_slug(self):
        self.assert_error(lambda: self.apply("no_such_task"), "does not exist", "telos tree")

    def test_unknown_project(self):
        make_task("ready", "A")
        Path("board/ready/A/project.md").write_text("nowhere\n")
        self.assert_error(lambda: self.apply("A"), "project nowhere is unknown", "project.md")
        assert Path("board/ready/A").is_dir()

    def test_no_selection_from_menu(self):
        make_task("ready", "A")
        with mock.patch.object(apply, "apply_menu", return_value=None):
            self.assert_error(lambda: self.apply(""), "no task selected", "telos apply")

    def test_menu_has_a_section_per_board(self):
        make_task("backlog", "back")
        make_task("ready", "rea")
        make_task("review", "rev")
        out = io.StringIO()
        with mock.patch("builtins.input", return_value="0"), contextlib.redirect_stdout(out):
            self.assert_error(lambda: apply.cmd_apply(SimpleNamespace(slug="")), "no task selected", "telos apply")
        text = out.getvalue()
        assert text.index("review:") < text.index("  1. rev") < text.index("ready:") < text.index("backlog:")
        assert "  0. none\n\nreview:" in text
        assert Path("board/review/rev").is_dir()

    def test_menu_picks_a_task_in_its_board(self):
        make_src()
        make_task("ready", "A")
        make_task("backlog", "B")
        with mock.patch("builtins.input", return_value="2"):
            code, _ = self.apply("", answer="2")
        assert code == 0
        assert self.skills == [("telos-apply", ("B",))]

    def test_proposal_is_refused(self):
        make_task("propose", "P")
        Path("board/propose/P/description.md").write_text("x")
        self.assert_error(lambda: self.apply("P"), "it is a proposal", "telos plan P")
        assert Path("board/propose/P").is_dir()

    def test_idea_is_refused(self):
        make_task("ideas", "I")
        self.assert_error(lambda: self.apply("I"), "it is an idea", "telos propose I")
        assert Path("board/ideas/I").is_dir()

    def test_accept_slug_not_in_manual(self):
        make_task("ready", "A")
        self.assert_error(
            lambda: accept.cmd_accept(SimpleNamespace(slug="A")), "does not exist", "telos tree"
        )
        assert Path("board/ready/A").is_dir()

    def test_accept_archives_with_uncommitted_changes(self):
        make_src()
        make_task("manual", "A")
        Path("projects/main/f.txt").write_text("wip\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = accept.cmd_accept(SimpleNamespace(slug="A"))

        assert code == 0
        assert not Path("board/manual/A").exists()
        assert "projects/main/ has uncommitted changes" in out.getvalue()
        # the work stays in the project for the user to commit
        assert Path("projects/main/f.txt").read_text() == "wip\n"
