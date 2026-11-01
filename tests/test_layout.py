import ast
import unittest
from pathlib import Path

from telos.cli import COMMAND_SECTIONS

TESTS = Path(__file__).parent
PACKAGE = TESTS.parent / "telos"
HELPERS = {"__init__.py", "fakes.py", "telos_loader.py", "test_layout.py"}

# Special case: cli/test_unknown_command.py tests __init__.py in cli/, which doesn't have a dedicated module file
EXTRA_TESTS = {Path("cli/test_unknown_command.py")}


def relative_files(root):
    return {p.relative_to(root) for p in root.rglob("*.py") if p.name not in HELPERS}


class TestLayout(unittest.TestCase):
    def test_every_module_has_its_test_and_back(self):
        expected = {m.with_name("test_" + m.name) for m in relative_files(PACKAGE)}
        tests = relative_files(TESTS)
        assert not expected - tests, f"modules without a test: {sorted(expected - tests)}"
        assert not tests - expected - EXTRA_TESTS, f"tests without a module: {sorted(tests - expected - EXTRA_TESTS)}"

    def test_subcommands_do_not_import_each_other(self):
        commands = {name for names in COMMAND_SECTIONS.values() for name in names}
        for name in sorted(commands):
            tree = ast.parse((PACKAGE / "cli" / f"{name}.py").read_text())
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom) or node.level != 1:
                    continue
                # `from .x import y` has module x; `from . import x` has module None
                imported = [node.module] if node.module else [a.name for a in node.names]
                for other in imported:
                    assert other not in commands, f"cli/{name}.py imports subcommand {other}"
