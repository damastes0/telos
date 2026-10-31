import contextlib
import io

from telos_loader import InTempDir, make_task
from telos.board import BLOCKED_FILE, DESCRIPTION_FILE
from telos.cli import tree


def tree_output():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert tree.cmd_tree(None) == 0
    return out.getvalue()


class TestTree(InTempDir):
    def test_details_and_sibling_order(self):
        make_task("backlog", "plain")
        make_task("backlog", "typed", type="bug")
        make_task("backlog", "full", type="feature", priority=1)
        make_task("backlog", "urgent", priority=0)

        assert tree_output() == (
            "backlog\n"
            "    urgent  [P0]\n"
            "    full  [P1 feature]\n"
            "    typed  [bug]\n"
            "    plain\n"
        )

    def test_dependencies_are_ordered_under_their_dependant(self):
        make_task("backlog", "zeta", priority=2)
        make_task("backlog", "alpha", priority=1)
        make_task("backlog", "beta", priority=1)
        make_task("backlog", "parent", dependencies=["zeta", "beta", "alpha"])

        assert tree_output() == (
            "backlog\n"
            "    parent\n"
            "        alpha  [P1]\n"
            "        beta  [P1]\n"
            "        zeta  [P2]\n"
        )

    def test_dependency_in_earlier_board_shows_details_and_board(self):
        make_task("done", "base", type="feature", priority=1)
        make_task("ready", "next_up", dependencies=["base"])

        assert tree_output() == (
            "done\n"
            "    base  [P1 feature]\n"
            "\n"
            "ready\n"
            "    next_up\n"
            "        base  [P1 feature] [done]\n"
        )

    def test_blocked_task_is_marked_everywhere_it_is_listed(self):
        stuck = make_task("inprogress", "stuck", type="feature", priority=1)
        (stuck / BLOCKED_FILE).write_text("# Blocked\n")
        make_task("ready", "waiting", dependencies=["stuck"])
        make_task("ready", "fine")

        assert tree_output() == (
            "inprogress\n"
            "    stuck  [P1 feature] (blocked)\n"
            "\n"
            "ready\n"
            "    fine\n"
            "    waiting\n"
            "        stuck  [P1 feature] [inprogress] (blocked)\n"
        )

    def test_manual_board_is_shown_and_can_be_a_dependency(self):
        make_task("manual", "urgent")
        make_task("backlog", "waiting", dependencies=["urgent"])

        assert tree_output() == (
            "manual\n"
            "    urgent\n"
            "\n"
            "backlog\n"
            "    waiting\n"
            "        urgent [manual]\n"
        )

    def test_empty_line_only_between_printed_boards(self):
        make_task("done", "first")
        make_task("ready", "second")
        make_task("propose", "third")

        assert tree_output() == (
            "done\n    first\n\nready\n    second\n\npropose\n    third (proposed)\n"
        )

    def test_proposal_state_tags(self):
        proposed = make_task("propose", "ready")
        (proposed / DESCRIPTION_FILE).write_text("# Ready\n")
        revisited = make_task("propose", "again")
        (revisited / DESCRIPTION_FILE).write_text("# Again\n")
        (revisited / "implementation.md").write_text("# Plan\n")
        make_task("ready", "plain")

        assert tree_output() == (
            "ready\n"
            "    plain\n"
            "\n"
            "propose\n"
            "    again (revisited)\n"
            "    ready (proposed)\n"
        )
