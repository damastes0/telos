from pathlib import Path

from telos_loader import InTempDir, make_src, make_task
from telos.board import STAGES, build_plan, dependencies_met, dependencies_tree
from telos.telos import Telos


class TestBoard(InTempDir):
    def test_update_creates_stage_dirs(self):
        Telos().update()
        for path in STAGES.values():
            assert Path(path, ".gitkeep").is_file(), path


class TestDependencyErrors(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()

    def test_duplicate_task_in_two_boards(self):
        make_task("backlog", "A")
        make_task("todo", "A")
        t = Telos()
        self.assert_error(
            lambda: dependencies_tree(t.board.backlog, t.board.todo),
            "task A exists in both backlog and todo",
            "board/backlog/A or board/todo/A",
        )

    def test_missing_dependency(self):
        make_task("todo", "A", dependencies=["ghost"])
        t = Telos()
        self.assert_error(
            lambda: dependencies_tree(t.board.todo),
            "dependency ghost of task A",
            "board/todo/A/dependencies.md",
        )

    def test_dependency_cycle(self):
        make_task("todo", "A", dependencies=["B"])
        make_task("todo", "B", dependencies=["A"])
        t = Telos()
        self.assert_error(
            lambda: dependencies_tree(t.board.todo),
            "dependency cycle",
            "dependencies.md",
        )

    def test_board_move_onto_existing_task(self):
        make_task("todo", "A")
        make_task("backlog", "A")
        t = Telos()
        self.assert_error(
            lambda: t.board.backlog.move(t.board.todo.task("A")),
            "cannot move A",
            "board/backlog/A",
        )


class TestBuildPlan(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()
        Path("board/todo/example").mkdir(parents=True)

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

    def test_dependencies_met(self):
        task = Telos().board.todo.task("example")
        assert dependencies_met(Telos(), task)

        Path("board/todo/example/dependencies.md").write_text("lib_dep\n")
        task = Telos().board.todo.task("example")
        assert not dependencies_met(Telos(), task)

        Path("board/done/lib_dep").mkdir(parents=True)
        Path("board/done/lib_dep/project.md").write_text("src\n")
        assert dependencies_met(Telos(), task)
