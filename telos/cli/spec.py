from ..error import fail
from ..telos import SPEC_DIR, Telos


class SpecTarget:
    FILES = ("north_star", "architecture")

    def __init__(self, file: str | None):
        self.file = file

    def check(self) -> None:
        if self.file is not None and self.file not in self.FILES:
            files = f"{SPEC_DIR}/north_star.md and {SPEC_DIR}/architecture.md"
            fail(f"spec file {self.file} is unknown: telos spec discusses {files}", self.fix())

    def fix(self) -> str:
        return "telos spec north_star, telos spec architecture, or telos spec for both"


def cmd_spec(args):
    telos = Telos()
    SpecTarget(args.file).check()
    return telos.run_skill("telos-spec", args.file)


def add_parser(sub):
    parser = sub.add_parser("spec", help="rethink the north star and architecture")
    parser.add_argument("file", nargs="?", help="north_star or architecture; both when missing")
    parser.set_defaults(func=cmd_spec)
