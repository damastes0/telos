import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir, make_src, make_task
from telos.cli import accept
from telos.vcs import Vcs


def failing_git(repo, *args, **kwargs):
    repo.failure = "fatal: unresolved conflicts"
    return SimpleNamespace(returncode=1, stdout="")


class TestAccept(InTempDir):
    def test_accept_prints_git_error_on_commit_failure(self):
        with mock.patch.object(accept, "merging_task", return_value=SimpleNamespace(project="main")):
            with mock.patch.object(Vcs, "git", autospec=True, side_effect=failing_git):
                err = self.assert_error(
                    lambda: accept.cmd_accept(SimpleNamespace(slug=None)),
                    "commit failed",
                    "telos accept",
                )
        assert "why: fatal: unresolved conflicts" in err

        # without a merge in progress and without a manual task there is nothing to accept
        with mock.patch.object(accept, "merging_task", return_value=None):
            self.assert_error(
                lambda: accept.cmd_accept(SimpleNamespace(slug=None)),
                "no task is being merged",
                "telos merge <task>",
            )

    def test_without_slug_picks_a_manual_task(self):
        make_src()
        make_task("manual", "A")
        with (
            mock.patch.object(accept, "choose_task", return_value="A") as menu,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            assert accept.cmd_accept(SimpleNamespace(slug=None)) == 0
        assert menu.called
        assert not Path("board/manual/A").exists()

    def test_without_slug_and_none_picked_changes_nothing(self):
        make_src()
        make_task("manual", "A")
        with mock.patch.object(accept, "choose_task", return_value=None):
            assert accept.cmd_accept(SimpleNamespace(slug=None)) == 0
        assert Path("board/manual/A").is_dir()

    def test_merge_in_progress_wins_over_manual_tasks(self):
        make_task("manual", "A")
        merging = SimpleNamespace(project="main")
        with (
            mock.patch.object(accept, "merging_task", return_value=merging),
            mock.patch.object(accept, "choose_task") as menu,
            mock.patch.object(Vcs, "git", autospec=True, side_effect=failing_git),
        ):
            # the merge path is taken: it is the one that commits
            self.assert_error(
                lambda: accept.cmd_accept(SimpleNamespace(slug=None)),
                "commit failed",
                "telos accept",
            )
        assert not menu.called
        assert Path("board/manual/A").is_dir()
