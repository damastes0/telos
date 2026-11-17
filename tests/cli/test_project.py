import io
import os
import subprocess
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import dump_yaml, telos, InTempDir, InTelosDir, git, make_src, make_task
from telos.board import PROJECT_FILE, Task
from telos.cli import accept, common, merge, plan, ready
from telos.cli import run as run_cmd
from telos.config import PROJECTS_PATH
from telos.telos import Telos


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
        self.assertTrue(os.path.isdir("projects/lib/.git"))
        entry = Telos().projects["lib"]
        self.assertEqual((entry["repo"], entry["mode"]), (remote, "rw"))

    def test_name_clash_prompts_for_another(self):
        remote = make_remote("lib")
        run("project", "add", remote)
        run("project", "add", remote, answers=["lib2"])
        self.assertIn("lib2", Telos().projects)
        self.assertTrue(os.path.isdir("projects/lib2/.git"))

    def test_name_flag_skips_prompt(self):
        remote = make_remote("src")
        self.assertEqual(run("project", "add", remote, "--name", "webcore")[0], 0)
        self.assertTrue(os.path.isdir("projects/webcore/.git"))
        self.assertIn("webcore", Telos().projects)

    def test_taken_name_flag_exits_1(self):
        run("project", "add", make_remote("lib"))
        other = make_remote("other")
        code, _, err = run("project", "add", other, "--name", "lib")
        self.assertEqual(code, 1)
        self.assertIn("error: project name lib is taken", err)
        self.assertIn(f"fix: telos project add {other} --name <other-name>", err)
        self.assertFalse(os.path.exists("projects/other"))

    def test_ro_is_pinned_to_a_tag(self):
        remote = make_remote("lib", tag="v1")
        run("project", "add", remote, "v1", "--ro")
        self.assertEqual(Telos().projects["lib"]["mode"], "ro")
        self.assertEqual(git("projects/lib", "describe", "--tags").strip(), "v1")

    def test_list(self):
        remote = make_remote("lib")
        run("project", "add", remote)
        self.assertIn(f"lib  {remote}  develop  rw", run("project")[1])

    def test_remove_refused_while_a_task_targets_it(self):
        run("project", "add", make_remote("lib"))
        task = make_task("ready", "t")
        (task / "project.md").write_text("lib\n")
        code, _, err = run("project", "remove", "lib", answers=["y"])
        self.assertEqual(code, 1)
        self.assertIn("error: lib is targeted by: t", err)
        self.assertIn("fix: telos drop t", err)
        self.assertTrue(os.path.isdir("projects/lib"))

    def test_remove_refused_while_a_parked_task_targets_it(self):
        run("project", "add", make_remote("lib"))
        task = make_task("parked", "t")
        (task / "project.md").write_text("lib\n")
        code, _, err = run("project", "remove", "lib", answers=["y"])
        self.assertEqual(code, 1)
        self.assertIn("error: lib is targeted by: t", err)
        self.assertTrue(os.path.isdir("projects/lib"))

    def test_remove(self):
        run("project", "add", make_remote("lib"))
        self.assertEqual(run("project", "remove", "lib", answers=["y"])[0], 0)
        self.assertFalse(os.path.exists("projects/lib"))
        self.assertNotIn("lib", Telos().projects)

    def test_add_sees_an_old_path_clone_as_taken(self):
        os.mkdir("lib")
        code, _, err = run("project", "add", make_remote("lib"), "--name", "lib")
        self.assertEqual(code, 1)
        self.assertIn("error: project name lib is taken", err)

    def test_remove_deletes_an_old_path_clone(self):
        run("project", "add", make_remote("lib"))
        os.rename("projects/lib", "lib")
        self.assertEqual(run("project", "remove", "lib", answers=["y"])[0], 0)
        self.assertFalse(os.path.exists("lib"))

    def test_remove_prompt_names_the_clone_path(self):
        run("project", "add", make_remote("lib"))
        with mock.patch("telos.cli.project.ask_yes", return_value=False) as ask:
            run("project", "remove", "lib")
        self.assertIn("delete projects/lib/?", ask.call_args.args[0])

    def test_remove_refuses_main(self):
        code, _, err = run("project", "remove", "main")
        self.assertEqual(code, 1)
        self.assertIn("error: `main` is not a removable project", err)
        self.assertIn("fix:", err)

    def test_empty_name_answer_is_asked_again(self):
        make_src()
        run("project", "add", make_remote("lib"))
        run("project", "add", make_remote("lib"), answers=["", "other"])
        self.assertIn("other", Telos().projects)
        self.assertNotIn("", Telos().projects)


