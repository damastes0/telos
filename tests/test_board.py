from pathlib import Path

from telos_loader import telos, InTempDir


class TestBoard(InTempDir):
    def test_update_creates_stage_dirs(self):
        telos.Telos().update()
        for path in telos.STAGES.values():
            assert Path(path, ".gitkeep").is_file(), path
