import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir


class TestRun(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()
        Path("board/todo/P0-telos-DOC-example").mkdir(parents=True)
        self.args = SimpleNamespace(interactive=False, force=False)

    def run_with_agent(self, agent):
        calls = []

        def fake_run_skill(self, name, board, task, **kwargs):
            calls.append((board, task))
            agent(board, task)

        with mock.patch.object(telos.Telos, "run_skill", fake_run_skill):
            result = telos.cmd_run(self.args)
        return result, calls

    def test_blocked_task_runs_once(self):
        # the agent writes no `next`: the task stays put
        result, calls = self.run_with_agent(lambda board, task: None)
        assert result == 1
        assert calls == [("inprogress", "P0-telos-DOC-example")]

    def test_review_ping_pong_is_capped(self):
        def bounce(board, task):
            target = "review" if board == "inprogress" else "inprogress"
            Path("board", board, task, "next").write_text(target)

        result, calls = self.run_with_agent(bounce)
        assert result == 1
        assert len(calls) == telos.MAX_TASK_RUNS

    def test_force_retries_blocked_task(self):
        blocked = Path("board/todo/P0-telos-DOC-blocked")
        blocked.mkdir(parents=True)
        (blocked / "blocked.md").write_text("# Blocked: stuck\n")
        self.args.force = True
        result, calls = self.run_with_agent(lambda board, task: None)
        assert any(task == "P0-telos-DOC-blocked" for _, task in calls), calls
        (task_dir,) = Path("board").glob("*/P0-telos-DOC-blocked")
        assert (task_dir / "blocked_0.md").exists()
        assert not (task_dir / "blocked.md").exists()

    def test_blocked_task_is_skipped(self):
        blocked = Path("board/todo/P0-telos-DOC-blocked")
        blocked.mkdir(parents=True)
        (blocked / "blocked.md").write_text("# Blocked: stuck\n")

        result, calls = self.run_with_agent(lambda board, task: None)

        assert result == 1
        assert [task for _, task in calls] == ["P0-telos-DOC-example"]
        assert (blocked / "blocked.md").exists()

    def test_summary_buckets(self):
        # example task: agent leaves it in place -> stopped
        Path("board/todo/P0-telos-DOC-example").rmdir()
        for name in ("done", "stopped", "blocked", "waiting"):
            Path(f"board/todo/P0-telos-DOC-{name}").mkdir(parents=True)
        Path("board/todo/P0-telos-DOC-blocked/blocked.md").write_text("# Blocked\n")
        Path("board/todo/P0-telos-DOC-waiting/dependencies.md").write_text(
            "P0-telos-DOC-stopped\n"
        )

        def agent(board, task):
            if task == "P0-telos-DOC-done":
                Path("board", board, task, "next").write_text("done")

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.run_with_agent(agent)

        lines = out.getvalue().splitlines()
        assert "summary:" in lines
        assert "  done:  P0-telos-DOC-done" in lines
        assert "  blocked:  P0-telos-DOC-blocked" in lines
        assert "  stopped:  P0-telos-DOC-stopped" in lines
        assert "  waiting:  P0-telos-DOC-waiting" in lines

    def test_dependent_waits_for_dependency_in_same_run(self):
        dependent = Path("board/todo/P1-telos-DOC-dependent")
        dependent.mkdir(parents=True)
        (dependent / "dependencies.md").write_text("P0-telos-DOC-example\n")

        def agent(board, task):
            # inprogress -> review -> done: the dependency needs two runs
            target = "review" if board == "inprogress" else "done"
            Path("board", board, task, "next").write_text(target)

        result, calls = self.run_with_agent(agent)

        assert result == 0
        assert [task for _, task in calls] == [
            "P0-telos-DOC-example",
            "P0-telos-DOC-example",
            "P1-telos-DOC-dependent",
            "P1-telos-DOC-dependent",
        ]


class TestRunHint(InTempDir):
    def setUp(self):
        super().setUp()
        telos.Telos().update()
        self.args = SimpleNamespace(interactive=False, force=False)

    def run_output(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            telos.cmd_run(self.args)
        return out.getvalue()

    def test_backlog_task_hints_telos_todo(self):
        Path("board/backlog/P0-telos-DOC-example").mkdir(parents=True)
        out = self.run_output()
        assert "no tasks available for execution" in out
        assert "`telos todo`" in out

    def test_empty_board_hints_idea_and_propose(self):
        out = self.run_output()
        assert "`telos idea` / `telos propose`" in out

    def test_active_task_gets_no_hint(self):
        # dependency validation keeps `cmd_run` from reaching an empty plan
        # with active tasks, so check the helper directly
        Path("board/todo/P0-telos-DOC-active").mkdir(parents=True)
        assert telos.next_step_hint(telos.Telos()) is None
