import shutil
import unittest
from types import SimpleNamespace
from unittest import mock

from telos.cli import common


class TestAgents(unittest.TestCase):
    def test_choose_agents_branches(self):
        assert common.choose_agents([]) == ([], None)
        assert common.choose_agents(["claude"]) == (["claude"], "claude")
        both = ["claude", "copilot"]
        with mock.patch("builtins.input", side_effect=["copilot", ""]):
            assert common.choose_agents(both) == (["copilot"], "copilot")
        with mock.patch("builtins.input", side_effect=["", "copilot"]):
            assert common.choose_agents(both) == (both, "copilot")
        with mock.patch("builtins.input", side_effect=["", "bogus"]):
            assert common.choose_agents(both) == (both, "claude")

    def test_detect_agents_uses_registry_and_path(self):
        found = lambda cli: "/bin/copilot" if cli == "copilot" else None
        with mock.patch.object(shutil, "which", found):
            assert common.detect_agents() == ["copilot"]


class TestNextHint(unittest.TestCase):
    def test_skill_command_names_chat_skill(self):
        assert common.next_hint("plan", "x") == "next: telos plan x  (or /telos-plan x in chat)"

    def test_command_without_skill_has_no_suffix(self):
        assert common.next_hint("merge", "x") == "next: telos merge x"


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
        self.assertIsNone(common.start_branch(fake_telos, task))

    def test_no_dependency_branch_uses_configured_branch(self):
        fake_telos, task = make(done={"A", "B"}, branches=set(), deps=["A", "B"])
        self.assertEqual(common.start_branch(fake_telos, task), "develop")

    def test_one_dependency_branch_is_used(self):
        fake_telos, task = make(done={"A", "B"}, branches={"B"}, deps=["A", "B"])
        self.assertEqual(common.start_branch(fake_telos, task), "B")

    def test_two_dependency_branches_wait(self):
        fake_telos, task = make(done={"A", "B"}, branches={"A", "B"}, deps=["A", "B"])
        self.assertIsNone(common.start_branch(fake_telos, task))

    def test_cross_project_dependency_in_done_waits(self):
        fake_telos, task = make(
            done={"A"}, branches=set(), deps=["A"], projects={"A": "lib"}
        )
        self.assertIsNone(common.start_branch(fake_telos, task))

    def test_cross_project_dependency_archived_is_met(self):
        fake_telos, task = make(done=set(), branches=set(), deps=[])
        self.assertEqual(common.start_branch(fake_telos, task), "develop")

    def test_waiting_reason(self):
        fake_telos, task = make(done=set(), branches=set(), deps=["dep"])
        self.assertEqual(
            common.waiting_reason(fake_telos, task), "waiting for its dependencies"
        )

        fake_telos, task = make(
            done={"dep"}, branches=set(), deps=["dep"], projects={"dep": "lib"}
        )
        self.assertEqual(
            common.waiting_reason(fake_telos, task),
            "waiting for dep (project lib) to be archived",
        )

    def test_waiting_reason_two_unmerged_branches(self):
        fake_telos, task = make(
            done={"A", "B"}, branches={"A", "B"}, deps=["A", "B"]
        )
        self.assertIn("A, B are unmerged", common.waiting_reason(fake_telos, task))
