import contextlib
import io
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, make_src, make_task
from telos.cli import common, revisit
from telos.telos import Telos


class TestRevisit(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def revisit(self, slug, answer="y"):
        out = io.StringIO()
        with mock.patch("builtins.input", return_value=answer) as asked:
            with contextlib.redirect_stdout(out):
                code = revisit.cmd_revisit(SimpleNamespace(slug=slug))
        self.asked = asked
        return code, out.getvalue()

    def test_lone_task_moves_without_confirmation(self):
        make_task("ready", "A")
        code, out = self.revisit("A")
        assert code == 0
        assert not self.asked.called
        assert "A: ready -> propose" in out
        assert "next: telos propose A" in out
        assert Path("board/propose/A").is_dir()

    def test_closed_stdin_counts_as_no(self):
        make_task("ready", "A")
        make_task("review", "B", dependencies=["A"])
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=EOFError):
            with contextlib.redirect_stdout(out):
                code = revisit.cmd_revisit(SimpleNamespace(slug="A"))
        assert code == 0
        assert "nothing moved" in out.getvalue()
        assert Path("board/ready/A").is_dir()

    def test_declined_moves_nothing(self):
        make_task("ready", "A")
        make_task("review", "B", dependencies=["A"])
        code, out = self.revisit("A", answer="n")
        assert code == 0
        assert "nothing moved" in out
        assert Path("board/ready/A").is_dir() and Path("board/review/B").is_dir()
        assert not Path("board/propose/A").exists()

    def test_clone_and_branch_removed(self):
        make_src()
        subprocess.run(["git", "-C", "src", "branch", "A"], check=True)
        make_task("inprogress", "A")
        Path("board/inprogress/A/src").mkdir()
        code, out = self.revisit("A")
        assert code == 0
        assert self.asked.called
        assert not Path("board/propose/A/src").exists()
        branches = subprocess.run(
            ["git", "-C", "src", "branch", "--list", "A"],
            capture_output=True, text=True, check=True,
        ).stdout
        assert branches.strip() == ""

    def test_menu_skips_propose_tasks(self):
        make_task("propose", "P")
        make_task("ready", "T")
        offered = []

        def fake_menu(names, prompt, **kwargs):
            offered.extend(names)
            return None

        with mock.patch.object(revisit, "select_menu", fake_menu):
            code = revisit.cmd_revisit(SimpleNamespace(slug=None))
        assert code == 0
        assert offered == ["T"]

    def test_menu_with_only_propose_tasks_has_nothing_to_revisit(self):
        make_task("propose", "P")
        code, out = self.revisit(None)
        assert code == 0
        assert "nothing to revisit" in out
        assert not self.asked.called

    def test_parked_task_with_description_goes_to_propose(self):
        Path("board/parked/A").mkdir(parents=True)
        Path("board/parked/A/description.md").write_text("d")
        Path("board/parked/B").mkdir()
        Path("board/parked/B/dependencies.md").write_text("A\n")
        code, out = self.revisit("A")
        assert code == 0
        assert "next: telos propose A" in out
        assert Path("board/propose/A").is_dir()
        assert Path("board/ideas/B").is_dir()
        assert not Path("board/parked/A").exists()

    def test_parked_idea_goes_to_ideas(self):
        Path("board/parked/I").mkdir(parents=True)
        Path("board/parked/I/idea.md").write_text("i")
        code, _ = self.revisit("I")
        assert code == 0
        assert Path("board/ideas/I").is_dir()

    def test_parked_refused_when_target_exists(self):
        make_task("ideas", "I")
        Path("board/parked/I").mkdir(parents=True)
        self.assert_error(lambda: self.revisit("I"), "already in", "then retry")
        assert Path("board/parked/I").is_dir()

    def test_menu_labels_parked_tasks(self):
        Path("board/parked/P").mkdir(parents=True)
        captured = {}

        def fake_menu(names, prompt, **kwargs):
            captured["labels"] = kwargs["labels"]
            return None

        with mock.patch.object(revisit, "select_menu", fake_menu):
            revisit.cmd_revisit(SimpleNamespace(slug=None))
        assert captured["labels"] == ["P  (parked)"]

    def test_already_in_propose(self):
        make_task("propose", "A")
        code, out = self.revisit("A")
        assert code == 0
        assert "next: telos propose A" in out

    def test_archived_and_unknown_exit(self):
        Path("board/archive/A").mkdir(parents=True)
        for slug in ("A", "nope"):
            self.assert_error(
                lambda: self.revisit(slug),
                slug,
                "telos idea" if slug == "A" else "telos tree",
            )

    def test_refused_while_merging(self):
        make_task("done", "A")
        make_task("ready", "B", dependencies=["A"])
        t = Telos()
        with mock.patch.object(common, "merging_task", return_value=t.board.done.task("A")):
            self.assert_error(lambda: self.revisit("A"), "is being merged", "telos reject")
        assert Path("board/done/A").is_dir() and Path("board/ready/B").is_dir()

    def make_origin_task(self, board, name, origin="O", **kwargs):
        path = make_task(board, name, **kwargs)
        origin_dir = path / "origin" / origin
        origin_dir.mkdir(parents=True)
        (origin_dir / "description.md").write_text("the idea\n")
        (origin_dir / "type.md").write_text("feature\n")
        return path

    def test_siblings_merge_into_origin(self):
        self.make_origin_task("backlog", "A")
        self.make_origin_task("inprogress", "B", dependencies=["A"])
        Path("board/inprogress/B/src").mkdir()
        make_task("ready", "C", dependencies=["B"])
        code, out = self.revisit("A")
        assert code == 0
        assert out.rstrip().endswith("next: telos propose O  (or /telos-propose O in chat)")
        origin = Path("board/propose/O")
        assert (origin / "description.md").read_text() == "the idea\n"
        assert (origin / "type.md").is_file()
        for name in ("A", "B"):
            assert (origin / "subtasks" / name).is_dir()
            assert not (origin / "subtasks" / name / "src").exists()
            assert not (origin / "subtasks" / name / "origin").exists()
        assert not (origin / "archived.md").exists()
        assert Path("board/propose/C").is_dir()
        for board in ("backlog", "ready", "inprogress", "review", "done"):
            assert not list(Path("board", board).glob("[A-Z]"))

    def test_done_sibling_refuses(self):
        self.make_origin_task("backlog", "A")
        self.make_origin_task("done", "B")
        self.assert_error(lambda: self.revisit("A"), "tasks of O are done: B", "telos merge B")
        assert Path("board/backlog/A").is_dir() and Path("board/done/B").is_dir()
        assert not Path("board/propose/O").exists()

    def test_archived_sibling_listed(self):
        self.make_origin_task("backlog", "A")
        archived = self.make_origin_task("backlog", "Z")
        Path("board/archive").mkdir(parents=True)
        archived.rename("board/archive/Z")
        code, _ = self.revisit("A")
        assert code == 0
        assert Path("board/propose/O/archived.md").read_text() == "Z\n"

    def test_origin_already_in_propose(self):
        self.make_origin_task("backlog", "A")
        make_task("propose", "O")
        self.assert_error(lambda: self.revisit("A"), "O already in board/propose", "board/propose/O")
        assert Path("board/backlog/A").is_dir()

    def test_origin_declined(self):
        self.make_origin_task("backlog", "A")
        code, out = self.revisit("A", answer="n")
        assert code == 0
        assert "nothing moved" in out
        assert Path("board/backlog/A/origin").is_dir()
        assert not Path("board/propose/O").exists()

    def test_revisit_moves_transitive_dependents_and_keeps_files(self):
        make_task("backlog", "base")
        make_task("ready", "mid", dependencies=["base"])
        make_task("done", "top", dependencies=["mid"])
        make_task("ready", "other")
        Path("board/ready/mid/implementation.md").write_text("steps\n")
        t = Telos()
        with mock.patch("builtins.input", return_value="y"), contextlib.redirect_stdout(io.StringIO()):
            assert revisit.revisit_task(t, t.board.backlog.task("base"), t.board.backlog) == 0
        assert [task.name for task in t.board.propose.tasks()] == ["base", "mid", "top"]
        assert [task.name for task in t.board.ready.tasks()] == ["other"]
        assert Path("board/propose/mid/implementation.md").is_file()
