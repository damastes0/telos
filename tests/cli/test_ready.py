import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTelosDir, git, make_src, make_task, make_task_dir
from telos.cli import ready
from telos.config import PROJECTS_PATH
from telos.telos import Telos


class TestAdd(InTelosDir):
    def setUp(self):
        super().setUp()
        Telos().update()
        for slug in ("a", "b"):
            Path("board/backlog", slug).mkdir(parents=True)

    def ready(self, run_skill, answer=None, words=None, settle=()):
        """Run cmd_ready with `run_skill` faked; `answer` is the menu input."""
        with mock.patch.object(ready, "settle_steps", return_value=list(settle)), \
            mock.patch.object(Telos, "run_skill", run_skill), \
            mock.patch("builtins.input", return_value=answer), \
            contextlib.redirect_stdout(io.StringIO()):
            return ready.cmd_ready(SimpleNamespace(slug=words))

    def recorder(self, calls, result=0):
        """Fake run_skill: record (skill name, *slugs) and return `result`."""

        def fake_run_skill(self, name, *slugs, **kwargs):
            calls.append((name, *slugs))
            return result

        return fake_run_skill

    def ticked(self, calls, slugs):
        """Run cmd_ready with no slug and the menu returning `slugs`."""
        with mock.patch.object(ready, "multi_select_menu", return_value=slugs):
            return self.ready(self.recorder(calls))

    def test_one_tick_runs_single_task(self):
        calls = []
        assert self.ticked(calls, ["b"]) == 0
        assert calls == [("telos-ready", "b")]

    def test_two_ticks_run_one_session(self):
        calls = []
        assert self.ticked(calls, ["a", "b"]) == 0
        assert calls == [("telos-ready", "a", "b")]

    def test_none_ticked_runs_nothing(self):
        calls = []
        assert self.ticked(calls, []) == 0
        assert calls == []

    def test_menu_offers_backlog_tasks_only(self):
        seen = []

        def fake_menu(options, prompt, labels, all_label):
            seen.extend(options)
            seen.append(all_label)
            return []

        with mock.patch.object(ready, "multi_select_menu", fake_menu):
            assert self.ready(self.recorder([])) == 0
        assert seen == ["a", "b", "all tasks"]

    def test_menu_all_entry_runs_one_session(self):
        calls = []
        with mock.patch.object(ready, "multi_select_menu", return_value=["a", "b"]) as menu:
            assert self.ready(self.recorder(calls)) == 0
        assert menu.call_args.kwargs["all_label"] == "all tasks"
        assert calls == [("telos-ready", "a", "b")]

    def test_menu_all_entry_without_tty_runs_every_task(self):
        calls = []
        with mock.patch("telos.cli.menu.is_tty", return_value=False):
            assert self.ready(self.recorder(calls), answer="0") == 0
        assert calls == [("telos-ready", "a", "b")]

    def test_all_runs_one_session(self):
        calls = []
        assert self.ready(self.recorder(calls, 3), words=["all"]) == 3
        assert calls == [("telos-ready", "all")]

    def test_all_with_empty_backlog_runs_nothing(self):
        for slug in ("a", "b"):
            Path("board/backlog", slug).rmdir()
        calls = []
        assert self.ready(self.recorder(calls), words=["all"]) == 0
        assert calls == []

    def test_text_naming_no_task_fails(self):
        with mock.patch.object(ready, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill") as skill:
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["add", "caching"])),
                'no task "add caching" in board/backlog',
                'telos propose "add caching"',
            )
        skill.assert_not_called()

    def test_known_slug_runs_ready_only(self):
        calls = []
        assert self.ready(self.recorder(calls), words=["a"]) == 0
        assert calls == [("telos-ready", "a")]

    def test_near_miss_suggests_backlog_task(self):
        Path("board/backlog/caches").mkdir(parents=True)
        calls, out = [], io.StringIO()
        with mock.patch.object(ready, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(out):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["cache"])),
                "no backlog task cache",
                "telos ready caches",
            )
        assert calls == []

    def test_ambiguous_near_miss_refuses_unknown_word(self):
        Path("board/backlog/caches").mkdir(parents=True)
        Path("board/backlog/cache").mkdir(parents=True)
        calls = []
        with mock.patch.object(ready, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(io.StringIO()):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["CACHE"])),
                'no task "CACHE" in board/backlog',
                'telos propose "CACHE"',
            )
        assert calls == []

    def test_unknown_single_word_refused(self):
        calls = []
        with mock.patch.object(ready, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(io.StringIO()):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=["unknown_word"])),
                'no task "unknown_word" in board/backlog',
                'telos propose "unknown_word"',
            )
        assert calls == []

    def test_dirty_second_rw_project_refuses_ready(self):
        Path(PROJECTS_PATH).write_text(
            "main:\n  branch: develop\n  mode: rw\n  repo: ''\n"
            "other:\n  branch: develop\n  mode: rw\n  repo: other\n"
        )

        def settle(telos, name="main", **kwargs):
            return ["commit the changes in other/"] if name == "other" else []

        with mock.patch.object(ready, "settle_steps", side_effect=settle):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=[])),
                "cannot move a new task to ready",
                "other/",
            )

    def test_add_refused_by_settle_steps(self):
        with mock.patch.object(ready, "settle_steps", return_value=["commit src"]):
            self.assert_error(
                lambda: ready.cmd_ready(SimpleNamespace(slug=[])),
                "cannot move a new task to ready",
                "commit src",
            )


