import contextlib
import io
from pathlib import Path
from unittest import mock

from telos_loader import InTempDir, make_task
from telos.config import PROJECTS_PATH
from telos.task import DESCRIPTION_FILE, PROJECT_FILE, Task
from telos.telos import Telos
from telos.cli import menu
from telos.cli.menu import menu_label, menu_order, multi_select_menu, pick_rows, say, sectioned_menu, select_menu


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

    def test_multi_ticks_in_menu_order(self):
        keys = ["down", "down", "space", "up", "up", "space", "enter"]
        assert _pick(keys, ROWS, multi=True) == [1, 3]
        assert _pick(["down", "enter"], ROWS, multi=True) == [2]

    def test_space_does_nothing_in_single_mode(self):
        assert _pick(["space", "enter"], ROWS) == [1]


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

    def test_multi_select_menu_without_tty_picks_one(self):
        with mock.patch("builtins.input", return_value="2"), contextlib.redirect_stdout(io.StringIO()):
            assert multi_select_menu(["a", "b"]) == ["b"]


def _pick_menu(keys, **kw):
    with mock.patch.object(menu, "read_key", side_effect=keys), contextlib.redirect_stdout(io.StringIO()):
        return select_menu(["a", "b", "c"], "pick", **kw)


def _multi(keys):
    with mock.patch.object(menu, "read_key", side_effect=keys):
        with contextlib.redirect_stdout(io.StringIO()):
            return multi_select_menu(["a", "b", "c"])
