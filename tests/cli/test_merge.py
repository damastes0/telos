import contextlib
import io
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, make_src, make_task
from telos.board import BOARD_ARCHIVE_DIR
from telos.task import Task
from telos.cli import menu, merge
from telos.cli.common import COMPACT_PENDING_MARKER, MERGED_MARKER
from telos.telos import Telos


def write_feature(self, name, *args, **kwargs):
    """Stand-in for run_skill("telos-compact", ...): writes a feature file."""
    Path(args[-1], "f.md").write_text(f"# f\n\n- from {args[0]}\n")


class TestMergeArchive(InTempDir):
    def run_done(self, archive=None, skill=write_feature):
        make_task("done", "x")
        t = Telos()
        t.config["archive"].update(archive or {})
        calls = []

        def run_skill(self, *args, **kwargs):
            calls.append(args)
            return skill(self, *args, **kwargs)

        with mock.patch.object(Telos, "run_skill", run_skill):
            with mock.patch.object(merge, "Telos", return_value=t):
                with contextlib.redirect_stdout(io.StringIO()):
                    return merge.cmd_merge(SimpleNamespace(task="x")), calls

    def test_compact_writes_feature_and_archives(self):
        code, calls = self.run_done({"compact_on_accept": True})
        assert code == 0 and calls == [("telos-compact", "x", "spec/features/main")]
        assert "from x" in Path("spec/features/main/f.md").read_text()
        assert Path("board/archive/x").is_dir()

    def test_keep_false_deletes(self):
        code, _ = self.run_done({"compact_on_accept": True, "keep": False})
        assert code == 0
        assert not Path("board/done/x").exists()
        assert not Path(BOARD_ARCHIVE_DIR, "x").exists()

    def test_default_defers_compaction(self):
        code, calls = self.run_done()
        assert code == 0 and calls == []
        assert Path(BOARD_ARCHIVE_DIR, "x", COMPACT_PENDING_MARKER).exists()

    def test_compact_false_skips_skill(self):
        code, calls = self.run_done({"compact": False})
        assert code == 0 and calls == []
        assert Path(BOARD_ARCHIVE_DIR, "x").is_dir()

    def test_skill_failure_keeps_task_in_done(self):
        def failing(self, *args, **kwargs):
            raise subprocess.CalledProcessError(1, "claude")

        code, _ = self.run_done({"compact_on_accept": True}, skill=failing)
        assert code == 1
        assert Path("board/done/x").is_dir()

    def test_unchanged_features_count_as_success(self):
        code, _ = self.run_done({"compact_on_accept": True}, skill=lambda *a, **k: None)
        assert code == 0 and Path(BOARD_ARCHIVE_DIR, "x").is_dir()

    def test_done_retries_archive_after_failed_accept(self):
        make_task("done", "x")
        Path("board/done/x", MERGED_MARKER).touch()
        make_src()
        t = Telos()
        with mock.patch.object(Telos, "run_skill", write_feature):
            with contextlib.redirect_stdout(io.StringIO()):
                assert merge.cmd_merge(SimpleNamespace(task="x")) == 0
        assert Path(BOARD_ARCHIVE_DIR, "x").is_dir()
        assert not Path("board/ready/x").exists()


class TestMerge(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()

    def test_done_without_a_branch_is_archived(self):
        make_task("done", "A")
        make_task("done", "B")
        Path("board/done/B/dependencies.md").write_text("A\n")
        repo = mock.Mock()
        repo.exists.return_value = True
        repo.is_clean.return_value = True
        repo.has_branch.return_value = False
        with (
            mock.patch.object(merge, "check_target", return_value=None),
            mock.patch.object(Telos, "repo", return_value=repo),
            mock.patch.object(Telos, "base_branch", return_value="main"),
            mock.patch.object(Task, "src_land"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            code = merge.cmd_merge(SimpleNamespace(task="A"))

        assert code == 0
        assert Path(BOARD_ARCHIVE_DIR, "A").is_dir()
        assert not Path("board/ready/A").exists()
        assert not Path("board/done/B/dependencies.md").exists()

    def test_menu_lists_dependencies_first_with_after_suffix(self):
        make_task("done", "urgent", priority=0, dependencies=["base", "elsewhere"])
        make_task("done", "base", priority=2)
        make_task("done", "loose", priority=1)
        out = io.StringIO()
        with (
            mock.patch.object(menu, "is_tty", return_value=False),
            mock.patch("builtins.input", return_value="4"),
            contextlib.redirect_stdout(out),
        ):
            code = merge.cmd_merge(SimpleNamespace(task=None))

        assert code == 0
        lines = [line.strip() for line in out.getvalue().splitlines() if line.startswith("  ")]
        assert lines == [
            "1. loose  [P1]",
            "2. base  [P2]",
            "3. urgent  [P0]  (after: base)",
            "4. None",
        ]
        assert Path("board/done/urgent").is_dir()
