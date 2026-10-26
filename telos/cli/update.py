from ..telos import Telos
from .common import add_agents, detect_agents


def cmd_update(args):
    telos = Telos()
    detected = detect_agents()
    # agents installed since init are added; an existing default is kept
    add_agents(telos, detected)
    if detected and not telos.config["agent"].get("default"):
        telos.config["agent"]["default"] = detected[0]
    telos.save()
    return telos.update()


def add_parser(sub):
    sub.add_parser("update", help="update telos templates").set_defaults(func=cmd_update)
