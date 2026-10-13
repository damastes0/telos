"""Shared test helpers: load the extensionless CLI as a module, run tests in a temp dir."""

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

# Absolute path: tests chdir into temp dirs.
TELOS_PATH = Path(__file__).resolve().parent.parent / "src" / "cli" / "telos"

spec = importlib.util.spec_from_loader("telos", importlib.machinery.SourceFileLoader("telos", str(TELOS_PATH)))
telos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(telos)


class InTempDir(unittest.TestCase):
    """Run each test inside a fresh temporary directory."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)


def make_task(board, slug, type=None, priority=None, repo=None, dependencies=()):
    """Create board/<board>/<slug> with the metadata files given."""
    path = Path("board", board, slug)
    path.mkdir(parents=True)
    for filename, value in (
        (telos.TYPE_FILE, type),
        (telos.PRIORITY_FILE, priority),
        (telos.REPOSITORY_FILE, repo),
    ):
        if value is not None:
            (path / filename).write_text(f"{value}\n")
    if dependencies:
        (path / telos.DEPENDENCIES_FILE).write_text("".join(f"{d}\n" for d in dependencies))
    return path
