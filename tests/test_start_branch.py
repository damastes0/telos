import unittest
from types import SimpleNamespace

from telos_loader import telos


def make(done, branches, deps):
    """A fake telos exposing only what start_branch touches, plus a task."""
    fake_telos = SimpleNamespace(
        board=SimpleNamespace(done=SimpleNamespace(task=lambda slug: slug in done)),
        repo=lambda name: SimpleNamespace(has_branch=lambda b: b in branches),
        base_branch=lambda project: "develop",
    )
    task = SimpleNamespace(dependencies=deps, project="src")
    return fake_telos, task


class TestStartBranch(unittest.TestCase):
    def test_dependency_not_done_waits(self):
        fake_telos, task = make(done={"A"}, branches=set(), deps=["A", "B"])
        self.assertIsNone(telos.start_branch(fake_telos, task))

    def test_no_dependency_branch_uses_configured_branch(self):
        fake_telos, task = make(done={"A", "B"}, branches=set(), deps=["A", "B"])
        self.assertEqual(telos.start_branch(fake_telos, task), "develop")

    def test_one_dependency_branch_is_used(self):
        fake_telos, task = make(done={"A", "B"}, branches={"B"}, deps=["A", "B"])
        self.assertEqual(telos.start_branch(fake_telos, task), "B")

    def test_two_dependency_branches_wait(self):
        fake_telos, task = make(done={"A", "B"}, branches={"A", "B"}, deps=["A", "B"])
        self.assertIsNone(telos.start_branch(fake_telos, task))


if __name__ == "__main__":
    unittest.main()
