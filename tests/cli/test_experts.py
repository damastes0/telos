import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import InTempDir
from telos.cli import common, experts


class TestExperts(InTempDir):
    LINES = "architect: spec/experts/architect/\ndesigner: spec/experts/designer/\n"

    def setUp(self):
        super().setUp()
        Path("spec/experts/architect").mkdir(parents=True)
        Path("spec/experts.md").write_text(self.LINES)

    def experts(self, action, answers=()):
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=list(answers)), contextlib.redirect_stdout(out):
            assert experts.cmd_experts(SimpleNamespace(action=action)) == 0
        return out.getvalue()

    def test_list(self):
        out = self.experts(None)
        assert "architect: spec/experts/architect/" in out
        assert "designer: spec/experts/designer/" in out

    def test_fire_one_keeps_directory(self):
        self.experts("fire", ["2"])  # menu: All, architect, designer, None
        assert Path("spec/experts.md").read_text() == "designer: spec/experts/designer/\n"
        assert Path("spec/experts/architect").is_dir()

    def test_fire_all(self):
        self.experts("fire", ["1"])
        assert Path("spec/experts.md").read_text() == ""

    def speak(self, expert, answers=()):
        args = SimpleNamespace(action="speak", expert=expert)
        with mock.patch("builtins.input", side_effect=list(answers)), mock.patch.object(
            common.Telos, "run_skill"
        ) as run, mock.patch.object(common.Telos, "__init__", return_value=None):
            code = experts.cmd_experts(args)
        return code, run

    def test_speak_named_expert(self):
        code, run = self.speak("designer")
        assert code == 0
        run.assert_called_once_with("telos-experts-speak", "designer")

    def test_speak_unknown_expert(self):
        self.assert_error(lambda: self.speak("nobody"), "no expert nobody", "telos experts speak architect")

    def test_speak_menu_pick_and_none(self):
        _, run = self.speak(None, ["2"])
        run.assert_called_once_with("telos-experts-speak", "designer")
        code, run = self.speak(None, ["3"])
        assert code == 0
        run.assert_not_called()

    def test_speak_no_experts(self):
        Path("spec/experts.md").write_text("")
        self.assert_error(lambda: self.speak(None), "no experts yet", "telos experts hire")

    def test_fire_none_does_nothing(self):
        self.experts("fire", ["4"])
        assert Path("spec/experts.md").read_text() == self.LINES

    def test_hire_runs_skill(self):
        with mock.patch.object(common.Telos, "run_skill", return_value=0) as run_skill:
            self.experts("hire")
        run_skill.assert_called_once_with("telos-experts-hire")

    def test_hr_runs_skill(self):
        with mock.patch.object(common.Telos, "run_skill", return_value=0) as run_skill:
            self.experts("hr")
        run_skill.assert_called_once_with("telos-experts-hr")

    def test_no_experts_file(self):
        Path("spec/experts.md").unlink()
        assert self.experts(None) == ""
        assert self.experts("fire") == ""
