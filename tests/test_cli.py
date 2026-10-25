import contextlib
import io
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import telos, InTempDir, make_src, make_task
from telos.board import DEPENDENCIES_FILE, Task
from telos.cli.common import Telos


def _make_task(path):
    """Create a task dir; a propose one gets the description a proposal has."""
    Path(path).mkdir(parents=True)
    if Path(path).parent.name == "propose":
        Path(path, "description.md").write_text("description")


class TestPropose(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def propose(self, words):
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        out = io.StringIO()
        with mock.patch.object(Telos, "run_skill", fake_run_skill), contextlib.redirect_stdout(out):
            telos.cmd_propose(SimpleNamespace(description=words))
        return calls, out.getvalue()

    def test_propose_fresh_one_word(self):
        proposed = Path("board/propose")
        before = sorted(proposed.iterdir()) if proposed.exists() else []
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "new task from description" in out
        assert (sorted(proposed.iterdir()) if proposed.exists() else []) == before

    def test_propose_existing_idea(self):
        idea = Path("board/propose/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "proposing idea `caching`" in out

    def test_propose_revisits_existing_proposal(self):
        task = Path("board/propose/caching")
        task.mkdir(parents=True)
        (task / "idea.md").write_text("cache things")
        (task / "description.md").write_text("sharp")
        calls, out = self.propose(["caching"])
        assert calls == [("telos-propose", "caching")]
        assert "revisiting proposal `caching`" in out

    def test_menu_lists_every_task_by_state(self):
        for name, files in {
            "z_idea": ["idea.md"],
            "m_proposed": ["description.md", "type.md"],
            "a_revisited": ["description.md", "implementation.md"],
        }.items():
            task = Path("board/propose", name)
            task.mkdir()
            for filename in files:
                (task / filename).write_text("x")
        menus = []

        def fake_menu(names, prompt, **kwargs):
            menus.append(kwargs["labels"])
            return names[1]

        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(telos, "select_menu", fake_menu), mock.patch.object(
            Telos, "run_skill", fake_run_skill
        ):
            telos.cmd_propose(SimpleNamespace(description=[]))
        assert [label.split("  ")[-1] for label in menus[0]] == [
            "(idea)",
            "(proposed)",
            "(revisited)",
        ]
        assert calls == [("telos-propose", "m_proposed")]

    def test_propose_none_starts_session(self):
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(telos, "select_menu", lambda *a, **k: None), mock.patch(
            "builtins.input", side_effect=AssertionError("input() called")
        ), mock.patch.object(Telos, "run_skill", fake_run_skill):
            telos.cmd_propose(SimpleNamespace(description=[]))
        assert calls == [("telos-propose",)]

    def test_proposal_state(self):
        task = Path("board/propose/t")
        (task / "subtasks").mkdir(parents=True)
        (task / "idea.md").write_text("x")
        assert Task(str(task)).proposal_state == "idea"
        (task / "description.md").write_text("x")
        (task / "plan.md").write_text("x")
        assert Task(str(task)).proposal_state == "revisited"
        (task / "subtasks").rmdir()
        assert Task(str(task)).proposal_state == "proposed"
        (task / ".claude" / ".cc-writes").mkdir(parents=True)
        assert Task(str(task)).proposal_state == "proposed"
        (task / "implementation.md").write_text("x")
        assert Task(str(task)).proposal_state == "revisited"


class TestPlan(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def backlog(self, words, creates):
        """Run cmd_backlog; `creates` maps skill name -> dir to create."""
        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            if name in creates:
                _make_task(creates[name])
            return 0

        out = io.StringIO()
        with mock.patch.object(Telos, "run_skill", fake_run_skill), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = telos.cmd_plan(SimpleNamespace(slug=words))
        return code, calls, out.getvalue()

    def test_menu_tags_proposal_state(self):
        for name, files in {
            "a_revisited": ["description.md", "implementation.md"],
            "z_proposed": ["description.md", "type.md"],
            "m_idea": ["idea.md"],
        }.items():
            task = Path("board/propose", name)
            task.mkdir()
            for filename in files:
                (task / filename).write_text("x")
        menus = []

        def fake_menu(names, prompt, **kwargs):
            menus.append(kwargs["labels"])
            return names[0]

        calls = []

        def fake_run_skill(self, name, *args, **kwargs):
            calls.append((name, *args))
            return 0

        with mock.patch.object(telos, "select_menu", fake_menu), mock.patch.object(
            Telos, "run_skill", fake_run_skill
        ):
            telos.cmd_plan(SimpleNamespace(slug=[]))
        assert [label.split("  ")[-1] for label in menus[0]] == [
            "(proposed)",
            "(revisited)",
        ]
        assert calls == [("telos-plan", "z_proposed")]

    def test_description_chains_propose_and_backlog(self):
        code, calls, out = self.backlog(
            ["add", "caching"],
            {
                "telos-propose": "board/propose/x",
                "telos-plan": "board/backlog/x",
            },
        )
        assert code == 0
        assert calls == [
            ("telos-propose", "add caching"),
            ("telos-plan", "x"),
        ]
        assert Path("board/propose/x/description.md").exists()

    def test_raw_idea_is_refused(self):
        idea = Path("board/propose/caching")
        idea.mkdir(parents=True)
        (idea / "idea.md").write_text("cache things")
        with self.assertRaises(SystemExit) as exit_info:
            self.backlog(["caching"], {})
        assert exit_info.exception.code == 1

    def test_stops_when_propose_creates_nothing(self):
        code, calls, err = self.backlog(["caching"], {})
        assert code == 1
        assert [c[0] for c in calls] == ["telos-propose"]
        assert "error: propose stopped, no task created" in err
        assert 'fix: telos propose "caching"' in err

    def test_stops_when_backlog_creates_nothing(self):
        code, calls, err = self.backlog(
            ["caching"], {"telos-propose": "board/propose/x"}
        )
        assert code == 1
        assert "error: plan stopped, task left in board/propose/x" in err
        assert "fix: telos plan x" in err

    def test_known_slug_runs_backlog_only(self):
        Path("board/propose/x").mkdir(parents=True)
        code, calls, out = self.backlog(["x"], {})
        assert code == 0
        assert calls == [("telos-plan", "x")]


class TestAdd(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()
        for slug in ("a", "b"):
            Path("board/backlog", slug).mkdir(parents=True)

    def todo(self, run_skill, answer=None, words=None, settle=()):
        """Run cmd_todo with `run_skill` faked; `answer` is the menu input."""
        with mock.patch.object(telos, "settle_steps", return_value=list(settle)), \
            mock.patch.object(Telos, "run_skill", run_skill), \
            mock.patch("builtins.input", return_value=answer), \
            contextlib.redirect_stdout(io.StringIO()):
            return telos.cmd_ready(SimpleNamespace(slug=words))

    def recorder(self, calls, results=None):
        """Fake run_skill: record (skill name, slug) and return the
        configured exit code."""

        def fake_run_skill(self, name, slug, **kwargs):
            calls.append((name, slug))
            return (results or {}).get(slug, 0)

        return fake_run_skill

    def test_all_runs_one_session(self):
        calls = []
        assert self.todo(self.recorder(calls, {"all": 3}), answer="") == 3
        assert calls == [("telos-ready", "all")]

    def test_pick_one(self):
        calls = []
        assert self.todo(self.recorder(calls), answer="3") == 0
        assert calls == [("telos-ready", "b")]

    def test_single_task_shows_menu(self):
        Path("board/backlog/b").rmdir()
        calls = []
        assert self.todo(self.recorder(calls), answer="") == 0
        assert calls == [("telos-ready", "a")]
        calls.clear()
        assert self.todo(self.recorder(calls), answer="2") == 0
        assert calls == []

    def test_none_runs_nothing(self):
        calls = []
        assert self.todo(self.recorder(calls), answer="4") == 0
        assert calls == []

    def chain(self, creates, **kwargs):
        """Run `telos ready "add caching"`; `creates` maps skill -> dirs to make."""
        calls = []

        def fake_run_skill(self, name, *args, **kw):
            calls.append((name, args[0]))
            paths = creates.get(name, [])
            if paths == "each":  # todo accepts the task it was asked for
                paths = [f"board/todo/{args[0]}"]
            for path in paths:
                _make_task(path)
            return 0

        out = io.StringIO()
        with mock.patch.object(telos, "settle_steps", return_value=kwargs.get("settle", [])), \
            mock.patch.object(Telos, "run_skill", fake_run_skill), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = telos.cmd_ready(SimpleNamespace(slug=["add", "caching"]))
        return code, calls, out.getvalue()

    def test_description_chains_to_todo(self):
        code, calls, out = self.chain({
            "telos-propose": ["board/propose/x"],
            "telos-plan": ["board/backlog/x"],
            "telos-ready": ["board/todo/x"],
        })
        assert code == 0
        assert calls == [
            ("telos-propose", "add caching"),
            ("telos-plan", "x"),
            ("telos-ready", "x"),
        ]

    def test_description_split_runs_todo_per_task(self):
        code, calls, out = self.chain({
            "telos-propose": ["board/propose/x"],
            "telos-plan": ["board/backlog/x1", "board/backlog/x2"],
            "telos-ready": "each",
        })
        assert code == 0
        assert [c[:2] for c in calls if c[0] == "telos-ready"] == [
            ("telos-ready", "x1"),
            ("telos-ready", "x2"),
        ]

    def test_stops_at_each_stage(self):
        code, calls, err = self.chain({})
        assert code == 1
        assert [c[0] for c in calls] == ["telos-propose"]
        assert "error: propose stopped, no task created" in err

    def test_stops_when_backlog_rejected(self):
        code, calls, err = self.chain({"telos-propose": ["board/propose/x"]})
        assert code == 1
        assert [c[0] for c in calls] == ["telos-propose", "telos-plan"]
        assert "fix: telos plan x" in err

    def test_stops_when_todo_rejected(self):
        code, calls, err = self.chain({
            "telos-propose": ["board/propose/x"],
            "telos-plan": ["board/backlog/x"],
        })
        assert code == 1
        assert "error: plan stopped, task left in board/backlog/x" in err
        assert "fix: telos ready x" in err

    def test_settle_steps_block_before_any_skill(self):
        with self.assertRaises(SystemExit) as raised:
            self.chain({}, settle=["commit src"])
        assert raised.exception.code == 1

    def test_known_slug_runs_todo_only(self):
        calls = []
        assert self.todo(self.recorder(calls), words=["a"]) == 0
        assert calls == [("telos-ready", "a")]

    def test_near_miss_suggests_backlog_task(self):
        Path("board/backlog/caches").mkdir(parents=True)
        calls, out = [], io.StringIO()
        with mock.patch.object(telos, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(out):
            self.assert_error(
                lambda: telos.cmd_ready(SimpleNamespace(slug=["cache"])),
                "no backlog task cache",
                "telos ready caches",
            )
        assert calls == []

    def test_ambiguous_near_miss_falls_through(self):
        Path("board/backlog/caches").mkdir(parents=True)
        Path("board/backlog/cache").mkdir(parents=True)
        calls = []
        with mock.patch.object(telos, "settle_steps", return_value=[]), \
            mock.patch.object(Telos, "run_skill", self.recorder(calls)), \
            contextlib.redirect_stdout(io.StringIO()):
            telos.cmd_ready(SimpleNamespace(slug=["CACHE"]))
        assert [c[0] for c in calls] == ["telos-propose"]


class TestDrop(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()
        make_task("todo", "A")
        make_task("review", "B", dependencies=["A"])
        make_task("backlog", "C", dependencies=["B"])
        make_task("done", "U")
        Path("board/todo/A", DEPENDENCIES_FILE).write_text("U\n")
        Path("board/review/B/src").mkdir()

    def drop(self, slug, answer="y"):
        out = io.StringIO()
        with (
            mock.patch("builtins.input", side_effect=answer) as ask,
            contextlib.redirect_stdout(out),
        ):
            code = telos.cmd_drop(SimpleNamespace(slug=slug))
        return code, out.getvalue(), ask

    def assert_nothing_moved(self):
        for board, name in (("todo", "A"), ("review", "B"), ("backlog", "C")):
            assert Path("board", board, name).is_dir()
        assert not Path("board/dropped").exists()

    def test_drops_transitive_dependents(self):
        code, _, _ = self.drop("A")
        assert code == 0
        for name in "ABC":
            assert Path("board/dropped", name).is_dir()
        assert Path("board/done/U").is_dir()
        assert not Path("board/dropped/B/src").exists()

    def test_declined(self):
        code, _, _ = self.drop("A", answer="n")
        assert code == 1
        self.assert_nothing_moved()

    def test_eof_counts_as_no(self):
        code, _, _ = self.drop("A", answer=EOFError)
        assert code == 1
        self.assert_nothing_moved()

    def test_no_dependents_no_prompt(self):
        code, _, ask = self.drop("C")
        assert code == 0
        ask.assert_not_called()
        assert Path("board/dropped/C").is_dir()

    def test_refused_mid_merge(self):
        with mock.patch.object(
            telos, "merging_task", return_value=Task("board/review/B")
        ):
            self.assert_error(lambda: self.drop("A"), "is being merged", "telos reject")
        self.assert_nothing_moved()

    def test_path_outside_board_is_unknown(self):
        self.assert_error(lambda: self.drop("../todo"), "../todo", "telos tree")
        self.assert_nothing_moved()


class TestPop(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def task(self, board, name, depends_on=None):
        make_task(board, name, dependencies=[depends_on] if depends_on else ())

    def pop(self, slug):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = telos.cmd_unready(SimpleNamespace(slug=slug))
        return code, out.getvalue()

    def test_moves_transitive_dependents(self):
        self.task("todo", "A")
        self.task("todo", "B", depends_on="A")
        self.task("todo", "C", depends_on="B")
        code, _ = self.pop("A")
        assert code == 0
        for name in "ABC":
            assert Path("board/backlog", name).is_dir()
            assert not Path("board/todo", name).exists()

    def test_refused_with_active_dependent(self):
        self.task("todo", "A")
        self.task("inprogress", "B", depends_on="A")
        self.task("todo", "C", depends_on="A")
        self.assert_error(lambda: self.pop("A"), "B (inprogress) depend on it", "telos drop B")
        assert Path("board/todo/A").is_dir() and Path("board/todo/C").is_dir()
        for name in "AC":
            assert not Path("board/backlog", name).exists()

    def test_refused_when_backlog_has_same_name(self):
        self.task("todo", "A")
        self.task("todo", "B", depends_on="A")
        self.task("backlog", "B")
        self.assert_error(lambda: self.pop("A"), "B already in board/backlog", "board/backlog/B")
        assert Path("board/todo/A").is_dir() and Path("board/todo/B").is_dir()
        assert not Path("board/backlog/A").exists()

    def test_unknown_task_exits(self):
        self.assert_error(lambda: self.pop("nope"), "nope", "telos tree")


class TestRevisit(InTempDir):
    def setUp(self):
        super().setUp()
        Telos().update()

    def revisit(self, slug, answer="y"):
        out = io.StringIO()
        with mock.patch("builtins.input", return_value=answer) as asked:
            with contextlib.redirect_stdout(out):
                code = telos.cmd_revisit(SimpleNamespace(slug=slug))
        self.asked = asked
        return code, out.getvalue()

    def test_lone_task_moves_without_confirmation(self):
        make_task("todo", "A")
        code, out = self.revisit("A")
        assert code == 0
        assert not self.asked.called
        assert "A: todo -> propose" in out
        assert "next: telos propose A" in out
        assert Path("board/propose/A").is_dir()

    def test_closed_stdin_counts_as_no(self):
        make_task("todo", "A")
        make_task("review", "B", dependencies=["A"])
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=EOFError):
            with contextlib.redirect_stdout(out):
                code = telos.cmd_revisit(SimpleNamespace(slug="A"))
        assert code == 0
        assert "nothing moved" in out.getvalue()
        assert Path("board/todo/A").is_dir()

    def test_declined_moves_nothing(self):
        make_task("todo", "A")
        make_task("review", "B", dependencies=["A"])
        code, out = self.revisit("A", answer="n")
        assert code == 0
        assert "nothing moved" in out
        assert Path("board/todo/A").is_dir() and Path("board/review/B").is_dir()
        assert not Path("board/propose/A").exists()

    def test_clone_and_branch_removed(self):
        make_src()
        subprocess.run(["git", "-C", "src", "branch", "A"], check=True)
        make_task("inprogress", "A")
        Path("board/inprogress/A/src").mkdir()
        code, out = self.revisit("A")
        assert code == 0
        assert self.asked.called
        assert not Path("board/propose/A/src").exists()
        branches = subprocess.run(
            ["git", "-C", "src", "branch", "--list", "A"],
            capture_output=True, text=True, check=True,
        ).stdout
        assert branches.strip() == ""

    def test_menu_skips_propose_tasks(self):
        make_task("propose", "P")
        make_task("todo", "T")
        offered = []

        def fake_menu(names, prompt, **kwargs):
            offered.extend(names)
            return None

        with mock.patch.object(telos, "select_menu", fake_menu):
            code = telos.cmd_revisit(SimpleNamespace(slug=None))
        assert code == 0
        assert offered == ["T"]

    def test_menu_with_only_propose_tasks_has_nothing_to_revisit(self):
        make_task("propose", "P")
        code, out = self.revisit(None)
        assert code == 0
        assert "nothing to revisit" in out
        assert not self.asked.called

    def test_already_in_propose(self):
        make_task("propose", "A")
        code, out = self.revisit("A")
        assert code == 0
        assert "next: telos propose A" in out

    def test_archived_and_unknown_exit(self):
        Path("board/archive/A").mkdir(parents=True)
        for slug in ("A", "nope"):
            self.assert_error(
                lambda: self.revisit(slug),
                slug,
                "telos idea" if slug == "A" else "telos tree",
            )

    def test_refused_while_merging(self):
        make_task("done", "A")
        make_task("todo", "B", dependencies=["A"])
        t = Telos()
        with mock.patch.object(telos, "merging_task", return_value=t.board.done.task("A")):
            self.assert_error(lambda: self.revisit("A"), "is being merged", "telos reject")
        assert Path("board/done/A").is_dir() and Path("board/todo/B").is_dir()

    def make_origin_task(self, board, name, origin="O", **kwargs):
        path = make_task(board, name, **kwargs)
        origin_dir = path / "origin" / origin
        origin_dir.mkdir(parents=True)
        (origin_dir / "description.md").write_text("the idea\n")
        (origin_dir / "type.md").write_text("feature\n")
        return path

    def test_siblings_merge_into_origin(self):
        self.make_origin_task("backlog", "A")
        self.make_origin_task("inprogress", "B", dependencies=["A"])
        Path("board/inprogress/B/src").mkdir()
        make_task("todo", "C", dependencies=["B"])
        code, out = self.revisit("A")
        assert code == 0
        assert out.rstrip().endswith("next: telos propose O  (or /telos-propose O in chat)")
        origin = Path("board/propose/O")
        assert (origin / "description.md").read_text() == "the idea\n"
        assert (origin / "type.md").is_file()
        for name in ("A", "B"):
            assert (origin / "subtasks" / name).is_dir()
            assert not (origin / "subtasks" / name / "src").exists()
            assert not (origin / "subtasks" / name / "origin").exists()
        assert not (origin / "archived.md").exists()
        assert Path("board/propose/C").is_dir()
        for board in ("backlog", "todo", "inprogress", "review", "done"):
            assert not list(Path("board", board).glob("[A-Z]"))

    def test_done_sibling_refuses(self):
        self.make_origin_task("backlog", "A")
        self.make_origin_task("done", "B")
        self.assert_error(lambda: self.revisit("A"), "tasks of O are done: B", "telos merge B")
        assert Path("board/backlog/A").is_dir() and Path("board/done/B").is_dir()
        assert not Path("board/propose/O").exists()

    def test_archived_sibling_listed(self):
        self.make_origin_task("backlog", "A")
        archived = self.make_origin_task("backlog", "Z")
        Path("board/archive").mkdir(parents=True)
        archived.rename("board/archive/Z")
        code, _ = self.revisit("A")
        assert code == 0
        assert Path("board/propose/O/archived.md").read_text() == "Z\n"

    def test_origin_already_in_propose(self):
        self.make_origin_task("backlog", "A")
        make_task("propose", "O")
        self.assert_error(lambda: self.revisit("A"), "O already in board/propose", "board/propose/O")
        assert Path("board/backlog/A").is_dir()

    def test_origin_declined(self):
        self.make_origin_task("backlog", "A")
        code, out = self.revisit("A", answer="n")
        assert code == 0
        assert "nothing moved" in out
        assert Path("board/backlog/A/origin").is_dir()
        assert not Path("board/propose/O").exists()
