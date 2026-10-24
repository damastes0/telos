import io
import os
import subprocess
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from telos_loader import load_yaml, telos, InTempDir, make_src, make_task, git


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


class TestProjectConfig(InTempDir):
    def test_legacy_src_is_the_src_project(self):
        Path(".telos.yaml").write_text("src: {repo: git@x:a.git, branch: main}\n")
        projects = telos.Telos().projects
        self.assertEqual(projects["src"], {"repo": "git@x:a.git", "branch": "main", "mode": "rw"})

    def test_project_map_defaults_to_rw(self):
        Path(".telos.yaml").write_text("project:\n  src: {repo: a, branch: main}\n  lib: {repo: b}\n")
        t = telos.Telos()
        self.assertEqual(t.projects["lib"], {"repo": "b", "branch": "develop", "mode": "rw"})
        self.assertEqual(t.config["src"]["branch"], "main")

    def test_save_writes_project_only(self):
        Path(".telos.yaml").write_text("src: {repo: a, branch: main}\n")
        telos.Telos().save()
        saved = load_yaml(Path(".telos.yaml").read_text())
        self.assertNotIn("src", saved)
        self.assertEqual(saved["project"]["src"]["branch"], "main")

    def test_bad_mode_exits(self):
        Path(".telos.yaml").write_text("project:\n  src: {mode: rx}\n")
        self.assert_error(telos.Telos, "project src: mode 'rx'", "project.src.mode")


class TestProjectCommand(InTempDir):
    def test_add_saves_entry(self):
        remote = make_remote("lib.git")
        self.assertEqual(run("project", "add", remote)[0], 0)
        self.assertTrue(os.path.isdir("lib/.git"))
        entry = telos.Telos().projects["lib"]
        self.assertEqual((entry["repo"], entry["mode"]), (remote, "rw"))

    def test_name_clash_prompts_for_another(self):
        remote = make_remote("lib")
        run("project", "add", remote)
        run("project", "add", remote, answers=["lib2"])
        self.assertIn("lib2", telos.Telos().projects)
        self.assertTrue(os.path.isdir("lib2/.git"))

    def test_name_flag_skips_prompt(self):
        remote = make_remote("src")
        self.assertEqual(run("project", "add", remote, "--name", "webcore")[0], 0)
        self.assertTrue(os.path.isdir("webcore/.git"))
        self.assertIn("webcore", telos.Telos().projects)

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
        self.assertEqual(telos.Telos().projects["lib"]["mode"], "ro")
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
        self.assertNotIn("lib", telos.Telos().projects)

    def test_remove_refuses_src(self):
        code, _, err = run("project", "remove", "src")
        self.assertEqual(code, 1)
        self.assertIn("error: `src` is not a removable project", err)
        self.assertIn("fix:", err)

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
                Path("board/archive", name, telos.COMPACT_PENDING_MARKER).touch()
        self.assertIn("archived     3 (2 pending compaction)", run("status")[1])
        Path("board/archive/a", telos.COMPACT_PENDING_MARKER).unlink()
        Path("board/archive/c", telos.COMPACT_PENDING_MARKER).unlink()
        self.assertIn("archived     3\n", run("status")[1])

    def test_src_merge_does_not_hide_another_projects_changes(self):
        make_src()
        run("project", "add", make_remote("lib"))
        Path("lib/dirty.txt").write_text("x")
        merging = mock.Mock()
        merging.name = "some_task"
        with mock.patch.object(telos, "merging_task", return_value=merging):
            steps = telos.settle_steps(telos.Telos(), "lib")
        self.assertEqual(len(steps), 1)
        self.assertIn("uncommitted changes", steps[0])
        self.assertNotIn("being merged", steps[0])

    def test_empty_name_answer_is_asked_again(self):
        make_src()
        run("project", "add", make_remote("lib"))
        run("project", "add", make_remote("lib"), answers=["", "other"])
        self.assertIn("other", telos.Telos().projects)
        self.assertNotIn("", telos.Telos().projects)
