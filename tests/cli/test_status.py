from pathlib import Path
from unittest import mock

from telos_loader import InTempDir, make_src
from telos.cli import common
from telos.telos import Telos
from cli.test_project import make_remote, run


class TestStatus(InTempDir):
    def test_status_lists_rw_projects_only(self):
        make_src()
        run("project", "add", make_remote("lib"))
        run("project", "add", make_remote("pinned"), "--ro")
        out = run("status")[1]
        self.assertIn("src          clean", out)
        self.assertIn("lib          clean", out)
        self.assertNotIn("pinned", out)

    def test_status_shows_archived_and_pending_compaction(self):
        make_src()
        self.assertIn("archived     0\n", run("status")[1])
        for name, pending in (("a", True), ("b", False), ("c", True)):
            Path("board/archive", name).mkdir(parents=True)
            if pending:
                Path("board/archive", name, common.COMPACT_PENDING_MARKER).touch()
        self.assertIn("archived     3 (2 pending compaction)", run("status")[1])
        Path("board/archive/a", common.COMPACT_PENDING_MARKER).unlink()
        Path("board/archive/c", common.COMPACT_PENDING_MARKER).unlink()
        self.assertIn("archived     3\n", run("status")[1])

    def test_src_merge_does_not_hide_another_projects_changes(self):
        make_src()
        run("project", "add", make_remote("lib"))
        Path("lib/dirty.txt").write_text("x")
        merging = mock.Mock()
        merging.name = "some_task"
        with mock.patch.object(common, "merging_task", return_value=merging):
            steps = common.settle_steps(Telos(), "lib")
        self.assertEqual(len(steps), 1)
        self.assertIn("uncommitted changes", steps[0])
        self.assertNotIn("being merged", steps[0])
