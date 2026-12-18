import contextlib
import io
from pathlib import Path
from unittest import mock

from telos_loader import InTempDir, make_task
from telos.config import PROJECTS_PATH
from telos.task import DESCRIPTION_FILE, PROJECT_FILE, Task
from telos.telos import Telos
from telos.cli import menu
from telos.cli.menu import MergeMenu, menu_label, menu_order, multi_select_menu, pick_rows, say, sectioned_menu, select_menu


def _menu(answers, **kw):
    """Run select_menu(["a", "b", "c"]) with `answers` typed at the prompt."""
    with mock.patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(io.StringIO()):
        return select_menu(["a", "b", "c"], "pick", **kw)


class TestMenu(InTempDir):
    def test_order_and_label(self):
        specs = {
            "zeta": (None, None),
            "beta": (1, "feature"),
            "alpha": (1, "feature"),
            "bug_fix": (1, "bug"),
            "urgent_one": (0, None),
            "typed_only": (None, "bug"),
        }
        tasks = [
            Task(str(make_task("backlog", name, type=kind, priority=priority)))
            for name, (priority, kind) in specs.items()
        ]

        ordered = [task.name for task in menu_order(tasks)]
        assert ordered == ["urgent_one", "bug_fix", "alpha", "beta", "typed_only", "zeta"]

        labels = {task.name: menu_label(task) for task in tasks}
        assert labels["zeta"] == "zeta"
        assert labels["typed_only"] == "typed_only  [bug]"
        assert labels["bug_fix"] == "bug_fix  [P1 bug]"

    def test_label_names_project_with_several_rw_projects(self):
        Path(".telos").mkdir()
        api = make_task("backlog", "api_task", type="feature", priority=1)
        (api / PROJECT_FILE).write_text("api\n")
        proposal = make_task("propose", "idea_task", type="feature")
        (proposal / DESCRIPTION_FILE).write_text("# Idea\n")
        api_task, idea_task = Task(str(api)), Task(str(proposal))

        Path(PROJECTS_PATH).write_text("main: {}\napi: {}\n")
        several_rw = Telos().projects.several_rw
        assert several_rw
        assert menu_label(api_task, several_rw) == "api_task  [P1 feature api]"
        assert menu_label(idea_task, several_rw) == "idea_task  [feature]"

        Path(PROJECTS_PATH).write_text("main: {}\napi: {mode: ro}\n")
        several_rw = Telos().projects.several_rw
        assert not several_rw
        assert menu_label(api_task, several_rw) == "api_task  [P1 feature]"


class TestMergeMenu(InTempDir):
    def done_task(self, name, priority=None, type=None, dependencies=()):
        path = make_task("done", name, type=type, priority=priority, dependencies=dependencies)
        return Task(str(path))

    def test_dependency_comes_before_a_higher_priority_dependent(self):
        tasks = [
            self.done_task("urgent", priority=0, dependencies=["base"]),
            self.done_task("base", priority=2),
        ]
        ordered = [task.name for task in MergeMenu(tasks).order()]
        assert ordered == ["base", "urgent"]

    def test_free_tasks_follow_priority_type_and_name(self):
        tasks = [
            self.done_task("zeta", priority=1, type="feature"),
            self.done_task("alpha", priority=1, type="feature"),
            self.done_task("fix", priority=1, type="bug"),
            self.done_task("later", priority=2, dependencies=["alpha"]),
            self.done_task("first", priority=0, dependencies=["zeta"]),
        ]
        ordered = [task.name for task in MergeMenu(tasks).order()]
        assert ordered == ["fix", "alpha", "zeta", "first", "later"]

    def test_dependency_outside_the_list_is_ignored(self):
        tasks = [
            self.done_task("waits", priority=0, dependencies=["elsewhere"]),
            self.done_task("other", priority=1),
        ]
        menu = MergeMenu(tasks)
        assert [task.name for task in menu.order()] == ["waits", "other"]
        assert menu.label(tasks[0]) == "waits  [P0]"

    def test_cycle_ends_in_menu_order(self):
        tasks = [
            self.done_task("b", dependencies=["a"]),
            self.done_task("a", dependencies=["b"]),
            self.done_task("free", priority=3),
        ]
        ordered = [task.name for task in MergeMenu(tasks).order()]
        assert ordered == ["free", "a", "b"]

    def test_label_lists_only_listed_dependencies(self):
        base = self.done_task("base", priority=1, type="feature")
        core = self.done_task("core")
        top = self.done_task("top", priority=1, dependencies=["core", "archived", "base"])
        menu = MergeMenu([base, core, top])
        assert menu.label(top) == "top  [P1]  (after: core, base)"
        assert menu.label(base) == menu_label(base) == "base  [P1 feature]"
        assert menu.label(core) == "core"


