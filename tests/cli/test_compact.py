import contextlib
import io
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, make_src, make_task
from telos.board import BOARD_ARCHIVE_DIR
from telos.task import PROJECT_FILE, Task
from telos.cli import common, compact
from telos.cli.common import COMPACT_PENDING_MARKER
from telos.telos import Telos
from cli.test_merge import write_feature
from cli.test_project import make_remote, run


def crash_after_write(self, *args, **kwargs):
    write_feature(self, *args, **kwargs)
    raise subprocess.CalledProcessError(1, "telos-compact")


class TestDeferredCompact(InTempDir):
    def archive_deferred(self, *names, keep=True):
        t = Telos()
        t.config["archive"].update({"compact_on_accept": False, "keep": keep})
        calls = []
        for name in names:
            make_task("done", name)
            with mock.patch.object(Telos, "run_skill", lambda *a, **k: calls.append(a)):
                with contextlib.redirect_stdout(io.StringIO()):
                    assert common.archive_task(t, t.board.done.task(name))
        assert calls == []
        return t

    def compact(self, t, skill=write_feature):
        calls = []

        def run_skill(self, *args, **kwargs):
            calls.append(args)
            return skill(self, *args, **kwargs)

        with mock.patch.object(Telos, "run_skill", run_skill):
            with mock.patch.object(compact, "Telos", return_value=t):
                with contextlib.redirect_stdout(io.StringIO()):
                    return compact.cmd_compact(SimpleNamespace()), calls

    def test_accept_writes_marker_and_skips_skill(self):
        self.archive_deferred("x", keep=False)
        assert Path(BOARD_ARCHIVE_DIR, "x", COMPACT_PENDING_MARKER).is_file()

    def test_compact_one_run_clears_markers(self):
        t = self.archive_deferred("x", "y")
        code, calls = self.compact(t)
        assert code == 0 and calls == [("telos-compact", "spec/features/main")]
        for name in "xy":
            assert Path(BOARD_ARCHIVE_DIR, name).is_dir()
            assert not Path(BOARD_ARCHIVE_DIR, name, COMPACT_PENDING_MARKER).exists()

    def test_compact_failure_keeps_markers(self):
        t = self.archive_deferred("x")
        code, _ = self.compact(t, skill=crash_after_write)
        assert code == 1
        assert Path(BOARD_ARCHIVE_DIR, "x", COMPACT_PENDING_MARKER).is_file()

    def test_compact_no_change_succeeds(self):
        t = self.archive_deferred("x")
        code, _ = self.compact(t, skill=lambda *a, **k: None)
        assert code == 0
        assert not Path(BOARD_ARCHIVE_DIR, "x", COMPACT_PENDING_MARKER).exists()

    def test_compact_keep_false_deletes_tasks(self):
        t = self.archive_deferred("x", keep=False)
        code, _ = self.compact(t)
        assert code == 0 and not Path(BOARD_ARCHIVE_DIR, "x").exists()

    def test_compact_nothing_pending(self):
        code, calls = self.compact(Telos())
        assert code == 0 and calls == []


class TestCompactErrors(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()

    def stderr_of(self, call):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            result = call()
        return result, err.getvalue()

    def test_compact_task_failure_is_reported(self):
        make_task("done", "A")
        t = Telos()
        with mock.patch.object(common, "run_compaction", return_value=False):
            ok, err = self.stderr_of(lambda: common.compact_task(t, t.board.done.task("A")))
        assert ok is False
        assert "error: compaction of A failed" in err
        assert "fix: telos merge A" in err

    def test_compact_command_failure_is_reported(self):
        make_task("archive", "A")
        Path("board/archive/A", COMPACT_PENDING_MARKER).touch()
        with mock.patch.object(compact, "run_compaction", return_value=False):
            code, err = self.stderr_of(lambda: compact.cmd_compact(SimpleNamespace()))
        assert code == 1
        assert "error: compaction of main failed (A)" in err
        assert "fix: telos compact" in err


class TestCompactFeaturesDir(InTempDir):
    def test_compact_uses_project_features_dir(self):
        run("project", "add", make_remote("lib"))
        path = make_task("done", "t")
        (path / PROJECT_FILE).write_text("lib\n")
        seen = {}

        def fake_skill(self, name, *args):
            seen["target"] = args[-1]
            Path(args[-1], "x.md").write_text("# x\n")

        with mock.patch.object(Telos, "run_skill", fake_skill):
            self.assertTrue(common.compact_task(Telos(), Task(str(path))))
        self.assertEqual(seen["target"], "spec/features/lib")

    def test_old_layout_fails_with_fix(self):
        Path("spec/features").mkdir(parents=True)
        Path("spec/features/a.md").write_text("# a\n")
        Path("board/archive/A").mkdir(parents=True)
        Path("board/archive/A", COMPACT_PENDING_MARKER).touch()
        with self.assertRaises(SystemExit) as raised:
            with contextlib.redirect_stderr(io.StringIO()) as err:
                compact.cmd_compact(SimpleNamespace())
        self.assertEqual(raised.exception.code, 1)
        self.assertIn("spec/features/ holds feature files directly", err.getvalue())
        self.assertIn("fix: mkdir spec/features/main && git mv spec/features/*.md spec/features/main/", err.getvalue())

    def test_old_layout_fails_compact_task(self):
        Path("spec/features").mkdir(parents=True)
        Path("spec/features/a.md").write_text("# a\n")
        path = make_task("done", "t")
        with self.assertRaises(SystemExit) as raised:
            with contextlib.redirect_stderr(io.StringIO()) as err:
                common.compact_task(Telos(), Task(str(path)))
        self.assertEqual(raised.exception.code, 1)
        self.assertIn("fix: mkdir spec/features/main", err.getvalue())
