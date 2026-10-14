import unittest
from types import SimpleNamespace

from telos_loader import telos


def make(done, branches, deps, projects=None):
    """A fake telos exposing only what start_branch touches, plus a task."""
    projects = projects or {}

    def dep(slug):
        if slug in done:
            return SimpleNamespace(project=projects.get(slug, "src"))

    fake_telos = SimpleNamespace(
        board=SimpleNamespace(done=SimpleNamespace(task=lambda slug: dep(slug))),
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

    def test_cross_project_dependency_in_done_waits(self):
        fake_telos, task = make(
            done={"A"}, branches=set(), deps=["A"], projects={"A": "lib"}
        )
        self.assertIsNone(telos.start_branch(fake_telos, task))

    def test_cross_project_dependency_archived_is_met(self):
        fake_telos, task = make(done=set(), branches=set(), deps=[])
        self.assertEqual(telos.start_branch(fake_telos, task), "develop")


if __name__ == "__main__":
    unittest.main()
