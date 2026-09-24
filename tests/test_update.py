import json
import os
import subprocess
from pathlib import Path

from telos_loader import telos, InTempDir


class TestUpdate(InTempDir):
    def test_update_writes_skills(self):
        assert telos.Telos().update() == 0
        assert Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()
        assert Path(telos.SKILLS_DIR, "telos-prepare", "SKILL.md").exists()

    def test_update_renders_sandbox_allow(self):
        t = telos.Telos()
        t.config["sandbox"] = {"allow": ["~/venv"]}
        t.update()
        settings = json.loads(Path(".claude/settings.json").read_text())
        venv = os.path.expanduser("~/venv")
        assert settings["sandbox"]["filesystem"]["allowRead"] == [venv]
        assert settings["sandbox"]["filesystem"]["allowWrite"] == [venv]

    def test_update_skips_seeded_task_that_moved(self):
        telos.Telos().update()
        seeded = Path("board/todo/P0-telos-DOC-project_init")
        assert seeded.is_dir()
        subprocess.run(["mv", str(seeded), "board/done/"], check=True)
        telos.Telos().update()
        assert not seeded.exists()
        os.makedirs(telos.BOARD_ARCHIVE_DONE_DIR)
        subprocess.run(["mv", "board/done/P0-telos-DOC-project_init", telos.BOARD_ARCHIVE_DONE_DIR], check=True)
        telos.Telos().update()
        assert not seeded.exists()
