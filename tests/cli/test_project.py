import io
import os
import subprocess
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from telos_loader import telos, InTempDir, git, make_src, make_task
from telos.cli import common


def make_remote(name, tag=None):
    """A repo `name` with a `develop` branch (and a tag on its first commit)."""
    env = dict(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    os.environ.update(env)
    path = os.path.join(tempfile.mkdtemp(), name)
    subprocess.run(["git", "init", "-q", "-b", "develop", path], check=True)
    git(path, "commit", "-q", "--allow-empty", "-m", "init")
    if tag:
        git(path, "tag", tag)
        git(path, "commit", "-q", "--allow-empty", "-m", "later")
    return path


def run(*argv, answers=()):
    args = telos.build_parser().parse_args(argv)
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), mock.patch("builtins.input", side_effect=list(answers)):
        try:
            code = args.func(args)
        except SystemExit as exit:
            code = exit.code
    return code, out.getvalue(), err.getvalue()


class TestProjectCommand(InTempDir):
    def test_add_saves_entry(self):
        remote = make_remote("lib.git")
        self.assertEqual(run("project", "add", remote)[0], 0)
        self.assertTrue(os.path.isdir("lib/.git"))
        entry = common.Telos().projects["lib"]
        self.assertEqual((entry["repo"], entry["mode"]), (remote, "rw"))

    def test_name_clash_prompts_for_another(self):
        remote = make_remote("lib")
        run("project", "add", remote)
        run("project", "add", remote, answers=["lib2"])
        self.assertIn("lib2", common.Telos().projects)
        self.assertTrue(os.path.isdir("lib2/.git"))

    def test_name_flag_skips_prompt(self):
        remote = make_remote("src")
        self.assertEqual(run("project", "add", remote, "--name", "webcore")[0], 0)
        self.assertTrue(os.path.isdir("webcore/.git"))
        self.assertIn("webcore", common.Telos().projects)

    def test_taken_name_flag_exits_1(self):
        run("project", "add", make_remote("lib"))
        other = make_remote("other")
        code, _, err = run("project", "add", other, "--name", "lib")
        self.assertEqual(code, 1)
        self.assertIn("error: project name lib is taken", err)
        self.assertIn(f"fix: telos project add {other} --name <other-name>", err)
        self.assertFalse(os.path.exists("other"))

    def test_ro_is_pinned_to_a_tag(self):
        remote = make_remote("lib", tag="v1")
        run("project", "add", remote, "v1", "--ro")
        self.assertEqual(common.Telos().projects["lib"]["mode"], "ro")
        self.assertEqual(git("lib", "describe", "--tags").strip(), "v1")

    def test_list(self):
        remote = make_remote("lib")
        run("project", "add", remote)
        self.assertIn(f"lib  {remote}  develop  rw", run("project")[1])

    def test_remove_refused_while_a_task_targets_it(self):
        run("project", "add", make_remote("lib"))
        task = make_task("todo", "t")
        (task / "project.md").write_text("lib\n")
        code, _, err = run("project", "remove", "lib", answers=["y"])
        self.assertEqual(code, 1)
        self.assertIn("error: lib is targeted by: t", err)
        self.assertIn("fix: telos drop t", err)
        self.assertTrue(os.path.isdir("lib"))

    def test_remove(self):
        run("project", "add", make_remote("lib"))
        self.assertEqual(run("project", "remove", "lib", answers=["y"])[0], 0)
        self.assertFalse(os.path.exists("lib"))
        self.assertNotIn("lib", common.Telos().projects)

    def test_remove_refuses_src(self):
        code, _, err = run("project", "remove", "src")
        self.assertEqual(code, 1)
        self.assertIn("error: `src` is not a removable project", err)
        self.assertIn("fix:", err)

    def test_empty_name_answer_is_asked_again(self):
        make_src()
        run("project", "add", make_remote("lib"))
        run("project", "add", make_remote("lib"), answers=["", "other"])
        self.assertIn("other", common.Telos().projects)
        self.assertNotIn("", common.Telos().projects)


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
        self.assertEqual(common.features_dir(common.Telos(), "src"), "spec/features")
