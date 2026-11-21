from ..config import PROJECTS_PATH
from ..error import fail
from ..telos import Telos


class RulesTarget:
    def __init__(self, telos: Telos, project: str):
        self.projects = telos.settings.projects
        self.project = project

    def check(self) -> None:
        if self.project not in self.projects:
            fail(f"project {self.project} is unknown: {PROJECTS_PATH} does not list it", self.fix())
        if self.projects[self.project].mode != "rw":
            fail(f"project {self.project} is read-only", self.fix())

    def fix(self) -> str:
        rw = [name for name, settings in self.projects.items() if settings.mode == "rw"]
        if not rw:
            return f"set `mode: rw` for a project in {PROJECTS_PATH}, then rerun"
        return f"telos rules {rw[0]} (rw projects: {', '.join(rw)}; list all with telos project)"


def cmd_rules(args):
    telos = Telos()
    if args.project:
        RulesTarget(telos, args.project).check()
    return telos.run_skill("telos-rules", args.project)


def add_parser(sub):
    parser = sub.add_parser("rules", help="discuss and maintain project rules")
    parser.add_argument("project", nargs="?", help="rw project whose rules to edit")
    parser.set_defaults(func=cmd_rules)
