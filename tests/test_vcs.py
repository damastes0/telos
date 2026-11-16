import subprocess

from telos.vcs import Vcs
from telos_loader import InTempDir


class TestVcs(InTempDir):
    def test_is_clean_sees_untracked_file_in_real_repo(self):
        subprocess.run(["git", "init", "-q", "src"], check=True)
        repo = Vcs("src")
        assert repo.is_clean()
        open("src/file", "w").close()
        assert not repo.is_clean()
