from ..config import project_path
from ..error import fail
from ..telos import Telos
from .menu import ask_yes


def cmd_project(args):
    telos = Telos()
    if args.action == "add":
        name = args.name or telos.projects.default_name(args.url)
        if args.name and telos.projects.taken(name):
            fail(f"project name {name} is taken", f"telos project add {args.url} --name <other-name>")
        while telos.projects.taken(name):
            name = input(f"Project name `{name}` is taken, enter another: ").strip()
        telos.projects.add(name, args.url, args.branch, ro=args.ro)
        telos.save()
        print(f"added project {name} ({telos.projects[name]['mode']})")
    elif args.action == "remove":
        try:
            telos.projects.check_removable(args.name)
        except ValueError as error:
            message = str(error)
            _, _, targeting = message.partition(" is targeted by: ")
            if targeting:
                fail(message, f"telos drop {targeting.split(', ')[0]}")
            fail(message, "list the projects with telos project")
        if not ask_yes(f"Remove project {args.name} and delete {project_path(args.name)}/? [y/N] "):
            print("nothing removed")
            return 1
        telos.projects.remove(args.name)
        telos.save()
    else:
        for name, project in telos.settings.projects.items():
            print(f"{name}  {project.repo}  {project.branch}  {project.mode}")
    return 0


def add_parser(sub):
    parser = sub.add_parser("project", help="list, add or remove projects")
    project_sub = parser.add_subparsers(dest="action")
    add_project = project_sub.add_parser("add", help="clone a project")
    add_project.add_argument("url")
    add_project.add_argument("branch", nargs="?", help="branch or tag")
    add_project.add_argument("--ro", action="store_true", help="pin, never pull")
    add_project.add_argument("--name", help="project name, never prompts")
    project_sub.add_parser("remove", help="remove a project").add_argument("name")
    parser.set_defaults(func=cmd_project)
