import os
import subprocess
from pathlib import Path

from telos_loader import telos, InTempDir


class TestBoard(InTempDir):
    def test_update_creates_stage_dirs(self):
        telos.Telos().update()
        for path in telos.STAGES.values():
            assert Path(path, ".gitkeep").is_file(), path
        Path("board/todo/P0-src-BUG-x").mkdir()
        Path("board/todo/P0-src-BUG-x/description.md").touch()
        subprocess.run(["mv", "board/todo/P0-src-BUG-x", "board/inprogress/"], check=True)
        assert Path("board/inprogress/P0-src-BUG-x/description.md").exists()
        assert [t.path for t in telos.Telos().board.inprogress.tasks()] == [os.path.join(telos.STAGES["inprogress"],"P0-src-BUG-x")]
