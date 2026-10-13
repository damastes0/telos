import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir, make_src


class TestRun(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        telos.Telos().update()
        Path("board/todo/example").mkdir(parents=True)
        self.args = SimpleNamespace(interactive=False, force=False, task=None)

    def run_with_agent(self, agent):
        calls = []

        def fake_run_skill(self, name, task, **kwargs):
            board = name.removeprefix("telos-")
            calls.append((board, task))
            agent(board, task)

        with mock.patch.object(telos.Telos, "run_skill", fake_run_skill):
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

    def test_task_argument_runs_only_that_task(self):
        Path("board/todo/other").mkdir()
        self.args.task = "example"
        result, calls = self.run_with_agent(lambda board, task: None)
        assert [task for _, task in calls] == ["example"]
        assert Path("board/todo/other").exists()

    def test_task_argument_unknown_task(self):
        self.args.task = "missing"
        result, calls = self.run_with_agent(lambda board, task: None)
        assert result == 1
        assert calls == []

    def test_task_argument_with_unfinished_dependency(self):
        Path("board/todo/dep").mkdir()
        Path("board/todo/example/dependencies.md").write_text("- dep\n")
        self.args.task = "example"
        result, calls = self.run_with_agent(lambda board, task: None)
        assert result == 1
        assert calls == []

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


class TestRunHint(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()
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
        assert "`telos add`" in out

    def test_empty_board_hints_idea_and_propose(self):
        out = self.run_output()
        assert "`telos idea` / `telos propose`" in out

    def test_active_task_gets_no_hint(self):
        # dependency validation keeps `cmd_run` from reaching an empty plan
        # with active tasks, so check the helper directly
        Path("board/todo/active").mkdir(parents=True)
        assert telos.next_step_hint(telos.Telos()) is None
