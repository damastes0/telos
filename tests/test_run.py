import contextlib
import io
import os
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir, git, make_src
from telos.vcs import Repo
from telos.cli.common import Telos, build_plan, say


class TestRun(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()
        Path("board/todo/example").mkdir(parents=True)
        self.args = SimpleNamespace(interactive=False, force=False, task=None)

    def run_with_agent(self, agent):
        calls = []

        def fake_run_skill(self, name, task, **kwargs):
            board = name.removeprefix("telos-")
            calls.append((board, task))
            agent(board, task)

        with mock.patch.object(Telos, "run_skill", fake_run_skill):
            result = telos.cmd_run(self.args)
        return result, calls

    def test_blocked_task_runs_once(self):
        # the agent writes no `next`: the task stays put
        result, calls = self.run_with_agent(lambda board, task: None)
        assert result == 1
        assert calls == [("inprogress", "example")]

    def test_review_ping_pong_is_capped(self):
        def bounce(board, task):
            target = "review" if board == "inprogress" else "inprogress"
            Path("board", board, task, "next").write_text(target)

        result, calls = self.run_with_agent(bounce)
        assert result == 1
        assert len(calls) == telos.MAX_TASK_RUNS

    def test_task_is_driven_to_done_before_the_next_starts(self):
        Path("board/todo/second").mkdir(parents=True)

        def advance(board, task):
            target = {"inprogress": "review", "review": "done"}[board]
            Path("board", board, task, "next").write_text(target)

        result, calls = self.run_with_agent(advance)
        assert result == 0
        tasks = [task for _, task in calls]
        assert tasks == [tasks[0]] * 2 + [tasks[2]] * 2, calls
        assert tasks[0] != tasks[2]

    def test_force_retries_blocked_task(self):
        blocked = Path("board/todo/blocked")
        blocked.mkdir(parents=True)
        (blocked / "blocked.md").write_text("# Blocked: stuck\n")
        self.args.force = True
        result, calls = self.run_with_agent(lambda board, task: None)
        assert any(task == "blocked" for _, task in calls), calls
        (task_dir,) = Path("board").glob("*/blocked")
        assert (task_dir / "blocked_0.md").exists()
        assert not (task_dir / "blocked.md").exists()

    def test_force_never_overwrites_an_addressed_note(self):
        task_dir = Path("board/todo/example")
        (task_dir / "blocked.md").write_text("new\n")
        # blocked_0.md was deleted: counting alone would pick blocked_1.md
        (task_dir / "blocked_1.md").write_text("old\n")
        self.args.force = True
        self.run_with_agent(lambda board, task: None)
        (task_dir,) = Path("board").glob("*/example")
        assert (task_dir / "blocked_1.md").read_text() == "old\n"
        assert (task_dir / "blocked_2.md").read_text() == "new\n"

    def test_two_unmerged_dependency_branches_say_merge_first(self):
        for name in ("A", "B"):
            Path("board/done", name).mkdir(parents=True)
            git("src", "branch", name)
        Path("board/todo/example/dependencies.md").write_text("A\nB\n")

        text = self.run_captured(lambda board, task: None)

        assert "A, B are unmerged" in text
        assert "`telos merge <task>`" in text
        assert "waiting for its dependencies" not in text

    def test_task_argument_runs_only_that_task(self):
        Path("board/todo/other").mkdir()
        self.args.task = "example"
        result, calls = self.run_with_agent(lambda board, task: None)
        assert [task for _, task in calls] == ["example"]
        assert Path("board/todo/other").exists()

    def test_task_argument_unknown_task(self):
        self.args.task = "missing"
        self.assert_error(
            lambda: self.run_with_agent(lambda board, task: None),
            "task missing is not in todo, inprogress or review",
            "telos status",
        )

    def test_task_argument_with_unfinished_dependency(self):
        Path("board/todo/dep").mkdir()
        Path("board/todo/example/dependencies.md").write_text("dep\n")
        self.args.task = "example"
        self.assert_error(
            lambda: self.run_with_agent(lambda board, task: None),
            "task example is waiting for: dep",
            "telos run dep",
        )

    def test_blocked_task_is_skipped(self):
        blocked = Path("board/todo/blocked")
        blocked.mkdir(parents=True)
        (blocked / "blocked.md").write_text("# Blocked: stuck\n")

        result, calls = self.run_with_agent(lambda board, task: None)

        assert result == 1
        assert [task for _, task in calls] == ["example"]
        assert (blocked / "blocked.md").exists()

    def test_summary_buckets(self):
        # example task: agent leaves it in place -> stopped
        Path("board/todo/example").rmdir()
        for name in ("done", "stopped", "blocked", "waiting"):
            Path(f"board/todo/{name}").mkdir(parents=True)
        Path("board/todo/blocked/blocked.md").write_text("# Blocked\n")
        Path("board/todo/waiting/dependencies.md").write_text(
            "stopped\n"
        )

        def agent(board, task):
            if task == "done":
                Path("board", board, task, "next").write_text("done")

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.run_with_agent(agent)

        lines = out.getvalue().splitlines()
        assert "summary:" in lines
        assert "  done:  done" in lines
        assert "  blocked:  blocked" in lines
        assert "  stopped:  stopped" in lines
        assert "  waiting:  waiting" in lines

    def run_captured(self, agent):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.run_with_agent(agent)
        return out.getvalue()

    def test_headers_and_result_lines(self):
        def agent(board, task):
            target = "review" if board == "inprogress" else "done"
            Path("board", board, task, "next").write_text(target)

        text = self.run_captured(agent)

        header_1 = text.index("implementing example (inprogress, run 1/6)")
        forward = text.index("example: inprogress -> review")
        header_2 = text.index("reviewing example (review, run 2/6)")
        assert header_1 < forward < header_2
        assert "\033[" not in text

    def test_send_back_prints_back_line(self):
        def agent(board, task):
            target = "review" if board == "inprogress" else "inprogress"
            Path("board", board, task, "next").write_text(target)

        text = self.run_captured(agent)

        assert "example: sent back to inprogress, see " in text

    def test_git_failure_blocks_only_that_task(self):
        Path("board/todo/other").mkdir(parents=True)
        real_refresh = Repo.refresh

        def refresh(repo, branch):
            if repo.path.endswith("example/src"):
                raise subprocess.CalledProcessError(
                    1, ["git", "fetch"], "", "fatal: boom"
                )
            return real_refresh(repo, branch)

        with mock.patch.object(Repo, "refresh", refresh):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                result, calls = self.run_with_agent(lambda board, task: None)

        assert result == 1
        assert calls == [("inprogress", "other")]
        blocked = Path("board/todo/example/blocked.md").read_text()
        assert "git fetch" in blocked
        assert "fatal: boom" in blocked
        assert "- **To unblock:**" in blocked
        assert "stopping example: git failed" in out.getvalue()

    def test_no_git_output_on_success(self):
        def agent(board, task):
            target = "review" if board == "inprogress" else "done"
            Path("board", board, task, "next").write_text(target)

        # subprocess output bypasses redirect_stdout: redirect the fds
        with tempfile.TemporaryFile("w+") as capture:
            saved = [os.dup(1), os.dup(2)]
            os.dup2(capture.fileno(), 1)
            os.dup2(capture.fileno(), 2)
            try:
                self.run_with_agent(agent)
            finally:
                os.dup2(saved[0], 1)
                os.dup2(saved[1], 2)
                for fd in saved:
                    os.close(fd)
            capture.seek(0)
            text = capture.read()

        assert "Cloning into" not in text
        assert "Switched to" not in text

    def test_say_colors_only_on_a_terminal(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with mock.patch.object(out, "isatty", return_value=True):
                with mock.patch.dict("os.environ", {"NO_COLOR": ""}):
                    say("stop", "boom")
                with mock.patch.dict("os.environ", {"NO_COLOR": "1"}):
                    say("stop", "plain")
        lines = out.getvalue().splitlines()
        assert lines == ["\033[31mboom\033[0m", "plain"]

    def test_dependent_waits_for_dependency_in_same_run(self):
        dependent = Path("board/todo/dependent")
        dependent.mkdir(parents=True)
        (dependent / "dependencies.md").write_text("example\n")

        def agent(board, task):
            # inprogress -> review -> done: the dependency needs two runs
            target = "review" if board == "inprogress" else "done"
            Path("board", board, task, "next").write_text(target)

        result, calls = self.run_with_agent(agent)

        assert result == 0
        assert [task for _, task in calls] == [
            "example",
            "example",
            "dependent",
            "dependent",
        ]

    def test_cross_project_dependency_waits_until_archived(self):
        Path("board/done/lib_dep").mkdir(parents=True)
        Path("board/done/lib_dep/project.md").write_text("lib\n")
        Path("board/todo/example/dependencies.md").write_text("lib_dep\n")

        plan = build_plan(Telos())
        assert [task.name for _, task in plan] == []

        # archiving removes the name from dependencies.md
        Path("board/todo/example/dependencies.md").write_text("")
        plan = build_plan(Telos())
        assert [task.name for _, task in plan] == ["example"]


class TestRunHint(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()
        self.args = SimpleNamespace(interactive=False, force=False, task=None)

    def run_output(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            telos.cmd_run(self.args)
        return out.getvalue()

    def test_backlog_task_hints_telos_todo(self):
        Path("board/backlog/example").mkdir(parents=True)
        out = self.run_output()
        assert "no tasks available for execution" in out
        assert "`telos ready`" in out

    def test_empty_board_hints_idea_and_propose(self):
        out = self.run_output()
        assert "`telos idea` / `telos propose`" in out

    def test_active_task_gets_no_hint(self):
        # dependency validation keeps `cmd_run` from reaching an empty plan
        # with active tasks, so check the helper directly
        Path("board/todo/active").mkdir(parents=True)
        assert telos.next_step_hint(Telos()) is None