class TestProjectFeatures(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Path("spec/features").mkdir(parents=True)
        Path("spec/features/a.md").write_text("# a\n")

    def test_first_rw_add_moves_features(self):
        run("project", "add", make_remote("lib"))
        self.assertFalse(Path("spec/features").exists())
        self.assertTrue(Path("spec/main/features/a.md").is_file())

    def test_ro_add_and_second_rw_add_do_not_move(self):
        run("project", "add", "--ro", make_remote("docs"))
        self.assertTrue(Path("spec/features/a.md").is_file())
        run("project", "add", make_remote("lib"))
        Path("spec/main/features/b.md").write_text("# b\n")
        run("project", "add", make_remote("other"))
        self.assertEqual(sorted(os.listdir("spec/main/features")), ["a.md", "b.md"])
        self.assertFalse(Path("spec/features").exists())

    def test_main_only_keeps_features(self):
        self.assertEqual(common.features_dir(Telos(), "main"), "spec/features")

    def test_split_survives_project_removal(self):
        run("project", "add", make_remote("lib"))
        run("project", "remove", "lib", answers=["y"])
        self.assertEqual(common.features_dir(Telos(), "main"), "spec/main/features")


def make_repo(name):
    """A project clone `projects/<name>` with a `develop` branch, next to src."""
    path = os.path.join("projects", name)
    subprocess.run(["git", "init", "-q", "-b", "develop", path], check=True)
    git(path, "commit", "-q", "--allow-empty", "-m", "init")


class TestProjectTarget(InTelosDir):
    def setUp(self):
        super().setUp()
        make_src()
        make_repo("lib")
        make_repo("docs")
        projects = {
            "lib": {"repo": "", "branch": "develop", "mode": "rw"},
            "docs": {"repo": "", "branch": "develop", "mode": "ro"},
        }
        Path(PROJECTS_PATH).write_text(dump_yaml(projects))
        Telos().update()

    def make_task(self, board, slug, project=None):
        path = make_task(board, slug)
        if project:
            (path / PROJECT_FILE).write_text(f"{project}\n")
        return Task(str(path))

    def run_task(self, task, board="ready"):
        t = Telos()
        board = getattr(t.board, board)
        with redirect_stdout(StringIO()), mock.patch.object(Telos, "run_skill"):
            return run_cmd.run_task(t, board, board.task(task.name))

    def test_missing_project_is_main(self):
        self.assertEqual(self.make_task("ready", "a").project, "main")

    def test_legacy_src_project_file_reads_as_main(self):
        self.assertEqual(self.make_task("ready", "a", "src").project, "main")

    def test_project_file_names_the_project(self):
        self.assertEqual(self.make_task("ready", "a", "lib").project, "lib")

    def test_ro_target_is_refused_without_clone(self):
        task = self.make_task("ready", "a", "docs")
        self.assertFalse(self.run_task(task))
        self.assertFalse(Path("board/ready/a/src").exists())

    def test_unknown_target_is_refused(self):
        task = self.make_task("ready", "a", "nope")
        what, fix = common.check_target(Telos(), task, "run")
        self.assertIn("unknown", what)
        self.assertEqual(fix, "edit board/ready/a/project.md")

    def test_run_clones_from_the_project(self):
        task = self.make_task("ready", "a", "lib")
        self.run_task(task)
        clone = Path("board/inprogress/a/src")
        self.assertEqual(os.path.basename(git(clone, "remote", "get-url", "origin").strip()), "lib")
        self.assertEqual(git(clone, "branch", "--show-current").strip(), "a")

    def test_done_and_accept_merge_into_the_project(self):
        task = self.make_task("ready", "a", "lib")
        self.run_task(task)
        clone = Path("board/inprogress/a/src")
        Path(clone, "f.txt").write_text("x")
        git(clone, "add", "f.txt")
        git(clone, "commit", "-q", "-m", "work")
        os.makedirs("board/done", exist_ok=True)
        os.rename("board/inprogress/a", "board/done/a")
        main_head = git("projects/main", "rev-parse", "HEAD")

        with redirect_stdout(StringIO()), mock.patch.object(common, "compact_task", return_value=True):
            self.assertEqual(merge.cmd_merge(SimpleNamespace(task="a")), 0)
            self.assertEqual(accept.cmd_accept(SimpleNamespace(slug=None)), 0)

        self.assertEqual(git("projects/lib", "show", "develop:f.txt"), "x")
        self.assertEqual(git("projects/main", "rev-parse", "HEAD"), main_head)

    def test_add_refuses_ro_target(self):
        self.make_task("backlog", "a", "docs")
        with mock.patch.object(Telos, "run_skill") as skill:
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["a"])),
                "cannot ready a: project docs is read-only",
                "edit board/backlog/a/project.md",
            )
        skill.assert_not_called()

    def test_done_refuses_ro_target(self):
        self.make_task("done", "a", "docs")
        self.assert_error(
            lambda: merge.cmd_merge(SimpleNamespace(task="a")),
            "cannot finish a: project docs is read-only",
            "edit board/done/a/project.md",
        )

    def test_plan_refuses_ro_subtask(self):
        os.makedirs("board/propose/p")
        Path("board/propose/p/description.md").write_text("# p\n")
        self.make_task("backlog", "a", "docs")
        err = StringIO()
        with redirect_stderr(err), mock.patch.object(
            Telos, "run_skill", return_value=0
        ):
            code = plan.cmd_plan(SimpleNamespace(slug=["p"]))
        self.assertEqual(code, 1)
        self.assertIn("error: cannot plan a: project docs is read-only", err.getvalue())
        self.assertIn("fix: edit board/backlog/a/project.md", err.getvalue())


class TestProjectsRendered(InTelosDir):
    def render(self, config):
        make_src()
        Path(PROJECTS_PATH).write_text(dump_yaml(config.get("project", {})))
        Telos().update()
        return [
            Path("spec/telos.md").read_text(),
            Path(".claude/skills/telos-plan/SKILL.md").read_text(),
        ]

    def test_skills_and_spec_stay_generic(self):
        rw = dict(repo="", branch="develop", mode="rw")
        ro = dict(repo="", branch="develop", mode="ro")
        for text in self.render(dict(project=dict(mylib=rw, refdocs=ro))):
            self.assertIn("telos project", text)
            self.assertIn("read-only", text)
            self.assertNotIn("mylib", text)
            self.assertNotIn("refdocs", text)

    def test_layout_table_is_unbroken(self):
        spec = self.render({})[0]
        self.assertNotIn("|\n\n|", spec)