class TestManual(InTelosDir):
    def setUp(self):
        super().setUp()
        Telos().update()
        make_src()
        self.task = make_task("manual", "m")
        self.wip = Path("projects/main/wip.txt")
        self.wip.write_text("wip\n")
        self.calls = []
        self.out = io.StringIO()

    def ready(self, slug="m", result=0):
        def fake_run_skill(telos, name, *slugs, **kwargs):
            self.calls.append((name, *slugs))
            return result

        with mock.patch.object(Telos, "run_skill", fake_run_skill), \
            contextlib.redirect_stdout(self.out):
            return ready.cmd_ready(SimpleNamespace(slug=[slug]))

    def two_projects(self, name, mode):
        Path(PROJECTS_PATH).write_text(
            "main:\n  branch: develop\n  mode: rw\n  repo: ''\n"
            f"{name}:\n  branch: develop\n  mode: {mode}\n  repo: {name}\n"
        )

    def unmerged_branch(self, repo, branch):
        git(repo, "checkout", "-q", "-b", branch)
        git(repo, "commit", "-q", "--allow-empty", "-m", "work")
        git(repo, "checkout", "-q", "develop")

    def assert_refused(self, what, fix):
        self.assert_error(self.ready, what, fix)
        assert self.task.is_dir()
        assert not Path("board/backlog/m").exists()
        assert self.calls == []

    def test_dirty_manual_task_moves_to_backlog_and_runs_skill(self):
        assert self.ready(result=3) == 3
        assert self.calls == [("telos-ready", "m")]
        assert Path("board/backlog/m").is_dir()
        assert not self.task.exists()
        assert "m: manual -> backlog" in self.out.getvalue()
        assert self.wip.read_text() == "wip\n"
        assert git("projects/main", "status", "--porcelain") == "?? wip.txt\n"
        assert git("projects/main", "stash", "list") == ""

    def test_dirty_project_is_reported_as_left_alone(self):
        self.ready()
        lines = self.out.getvalue().splitlines()
        line = next(line for line in lines if "left alone" in line)
        assert "projects/main/" in line
        assert "commit, stash or discard them before telos merge" in line

    def test_clean_project_is_not_reported(self):
        self.wip.unlink()
        self.ready()
        assert "left alone" not in self.out.getvalue()

    def test_blocked_note_is_set_aside(self):
        (self.task / "blocked_0.md").write_text("old\n")
        (self.task / "blocked.md").write_text("new\n")
        self.ready()
        moved = Path("board/backlog/m")
        assert not (moved / "blocked.md").exists()
        assert (moved / "blocked_0.md").read_text() == "old\n"
        assert (moved / "blocked_1.md").read_text() == "new\n"

    def test_unmerged_branch_in_another_project_refuses(self):
        self.two_projects("other", "rw")
        make_src("projects/other")
        self.unmerged_branch("projects/other", "feat")
        self.assert_refused("cannot move a new task to ready", "branch feat")

    def test_unmerged_branch_in_own_project_refuses(self):
        self.unmerged_branch("projects/main", "feat")
        self.assert_refused("cannot move a new task to ready", "branch feat")

    def test_dirty_other_project_refuses(self):
        self.two_projects("other", "rw")
        make_src("projects/other")
        Path("projects/other/wip.txt").write_text("wip\n")
        self.assert_refused(
            "cannot move a new task to ready", "uncommitted changes in projects/other/"
        )

    def test_read_only_target_refuses(self):
        self.wip.unlink()
        self.two_projects("lib", "ro")
        (self.task / "project.md").write_text("lib\n")
        self.assert_refused(
            "cannot ready m: project lib is read-only", "edit board/manual/m/project.md"
        )

    def test_dirty_tree_still_refuses_a_backlog_task(self):
        make_task("backlog", "b")
        self.assert_error(
            lambda: self.ready("b"),
            "cannot move a new task to ready",
            "uncommitted changes in projects/main/",
        )
        assert self.calls == []
