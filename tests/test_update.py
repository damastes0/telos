import json
import os
from pathlib import Path

from telos_loader import telos, InTempDir


class TestUpdate(InTempDir):
    def test_update_writes_skills(self):
        assert telos.Telos().update() == 0
        assert Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()
        assert Path(telos.SKILLS_DIR, "telos-propose", "SKILL.md").exists()

    def test_update_renders_sandbox_allow(self):
        t = telos.Telos()
        t.config["sandbox"] = {"allow": ["~/venv"]}
        t.update()
        settings = json.loads(Path(".claude/settings.json").read_text())
        venv = os.path.expanduser("~/venv")
        assert settings["sandbox"]["filesystem"]["allowRead"] == [venv]
        assert settings["sandbox"]["filesystem"]["allowWrite"] == [venv]

    def test_update_migrates_prepare(self):
        Path(".telos.yaml").write_text(
            "agent:\n  model: sonnet\nboards:\n  prepare:\n    model: opus\n"
        )
        Path("board/prepare/FEAT-x").mkdir(parents=True)
        Path("board/prepare/FEAT-x/description.md").write_text("x")
        Path("board/prepare/FEAT-keep").mkdir(parents=True)
        Path("board/propose/FEAT-keep").mkdir(parents=True)
        Path(".claude/skills/telos-prepare").mkdir(parents=True)
        Path(".claude/skills/telos-prepare/SKILL.md").write_text("old")
        Path("spec/steps").mkdir(parents=True)
        Path("spec/steps/prepare.md").write_text("hook")

        assert telos.Telos().update() == 0

        assert Path("board/propose/FEAT-x/description.md").exists()
        assert not Path("board/prepare/FEAT-x").exists()
        # a task already in propose is skipped, so prepare/ stays with it
        assert Path("board/prepare/FEAT-keep").is_dir()
        assert not Path(telos.SKILLS_DIR, "telos-prepare").exists()
        assert Path("spec/steps/propose.md").read_text() == "hook"
        assert not Path("spec/steps/prepare.md").exists()
        boards = telos.Telos().config["boards"]
        assert boards["propose"]["model"] == "opus"
        assert "prepare" not in boards

        assert telos.Telos().update() == 0
