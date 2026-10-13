import contextlib
import io
import unittest

from telos_loader import telos


class TestTree(unittest.TestCase):
    def test_tree_leaf_dependency(self):
        for tree, expected in [
            ({"backlog": {"A": {"B": "backlog"}}}, "backlog\n    A\n        B\n"),
            ({"backlog": {"A": {"B": "done"}}}, "backlog\n    A\n        B [done]\n"),
            ({"backlog": {"A": {"B": "backlog"}, "B": {}, "C": {}}}, "backlog\n    A\n        B\n    C\n"),
        ]:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                telos.print_dependency_tree(tree)
            assert out.getvalue() == expected, out.getvalue()
