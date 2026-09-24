import contextlib
import io
import unittest
from types import SimpleNamespace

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
                assert telos.print_dependency_tree(tree) == 0
            assert out.getvalue() == expected, out.getvalue()

    def test_plan_tree(self):
        def item(name, *deps):
            return SimpleNamespace(name="todo"), SimpleNamespace(name=name, dependencies=list(deps))

        # C waits on A and B, so it hangs under B, the one that runs last.
        plan = [item("A"), item("B", "done-task"), item("C", "A", "B")]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            telos.print_plan_tree(plan)
        assert out.getvalue() == (
            "1  todo:A\n"
            "2  todo:B\n"
            "3           todo:C\n"
        ), out.getvalue()
