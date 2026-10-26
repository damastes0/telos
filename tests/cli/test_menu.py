import contextlib
import io
from unittest import mock

from telos_loader import InTempDir, make_task
from telos.board import Task
from telos.cli.menu import menu_label, menu_order, say, select_menu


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
