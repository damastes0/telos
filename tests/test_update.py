import json
import os
from pathlib import Path

from telos_loader import telos, InTempDir


class TestUpdate(InTempDir):
    def test_update_writes_skills(self):
        assert telos.Telos().update() == 0
        assert Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()
        assert Path(telos.SKILLS_DIR, "telos-propose", "SKILL.md").exists()
        assert Path(telos.SKILLS_DIR, "telos-run", "SKILL.md").exists()

    def test_update_renders_sandbox_allow(self):
        t = telos.Telos()
        t.config["sandbox"] = {"allow": ["~/venv"]}
        t.update()
        settings = json.loads(Path(".claude/settings.json").read_text())
        venv = os.path.expanduser("~/venv")
        assert settings["sandbox"]["filesystem"]["allowRead"] == [venv]
        assert settings["sandbox"]["filesystem"]["allowWrite"] == [venv]

    def test_update_removes_stale_skills(self):
        stale = Path(telos.SKILLS_DIR, "telos-gone", "SKILL.md")
        mine = Path(telos.SKILLS_DIR, "mine", "SKILL.md")
        for path in (stale, mine):
            path.parent.mkdir(parents=True)
            path.write_text("x")
        telos.Telos().update()
        assert not stale.parent.exists()
        assert mine.exists()
        assert Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()
