import os
import subprocess
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

from telos_loader import telos, InTempDir, git, make_src, make_task


def make_repo(name):
    """A repo `name` with a `develop` branch, next to src."""
    subprocess.run(["git", "init", "-q", "-b", "develop", name], check=True)
    git(name, "commit", "-q", "--allow-empty", "-m", "init")


class TestProjectTarget(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        make_repo("lib")
        make_repo("docs")
        projects = {
            "lib": {"repo": "", "branch": "develop", "mode": "rw"},
            "docs": {"repo": "", "branch": "develop", "mode": "ro"},
        }
        Path(".telos.yaml").write_text(yaml.safe_dump({"project": projects}))
        telos.Telos().update()

    def make_task(self, board, slug, project=None):
        path = make_task(board, slug)
        if project:
            (path / telos.PROJECT_FILE).write_text(f"{project}\n")
        return telos.Task(str(path))

    def run_task(self, task, board="todo"):
        t = telos.Telos()
        board = getattr(t.board, board)
        with redirect_stdout(StringIO()), mock.patch.object(telos.Telos, "run_skill"):
            return telos.run_task(t, board, board.task(task.name), interactive=False)

    def test_missing_project_is_src(self):
        self.assertEqual(self.make_task("todo", "a").project, "src")

    def test_project_file_names_the_project(self):
        self.assertEqual(self.make_task("todo", "a", "lib").project, "lib")

    def test_ro_target_is_refused_without_clone(self):
        task = self.make_task("todo", "a", "docs")
        self.assertFalse(self.run_task(task))
        self.assertFalse(Path("board/todo/a/src").exists())

    def test_unknown_target_is_refused(self):
        task = self.make_task("todo", "a", "nope")
        self.assertIn("unknown", telos.check_target(telos.Telos(), task, "run"))

    def test_run_clones_from_the_project(self):
        task = self.make_task("todo", "a", "lib")
        self.run_task(task)
        clone = Path("board/inprogress/a/src")
        self.assertEqual(os.path.basename(git(clone, "remote", "get-url", "origin").strip()), "lib")
        self.assertEqual(git(clone, "branch", "--show-current").strip(), "a")

    def test_done_and_accept_merge_into_the_project(self):
        task = self.make_task("todo", "a", "lib")
        self.run_task(task)
        clone = Path("board/inprogress/a/src")
        Path(clone, "f.txt").write_text("x")
        git(clone, "add", "f.txt")
        git(clone, "commit", "-q", "-m", "work")
        os.makedirs("board/done", exist_ok=True)
        os.rename("board/inprogress/a", "board/done/a")
        src_head = git("src", "rev-parse", "HEAD")

        with redirect_stdout(StringIO()), mock.patch.object(telos, "compact_task", return_value=True):
            self.assertEqual(telos.cmd_done(SimpleNamespace(task="a")), 0)
            self.assertEqual(telos.cmd_accept(SimpleNamespace()), 0)

        self.assertEqual(git("lib", "show", "develop:f.txt"), "x")
        self.assertEqual(git("src", "rev-parse", "HEAD"), src_head)

    def test_add_refuses_ro_target(self):
        self.make_task("backlog", "a", "docs")
        out = StringIO()
        with redirect_stdout(out), mock.patch.object(telos.Telos, "run_skill") as skill:
            code = telos.cmd_add(SimpleNamespace(slug=["a"]))
        self.assertEqual(code, 1)
        self.assertIn("read-only", out.getvalue())
        skill.assert_not_called()

    def test_add_description_refuses_ro_target(self):
        self.make_task("backlog", "a", "docs")
        out = StringIO()
        with redirect_stdout(out), mock.patch.object(
            telos, "chain_to_plan", return_value=["a"]
        ), mock.patch.object(telos.Telos, "run_skill") as skill:
            code = telos.add_from_description(telos.Telos(), "words")
        self.assertEqual(code, 1)
        self.assertIn("read-only", out.getvalue())
        skill.assert_not_called()

    def test_done_refuses_ro_target(self):
        self.make_task("done", "a", "docs")
        out = StringIO()
        with redirect_stdout(out):
            code = telos.cmd_done(SimpleNamespace(task="a"))
        self.assertEqual(code, 1)
        self.assertIn("read-only", out.getvalue())

    def test_plan_refuses_ro_subtask(self):
        os.makedirs("board/propose/p")
        Path("board/propose/p/description.md").write_text("# p\n")
        self.make_task("backlog", "a", "docs")
        out = StringIO()
        with redirect_stdout(out), mock.patch.object(
            telos.Telos, "run_skill", return_value=0
        ):
            code = telos.cmd_plan(SimpleNamespace(slug=["p"]))
        self.assertEqual(code, 1)
        self.assertIn("cannot plan a: project docs is read-only", out.getvalue())


class TestProjectsRendered(InTempDir):
    def render(self, config):
        make_src()
        Path(".telos.yaml").write_text(yaml.safe_dump(config))
        telos.Telos().update()
        return [
            Path("spec/telos.md").read_text(),
            Path(".claude/skills/telos-plan/SKILL.md").read_text(),
        ]

    def test_projects_and_modes_listed(self):
        lib = dict(repo="", branch="develop", mode="rw")
        docs = dict(repo="", branch="develop", mode="ro")
        for text in self.render(dict(project=dict(lib=lib, docs=docs))):
            self.assertIn("lib", text)
            self.assertIn("docs", text)
            self.assertIn("read-only", text)

    def test_layout_table_is_unbroken(self):
        lib = dict(repo="", branch="develop", mode="rw")
        spec = self.render(dict(project=dict(lib=lib)))[0]
        self.assertNotIn("|\n\n|", spec)

    def test_legacy_src_listed(self):
        for text in self.render({}):
            self.assertIn("`src", text)
