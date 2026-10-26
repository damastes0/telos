from fakes import FakeVcs
from telos_loader import InTempDir
from telos.telos import Telos


class TestVcsSeam(InTempDir):
    def test_fake_vcs_runs_no_git(self):
        telos_obj = Telos(vcs=lambda path: FakeVcs(path, stdout=" M file\n"))
        repo = telos_obj.repo("src")
        assert not repo.is_clean()
        assert repo.commands == [("status", "--porcelain")]