class TestSelectMenu(InTempDir):
    def test_select_menu(self):
        assert _menu([""]) == "a"
        assert _menu(["2"]) == "b"
        assert _menu(["3"]) == "c"
        assert _menu(["4"], allow_none=True) is None
        assert _menu([""], allow_none=True, default="None") is None
        assert _menu([""], default="b") == "b"
        assert _menu(["4", "x", "2"]) == "b"  # invalid entries re-prompt

    def test_select_menu_labels(self):
        buf = io.StringIO()
        with mock.patch("builtins.input", return_value="2"), contextlib.redirect_stdout(buf):
            pick = select_menu(["a_b", "c_d"], "pick", allow_none=True, labels=["a b", "c d"])
        assert pick == "c_d"
        assert "1. a b" in buf.getvalue() and "a_b" not in buf.getvalue()
        assert "3. None" in buf.getvalue()


class TestClosedStdin(InTempDir):
    def picks_on_eof(self, pick):
        """Run `pick` without a terminal and with stdin closed."""
        with (
            mock.patch.object(menu, "is_tty", return_value=False),
            mock.patch("builtins.input", side_effect=EOFError),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            return pick()

    def test_select_menu_returns_none(self):
        assert self.picks_on_eof(lambda: select_menu(["a", "b"], "pick", allow_none=True)) is None
        assert self.picks_on_eof(lambda: select_menu(["a", "b"], "pick")) is None

    def test_sectioned_menu_returns_none(self):
        task = Task(str(make_task("backlog", "some_task")))
        sections = [("head", [task], lambda t: "")]
        assert self.picks_on_eof(lambda: sectioned_menu(sections, "none")) is None


class TestSay(InTempDir):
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


def _pick(keys, rows, **kw):
    """Run pick_rows with `keys` pressed in order."""
    with mock.patch.object(menu, "read_key", side_effect=keys), contextlib.redirect_stdout(io.StringIO()):
        return pick_rows(rows, **kw)


ROWS = [("head", False), ("a", True), ("b", True), ("c", True)]


class TestPickRows(InTempDir):
    def test_enter_takes_the_cursor_row_and_skips_headers(self):
        assert _pick(["enter"], ROWS) == [1]
        assert _pick(["down", "enter"], ROWS) == [2]
        assert _pick(["up", "enter"], ROWS) == [3]  # wraps, header skipped

    def test_cancel(self):
        assert _pick(["down", "cancel"], ROWS) is None

    def test_nothing_selectable_reads_no_key(self):
        for rows in ([], [("head", False), ("", False)]):
            with mock.patch.object(menu, "read_key", return_value="cancel") as read_key:
                assert pick_rows(rows, multi=True) is None
            read_key.assert_not_called()

    def test_multi_ticks_in_menu_order(self):
        keys = ["down", "down", "space", "up", "up", "space", "enter"]
        assert _pick(keys, ROWS, multi=True) == [1, 3]
        assert _pick(["down", "enter"], ROWS, multi=True) == [2]

    def test_space_does_nothing_in_single_mode(self):
        assert _pick(["space", "enter"], ROWS) == [1]

    def test_empty_header_is_an_empty_line(self):
        out = io.StringIO()
        with mock.patch.object(menu, "read_key", side_effect=["enter"]), contextlib.redirect_stdout(out):
            picked = pick_rows([("none", True), ("", False), ("head", False), ("a", True)])
        assert picked == [0]
        assert out.getvalue().splitlines()[:3] == ["\033[7m> none\033[0m", "", "head:"]


def _press(*chunks, selected=True):
    """Run read_key with a fake terminal that delivers `chunks` of bytes, one
    per os.read; returns (key, tcsetattr mock). `selected`: more bytes wait."""
    stdin = mock.Mock()
    stdin.fileno.return_value = 0
    patches = [
        mock.patch.object(menu.sys, "stdin", stdin),
        mock.patch.object(menu.termios, "tcgetattr", return_value="saved"),
        mock.patch.object(menu.tty, "setraw"),
        mock.patch.object(menu.os, "read", side_effect=list(chunks)),
        mock.patch.object(menu.select, "select", return_value=([0] if selected else [], [], [])),
        mock.patch.object(menu.termios, "tcsetattr"),
    ]
    with contextlib.ExitStack() as stack:
        mocks = [stack.enter_context(p) for p in patches]
        key = menu.read_key()
    return key, mocks[-1]


class TestReadKey(InTempDir):
    def test_arrow_sequences(self):
        assert _press(b"\x1b", b"[A")[0] == "up"
        assert _press(b"\x1b", b"[B")[0] == "down"
        assert _press(b"\x1b", b"OA")[0] == "up"

    def test_space_enter_and_unknown_keys(self):
        assert _press(b" ")[0] == "space"
        assert _press(b"\r")[0] == "enter"
        assert _press(b"\n")[0] == "enter"
        assert _press(b"x")[0] == "other"

    def test_lone_esc_cancels(self):
        assert _press(b"\x1b", selected=False)[0] == "cancel"

    def test_cancel_keys_restore_the_terminal(self):
        for data in (b"q", b"\x03"):
            key, restore = _press(data)
            assert key == "cancel"
            assert restore.call_args.args[2] == "saved"

    def test_terminal_restored_on_exception(self):
        stdin = mock.Mock()
        stdin.fileno.return_value = 0
        with mock.patch.object(menu.sys, "stdin", stdin), mock.patch.object(
            menu.termios, "tcgetattr", return_value="saved"
        ), mock.patch.object(menu.tty, "setraw"), mock.patch.object(
            menu.os, "read", side_effect=KeyboardInterrupt
        ), mock.patch.object(menu.termios, "tcsetattr") as restore:
            with self.assertRaises(KeyboardInterrupt):
                menu.read_key()
        assert restore.call_args.args[2] == "saved"


class TestTtyMenus(InTempDir):
    def test_select_menu_cancel_and_none_entry(self):
        with mock.patch.object(menu, "is_tty", return_value=True):
            assert _pick_menu(["enter"]) == "a"
            assert _pick_menu(["cancel"]) is None
            assert _pick_menu(["up", "enter"], allow_none=True) is None

    def test_multi_select_menu(self):
        with mock.patch.object(menu, "is_tty", return_value=True):
            assert _multi(["space", "down", "down", "space", "enter"]) == ["a", "c"]
            assert _multi(["cancel"]) == []

    def test_sectioned_menu_starts_on_none_entry(self):
        task = Task(str(make_task("backlog", "some_task")))
        sections = [("head", [task], lambda t: "")]
        with (
            mock.patch.object(menu, "is_tty", return_value=True),
            mock.patch.object(menu, "pick_rows", return_value=[0]) as pick,
        ):
            assert sectioned_menu(sections, "none") is None
        assert pick.call_args.args[0][:3] == [("none", True), ("", False), ("head", False)]

    def test_multi_select_menu_without_tty_picks_one(self):
        with mock.patch("builtins.input", return_value="2"), contextlib.redirect_stdout(io.StringIO()):
            assert multi_select_menu(["a", "b"]) == ["b"]

    def test_all_entry_picks_every_option(self):
        with mock.patch.object(menu, "is_tty", return_value=True):
            assert _multi(["enter"], all_label="all tasks") == ["a"]
            assert _multi(["up", "enter"], all_label="all tasks") == ["a", "b", "c"]
            assert _multi(["down", "space", "up", "up", "space", "enter"], all_label="all tasks") == ["a", "b", "c"]
            assert _multi(["cancel"], all_label="all tasks") == []

    def test_all_entry_rows_come_first(self):
        with (
            mock.patch.object(menu, "is_tty", return_value=True),
            mock.patch.object(menu, "pick_rows", return_value=[2]) as pick,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            assert multi_select_menu(["a", "b"], all_label="all tasks") == ["a"]
        assert pick.call_args.args[0] == [("all tasks", True), ("", False), ("a", True), ("b", True)]
        assert pick.call_args.kwargs["start"] == 2

    def test_all_entry_hidden_with_one_option(self):
        with (
            mock.patch.object(menu, "is_tty", return_value=True),
            mock.patch.object(menu, "pick_rows", return_value=[0]) as pick,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            assert multi_select_menu(["a"], all_label="all tasks") == ["a"]
        assert pick.call_args.args[0] == [("a", True)]
        out = io.StringIO()
        with mock.patch("builtins.input", return_value=""), contextlib.redirect_stdout(out):
            assert multi_select_menu(["a"], all_label="all tasks") == ["a"]
        assert "all tasks" not in out.getvalue()

    def test_all_entry_without_tty(self):
        out = io.StringIO()
        with mock.patch("builtins.input", return_value="0") as ask, contextlib.redirect_stdout(out):
            assert multi_select_menu(["a", "b"], all_label="all tasks") == ["a", "b"]
        assert "  0. all tasks\n\n  1. a\n" in out.getvalue()
        assert ask.call_args.args[0] == "[0-3] (default 1): "
        with mock.patch("builtins.input", return_value=""), contextlib.redirect_stdout(io.StringIO()):
            assert multi_select_menu(["a", "b"], all_label="all tasks") == ["a"]
        with mock.patch("builtins.input", return_value="3"), contextlib.redirect_stdout(io.StringIO()):
            assert multi_select_menu(["a", "b"], all_label="all tasks") == []

    def test_no_all_entry_without_label(self):
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=["0", "1"]), contextlib.redirect_stdout(out):
            assert multi_select_menu(["a", "b"]) == ["a"]
        assert "0." not in out.getvalue()
        assert "between 1 and 3" in out.getvalue()


def _pick_menu(keys, **kw):
    with mock.patch.object(menu, "read_key", side_effect=keys), contextlib.redirect_stdout(io.StringIO()):
        return select_menu(["a", "b", "c"], "pick", **kw)


def _multi(keys, **kw):
    with mock.patch.object(menu, "read_key", side_effect=keys):
        with contextlib.redirect_stdout(io.StringIO()):
            return multi_select_menu(["a", "b", "c"], **kw)
