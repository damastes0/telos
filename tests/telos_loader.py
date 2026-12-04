"""Shared test helpers: expose the CLI module as `telos`, run tests in a temp dir."""

import contextlib
import io
import os
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from telos import cli as telos
from telos.task import DEPENDENCIES_FILE, PRIORITY_FILE, TYPE_FILE
from telos.tools.yml import Yml


def load_yaml(text):
    return Yml.loads(text)


def dump_yaml(data):
    return Yml.dumps(data)


class InTempDir(unittest.TestCase):
    """Run each test inside a fresh temporary directory."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        # a real ~/.telos.yml must not leak into the tests
        environment = unittest.mock.patch.dict(
            os.environ,
            {
                "HOME": tmp.name,
                "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@t",
                "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@t",
            },
        )
        environment.start()
        self.addCleanup(environment.stop)

    def assert_error(self, call, what, fix):
        """`call()` exits 1 with an `error:` line holding `what` and a `fix:`
        line holding `fix` on stderr; returns the stderr."""
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as raised:
            call()
        assert raised.exception.code == 1
        lines = err.getvalue().splitlines()
        assert any(l.startswith("error:") and what in l for l in lines), err.getvalue()
        assert any(l.startswith("fix:") and fix in l for l in lines), err.getvalue()
        return err.getvalue()


class InTelosDir(InTempDir):
    """InTempDir with a `.telos/` dir, for tests that write its files by hand."""

    def setUp(self):
        super().setUp()
        os.mkdir(".telos")


PLANNED_BOARDS =("backlog", "ready", "inprogress", "review", "manual")


def make_task(board, slug, type=None, priority=None, dependencies=(), implementation=True):
    """Create board/<board>/<slug> with the metadata files given; a task
    on a planned board gets an implementation.md unless `implementation` is False."""
    path = Path("board", board, slug)
    path.mkdir(parents=True)
    if implementation and board in PLANNED_BOARDS:
        (path / "implementation.md").write_text("steps\n")
    for filename, value in (
        (TYPE_FILE, type),
        (PRIORITY_FILE, priority),
    ):
        if value is not None:
            (path / filename).write_text(f"{value}\n")
    if dependencies:
        (path / DEPENDENCIES_FILE).write_text("".join(f"{d}\n" for d in dependencies))
    return path


def git(path, *args):
    """Run git in `path` and return its stdout; raises when git fails."""
    return subprocess.run(["git", "-C", path, *args], check=True, capture_output=True, text=True).stdout


def make_src(path="projects/main"):
    """Create the `main` project, a git repo with a `develop` branch for tasks to clone."""
    env = dict(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    os.environ.update(env)
    subprocess.run(["git", "init", "-q", "-b", "develop", path], check=True)
    subprocess.run(["git", "-C", path, "commit", "-q", "--allow-empty", "-m", "init"], check=True)


def make_task_dir(path):
    """Create a task dir; a propose one gets the description a proposal has,
    one on a planned board its implementation.md."""
    Path(path).mkdir(parents=True)
    if Path(path).parent.name in PLANNED_BOARDS:
        Path(path, "implementation.md").write_text("steps\n")
    if Path(path).parent.name == "propose":
        Path(path, "description.md").write_text("description")
