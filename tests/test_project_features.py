import os
from pathlib import Path
from unittest import mock

from telos_loader import telos, InTempDir, make_src, make_task
from test_project import make_remote, run


class TestProjectFeatures(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Path("spec/features").mkdir(parents=True)
        Path("spec/features/a.md").write_text("# a\n")

    def test_first_rw_add_moves_features(self):
        run("project", "add", make_remote("lib"))
        self.assertFalse(Path("spec/features").exists())
        self.assertTrue(Path("spec/src/features/a.md").is_file())

    def test_ro_add_and_second_rw_add_do_not_move(self):
        run("project", "add", "--ro", make_remote("docs"))
        self.assertTrue(Path("spec/features/a.md").is_file())
        run("project", "add", make_remote("lib"))
        Path("spec/src/features/b.md").write_text("# b\n")
        run("project", "add", make_remote("other"))
        self.assertEqual(sorted(os.listdir("spec/src/features")), ["a.md", "b.md"])
        self.assertFalse(Path("spec/features").exists())

    def test_src_only_keeps_features(self):
        self.assertEqual(telos.features_dir(telos.Telos(), "src"), "spec/features")

    def test_compact_uses_project_features_dir(self):
        run("project", "add", make_remote("lib"))
        path = make_task("done", "t")
        (path / telos.PROJECT_FILE).write_text("lib\n")
        seen = {}

        def fake_skill(self, name, *args, allowed_dirs=None, interactive=True):
            seen["dirs"] = allowed_dirs
            Path(allowed_dirs[0], "x.md").write_text("# x\n")

        with mock.patch.object(telos.Telos, "run_skill", fake_skill):
            self.assertTrue(telos.compact_task(telos.Telos(), telos.Task(str(path))))
        self.assertEqual(seen["dirs"], ["spec/lib/features"])
