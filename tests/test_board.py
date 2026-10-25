from pathlib import Path

from telos_loader import InTempDir
from telos.board import STAGES
from telos.cli.common import Telos


class TestBoard(InTempDir):
    def test_update_creates_stage_dirs(self):
        Telos().update()
        for path in STAGES.values():
            assert Path(path, ".gitkeep").is_file(), path
