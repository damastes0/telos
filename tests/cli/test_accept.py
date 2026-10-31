from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir
from telos.cli import accept
from telos.vcs import Vcs


class TestAccept(InTempDir):
    def test_accept_prints_git_error_on_commit_failure(self):
        def failing_git(repo, *args, **kwargs):
            repo.failure = "fatal: unresolved conflicts"
            return SimpleNamespace(returncode=1)

        with mock.patch.object(accept, "merging_task", return_value=SimpleNamespace(project="src")):
            with mock.patch.object(Vcs, "git", autospec=True, side_effect=failing_git):
                err = self.assert_error(
                    lambda: accept.cmd_accept(SimpleNamespace(slug=None)),
                    "commit failed",
                    "telos accept",
                )
        assert "why: fatal: unresolved conflicts" in err

        # without a merge in progress there is nothing to accept
        with mock.patch.object(accept, "merging_task", return_value=None):
            self.assert_error(
                lambda: accept.cmd_accept(SimpleNamespace(slug=None)),
                "no task is being merged",
                "telos merge <task>",
            )
