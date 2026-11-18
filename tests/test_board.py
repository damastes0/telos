from pathlib import Path

from fakes import FakeBoard
from telos_loader import InTempDir, make_src, make_task
from telos.board import STAGES, build_plan, dependencies_met, dependencies_tree
from telos.task import Task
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
        make_task("ready", "A")
        t = Telos()
        self.assert_error(
            lambda: dependencies_tree(t.board.backlog, t.board.ready),
            "task A exists in both backlog and ready",
            "board/backlog/A or board/ready/A",
        )

    def test_missing_dependency(self):
        make_task("ready", "A", dependencies=["ghost"])
        t = Telos()
        self.assert_error(
            lambda: dependencies_tree(t.board.ready),
            "dependency ghost of task A",
            "board/ready/A/dependencies.md",
        )

    def test_dependency_cycle(self):
        make_task("ready", "A", dependencies=["B"])
        make_task("ready", "B", dependencies=["A"])
        t = Telos()
        self.assert_error(
            lambda: dependencies_tree(t.board.ready),
            "dependency cycle",
            "dependencies.md",
        )

    def test_board_move_onto_existing_task(self):
        make_task("ready", "A")
        make_task("backlog", "A")
        t = Telos()
        self.assert_error(
            lambda: t.board.backlog.move(t.board.ready.task("A")),
            "cannot move A",
            "board/backlog/A",
        )


class TestBuildPlan(InTempDir):
    def setUp(self):
        super().setUp()
        make_src()
        Telos().update()
        Path("board/ready/example").mkdir(parents=True)

    def test_cross_project_dependency_waits_until_archived(self):
        Path("board/done/lib_dep").mkdir(parents=True)
        Path("board/done/lib_dep/project.md").write_text("lib\n")
        Path("board/ready/example/dependencies.md").write_text("lib_dep\n")

        plan = build_plan(Telos())
        assert [task.name for _, task in plan] == []

        # archiving removes the name from dependencies.md
        Path("board/ready/example/dependencies.md").write_text("")
        plan = build_plan(Telos())
        assert [task.name for _, task in plan] == ["example"]

    def test_dependency_on_manual_task_waits_without_crashing(self):
        Path("board/manual/urgent").mkdir(parents=True)
        Path("board/ready/example/dependencies.md").write_text("urgent\n")

        plan = build_plan(Telos())
        assert [task.name for _, task in plan] == []

    def test_blank_dependency_lines_are_ignored(self):
        Path("board/ready/example/dependencies.md").write_text("dep_a\n  \ndep_b\n\t\n")
        assert Task("board/ready/example").dependencies == ["dep_a", "dep_b"]

    def test_dependencies_met(self):
        task = Telos().board.ready.task("example")
        assert dependencies_met(Telos(), task)

        Path("board/ready/example/dependencies.md").write_text("lib_dep\n")
        task = Telos().board.ready.task("example")
        assert not dependencies_met(Telos(), task)

        Path("board/done/lib_dep").mkdir(parents=True)
        Path("board/done/lib_dep/project.md").write_text("main\n")
        assert dependencies_met(Telos(), task)


class TestBoardSeam(InTempDir):
    def test_fake_board_records_moves(self):
        Path("board/ready/example").mkdir(parents=True)
        ready = FakeBoard("ready", "board/ready")
        inprogress = FakeBoard("inprogress", "board/inprogress")
        moved = inprogress.move(ready.task("example"))
        assert inprogress.moved == ["example"]
        assert moved.path == "board/inprogress/example"
        assert ready.task("example") is None

    def test_move_refuses_when_the_target_task_exists(self):
        Path("board/ready/example").mkdir(parents=True)
        Path("board/inprogress/example").mkdir(parents=True)
        ready = FakeBoard("ready", "board/ready")
        inprogress = FakeBoard("inprogress", "board/inprogress")
        self.assert_error(
            lambda: inprogress.move(ready.task("example")),
            "already exists",
            "rename or remove board/inprogress/example",
        )
        assert Path("board/ready/example").is_dir()
        assert not Path("board/inprogress/example/example").exists()
