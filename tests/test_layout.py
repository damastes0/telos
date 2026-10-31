import unittest
from pathlib import Path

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
