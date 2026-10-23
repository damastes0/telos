"""Shared test helpers: load the extensionless CLI as a module, run tests in a temp dir."""

import importlib.machinery
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from ruamel.yaml import YAML

# Absolute path: tests chdir into temp dirs.
TELOS_PATH = Path(__file__).resolve().parent.parent / "telos" / "cli" / "telos"

spec = importlib.util.spec_from_loader("telos", importlib.machinery.SourceFileLoader("telos", str(TELOS_PATH)))
telos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(telos)


def load_yaml(text):
    return YAML(typ="safe").load(text)


def dump_yaml(data):
    stream = io.StringIO()
    YAML(typ="safe").dump(data, stream)
    return stream.getvalue()


class InTempDir(unittest.TestCase):
    """Run each test inside a fresh temporary directory."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)


def make_task(board, slug, type=None, priority=None, dependencies=()):
    """Create board/<board>/<slug> with the metadata files given."""
    path = Path("board", board, slug)
    path.mkdir(parents=True)
    for filename, value in (
        (telos.TYPE_FILE, type),
        (telos.PRIORITY_FILE, priority),
    ):
        if value is not None:
            (path / filename).write_text(f"{value}\n")
    if dependencies:
        (path / telos.DEPENDENCIES_FILE).write_text("".join(f"{d}\n" for d in dependencies))
    return path


def git(path, *args):
    """Run git in `path` and return its stdout; raises when git fails."""
    return subprocess.run(["git", "-C", path, *args], check=True, capture_output=True, text=True).stdout


def make_src():
    """Create a `src` git repo with a `develop` branch for tasks to clone."""
    env = dict(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    os.environ.update(env)
    subprocess.run(["git", "init", "-q", "-b", "develop", "src"], check=True)
    subprocess.run(["git", "-C", "src", "commit", "-q", "--allow-empty", "-m", "init"], check=True)
