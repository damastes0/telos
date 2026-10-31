import shutil
import contextlib
import io
import os
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fakes import FakeAgent
from telos_loader import InTempDir, git, make_src, make_task, make_task_dir, telos
from telos.cli import run
from telos.telos import Telos
from telos.vcs import Vcs

NAME = "x"


class TestRun(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()
        make_task_dir(Path("board/ready/example"))
        self.args = SimpleNamespace(force=False, task=None)

    def run_with_agent(self, agent):
        calls = []

        def fake_run_skill(self, name, task, **kwargs):
            board = name.removeprefix("telos-")
            calls.append((board, task))
            agent(board, task)

        with mock.patch.object(Telos, "run_skill", fake_run_skill):
            result = run.cmd_run(self.args)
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
        assert len(calls) == run.MAX_TASK_RUNS

    def test_task_is_driven_to_done_before_the_next_starts(self):
        make_task_dir(Path("board/ready/second"))

        def advance(board, task):
            target = {"inprogress": "review", "review": "done"}[board]
            Path("board", board, task, "next").write_text(target)

        result, calls = self.run_with_agent(advance)
        assert result == 0
        tasks = [task for _, task in calls]
        assert tasks == [tasks[0]] * 2 + [tasks[2]] * 2, calls
        assert tasks[0] != tasks[2]

    def test_force_retries_blocked_task(self):
        blocked = Path("board/ready/blocked")
        make_task_dir(blocked)
        (blocked / "blocked.md").write_text("# Blocked: stuck\n")
        self.args.force = True
        result, calls = self.run_with_agent(lambda board, task: None)
        assert any(task == "blocked" for _, task in calls), calls
        (task_dir,) = Path("board").glob("*/blocked")
        assert (task_dir / "blocked_0.md").exists()
        assert not (task_dir / "blocked.md").exists()

    def test_force_never_overwrites_an_addressed_note(self):
        task_dir = Path("board/ready/example")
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
        Path("board/ready/example/dependencies.md").write_text("A\nB\n")

        text = self.run_captured(lambda board, task: None)

        assert "A, B are unmerged" in text
        assert "`telos merge <task>`" in text
        assert "waiting for its dependencies" not in text

    def test_task_argument_runs_only_that_task(self):
        make_task_dir(Path("board/ready/other"))
        self.args.task = "example"
        result, calls = self.run_with_agent(lambda board, task: None)
        assert [task for _, task in calls] == ["example"]
        assert Path("board/ready/other").exists()

    def test_task_argument_unknown_task(self):
        self.args.task = "missing"
        self.assert_error(
            lambda: self.run_with_agent(lambda board, task: None),
            "task missing is not in ready, inprogress or review",
            "telos status",
        )

    def test_task_argument_with_unfinished_dependency(self):
        make_task_dir(Path("board/ready/dep"))
        Path("board/ready/example/dependencies.md").write_text("dep\n")
        self.args.task = "example"
        self.assert_error(
            lambda: self.run_with_agent(lambda board, task: None),
            "task example is waiting for: dep",
            "telos run dep",
        )

    def test_blocked_task_is_skipped(self):
        blocked = Path("board/ready/blocked")
        make_task_dir(blocked)
        (blocked / "blocked.md").write_text("# Blocked: stuck\n")

        result, calls = self.run_with_agent(lambda board, task: None)

        assert result == 1
        assert [task for _, task in calls] == ["example"]
        assert (blocked / "blocked.md").exists()

    def test_summary_buckets(self):
        # example task: agent leaves it in place -> stopped
        shutil.rmtree("board/ready/example")
        for name in ("done", "stopped", "blocked", "waiting"):
            make_task_dir(Path(f"board/ready/{name}"))
        Path("board/ready/blocked/blocked.md").write_text("# Blocked\n")
        Path("board/ready/waiting/dependencies.md").write_text(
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
        make_task_dir(Path("board/ready/other"))
        real_refresh = Vcs.refresh

        def refresh(repo, branch):
            if repo.path.endswith("example/src"):
                raise subprocess.CalledProcessError(
                    1, ["git", "fetch"], "", "fatal: boom"
                )
            return real_refresh(repo, branch)

        with mock.patch.object(Vcs, "refresh", refresh):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                result, calls = self.run_with_agent(lambda board, task: None)

        assert result == 1
        assert calls == [("inprogress", "other")]
        blocked = Path("board/ready/example/blocked.md").read_text()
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


    def test_dependent_waits_for_dependency_in_same_run(self):
        dependent = Path("board/ready/dependent")
        make_task_dir(dependent)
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


class TestRunWithoutImplementation(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()
        self.skills = []

    def run_task(self):
        err = io.StringIO()
        with (
            mock.patch.object(Telos, "run_skill", lambda *a, **k: self.skills.append(a)),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
        ):
            code = run.cmd_run(SimpleNamespace(force=False, task=None))
        return code, err.getvalue()

    def test_lone_task_goes_back_to_propose(self):
        make_task("ready", "A", implementation=False)
        _, err = self.run_task()
        assert "error: A has no implementation.md, it was moved back to propose" in err
        assert "fix: telos plan A" in err
        assert Path("board/propose/A").is_dir()
        assert self.skills == []

    def test_task_with_dependents_stays_with_revisit_hint(self):
        make_task("ready", "A", implementation=False)
        make_task("backlog", "B", dependencies=["A"])
        code, err = self.run_task()
        assert code == 1
        assert "error: A has no implementation.md" in err
        assert "fix: telos revisit A && telos plan A" in err
        assert Path("board/ready/A").is_dir()
        assert self.skills == []


class TestRunArgs(InTempDir):
    def test_interactive_flag_is_gone(self):
        parser = telos.build_parser()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args(["run", "-i"])

    def test_force_flag_still_parses(self):
        args = telos.build_parser().parse_args(["run", "-f"])
        assert args.force is True


class TestRunHint(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()
        self.args = SimpleNamespace(force=False, task=None)

    def run_output(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run.cmd_run(self.args)
        return out.getvalue()

    def test_backlog_task_hints_telos_ready(self):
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
        make_task_dir(Path("board/ready/active"))
        assert run.next_step_hint(Telos()) is None


class TestRunStopped(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()

    def stderr_of(self, call):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            result = call()
        return result, err.getvalue()

    def test_names_the_stopped_tasks(self):
        make_task("ready", "example")
        args = SimpleNamespace(force=False, task=None)
        with mock.patch.object(Telos, "run_skill", lambda *a, **k: None):
            code, err = self.stderr_of(lambda: run.cmd_run(args))
        assert code == 1
        assert "error: tasks stopped: example" in err
        assert "fix: telos unblock example" in err


class TestRebaseTask(InTempDir):
    def setUp(self):
        super().setUp()
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "develop", "origin.git"], check=True)
        subprocess.run(["git", "clone", "-q", "origin.git", "seed"], check=True)
        Path("seed/f.txt").write_text("base\n")
        git("seed", "add", "f.txt")
        git("seed", "commit", "-m", "base")
        git("seed", "push", "origin", "HEAD:develop")

        self.telos = Telos()
        repo = os.path.abspath("origin.git")
        self.telos.projects["src"].update(repo=repo, branch="develop")
        self.telos.update()
        make_task_dir(Path("board/inprogress", NAME))
        self.task = self.telos.board.inprogress.task(NAME)
        self.src = self.task.src
        self.src.clone(repo, "develop", NAME)
        self.write_file("task\n")
        git(self.src.path, "commit", "-am", "task change")

    def write_file(self, content):
        Path(self.src.path, "f.txt").write_text(content)

    def advance_base(self, content):
        """Commit `content` to develop and rebase the task onto it, leaving a conflict."""
        Path("seed/f.txt").write_text(content)
        git("seed", "commit", "-am", "base change")
        git("seed", "push", "origin", "HEAD:develop")
        assert not self.src.refresh("develop")
        assert self.src.rebasing()

    def run_rebase(self, agent):
        def fake_run_skill(self_, name, *args, **kwargs):
            agent()
            return 0

        with mock.patch.object(Telos, "run_skill", fake_run_skill):
            run.rebase_task(self.telos, self.task, "develop")

    def branch(self):
        result = self.src.git("branch", "--show-current", capture_output=True, text=True)
        return result.stdout.strip()

    def test_agent_resolves(self):
        self.advance_base("other\n")

        def resolve():
            self.write_file("merged\n")
            git(self.src.path, "add", "f.txt")

        self.run_rebase(resolve)
        assert not self.src.rebasing()
        assert self.src.contains("origin/develop")
        assert self.branch() == NAME
        assert Path(self.src.path, "f.txt").read_text() == "merged\n"

    def test_unresolved_restarts(self):
        self.advance_base("other\n")
        self.run_rebase(lambda: None)
        assert not self.src.rebasing()
        assert self.branch() == NAME
        assert self.src.rev("HEAD") == self.src.rev("origin/develop")
        assert Path(self.src.path, "f.txt").read_text() == "other\n"

    def test_stuck_without_conflict_aborts(self):
        original = self.src.rev("HEAD")
        self.advance_base("other\n")

        def stage_then_dirty():
            # an unstaged edit on top of the staged resolution: --continue
            # refuses, and nothing is conflicted
            self.write_file("merged\n")
            git(self.src.path, "add", "f.txt")
            self.write_file("dirty\n")

        self.run_rebase(stage_then_dirty)
        assert not self.src.rebasing()
        assert not self.src.conflicted()
        assert self.branch() == NAME
        # aborted: back on the task's original commit, base not applied
        assert self.src.rev("HEAD") == original
        assert not self.src.contains("origin/develop")
        blocked = Path(self.task.blocked_md).read_text()
        assert "Stage:** rebase onto develop" in blocked
        assert "What failed" in blocked
        assert "Tried" in blocked
        assert f"telos unblock {NAME}" in blocked

    def test_restart_moves_review_task_to_inprogress(self):
        self.advance_base("other\n")
        self.task = self.telos.board.review.move(self.task)
        self.src = self.task.src
        self.run_rebase(lambda: None)
        assert os.path.isdir(os.path.join("board/inprogress", NAME))
        assert not os.path.exists(os.path.join("board/inprogress", NAME, "next"))


class TestDoneConflict(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        self.commit_file("develop", "f.txt", "base\n")
        self.commit_file("develop", "g.txt", "base\n")
        Telos().update()
        make_task_dir(Path("board/ready/example"))
        self.args = SimpleNamespace(force=False, task=None)
        self.add_done_task("other", "f.txt")

    def commit_file(self, branch, name, text, start=None):
        """Commit `name` on `branch` (created from `start` if given)."""
        if start:
            git("src", "checkout", "-q", "-b", branch, start)
        else:
            git("src", "checkout", "-q", branch)
        Path("src", name).write_text(text)
        git("src", "add", name)
        git("src", "commit", "-q", "-m", branch + " " + name)
        git("src", "checkout", "-q", "develop")

    def add_done_task(self, name, edited_file):
        self.commit_file(name, edited_file, name + "\n", start="develop")
        Path("board/done", name).mkdir(parents=True, exist_ok=True)

    def run_with_agent(self, agent):
        calls = []

        def fake_run_skill(self, name, task, *extra, **kwargs):
            board = name.removeprefix("telos-")
            calls.append((board, task))
            agent(board, task)

        with mock.patch.object(Telos, "run_skill", fake_run_skill):
            run.cmd_run(self.args)
        return calls

    def edit_f_and_finish(self, board, task):
        task_dir = Path("board", board, task)
        if board == "inprogress":
            (task_dir / "src/f.txt").write_text("b\n")
            (task_dir / "next").write_text("review")
        elif board == "review":
            (task_dir / "next").write_text("done")

    def test_conflict_sends_task_back_to_ready(self):
        calls = self.run_with_agent(self.edit_f_and_finish)

        assert Path("board/ready/example").is_dir()
        assert not Path("board/done/example").exists()
        assert Path("board/ready/example/dependencies.md").read_text() == "other\n"
        reject = Path("board/ready/example/reject.md").read_text()
        assert "other" in reject and "f.txt" in reject
        assert calls == [("inprogress", "example"), ("review", "example")]

    def test_second_run_rebases_clone_onto_dependency_branch(self):
        self.run_with_agent(self.edit_f_and_finish)

        def agent(board, task):
            if board == "rebase":
                (clone,) = Path("board").glob("*/example/src")
                (clone / "f.txt").write_text("merged\n")
                git(clone, "add", "f.txt")

        self.run_with_agent(agent)

        (clone,) = Path("board").glob("*/example/src")
        git(clone, "merge-base", "--is-ancestor", "origin/other", "HEAD")

    def test_no_conflict_goes_to_done(self):
        git("src", "branch", "-D", "other")
        self.add_done_task("other", "g.txt")

        self.run_with_agent(self.edit_f_and_finish)

        assert Path("board/done/example").is_dir()
        assert not Path("board/done/example/dependencies.md").exists()

    def test_merged_done_branch_is_ignored(self):
        git("src", "merge", "-q", "other")

        self.run_with_agent(self.edit_f_and_finish)

        assert Path("board/done/example").is_dir()

    def test_two_conflicting_done_tasks_listed(self):
        self.add_done_task("other2", "f.txt")
        self.commit_file("example", "f.txt", "b\n", start="develop")

        instance = Telos()
        task = instance.board.ready.task("example")
        conflicts = run.conflicting_done_tasks(instance, task)

        assert conflicts == {"other": ["f.txt"], "other2": ["f.txt"]}


class TestRunEndToEnd(InTempDir):
    def test_run_drives_a_task_with_the_fake_agent(self):
        make_src()
        Telos().update()
        make_task_dir(Path("board/ready/example"))
        agent = FakeAgent(next_board="review")
        args = SimpleNamespace(force=False, task="example")

        real_telos = Telos

        def telos_with_fake_agent():
            return real_telos(agents={"claude": agent, "copilot": agent})

        with mock.patch.object(run, "Telos", telos_with_fake_agent):
            run.cmd_run(args)

        assert agent.prompts[0] == "/telos-inprogress example"
        assert Path("board/review/example").is_dir()
