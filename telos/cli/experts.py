import os
from ..error import fail
from ..telos import SPEC_DIR, Telos
from .menu import select_menu


def read_experts() -> dict[str, str]:
    """Experts of spec/experts.md as {name: line}, in file order."""
    path = os.path.join(SPEC_DIR, "experts.md")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        lines = [line.rstrip("\n") for line in f if line.strip()]
    return {line.split(":", 1)[0].strip(): line for line in lines}


def cmd_experts(args):
    if args.action == "hire":
        return Telos().run_skill("telos-experts-hire")
    if args.action == "hr":
        return Telos().run_skill("telos-experts-hr")
    experts = read_experts()
    if args.action == "speak":
        name = args.expert
        if name is None:
            if not experts:
                fail("no experts yet", "run telos experts hire")
            name = select_menu(list(experts), "Choose an expert to talk to", allow_none=True)
            if name is None:
                return 0
        elif name not in experts:
            if not experts:
                fail(f"no expert {name}", "run telos experts hire")
            fail(
                f"no expert {name}",
                f"telos experts speak {next(iter(experts))}",
                why=f"experts: {', '.join(experts)}",
            )
        Telos().run_skill("telos-experts-speak", name)
        return 0
    if args.action != "fire":
        for line in experts.values():
            name, directory = line.split(":", 1)
            print(f"{name.strip()}: {directory.strip()}")
        return 0

    options = list(experts)
    if len(options) > 1:
        options = ["All", *options]
    pick = select_menu(options, "Choose an expert to fire", allow_none=True)
    if pick is None:
        return 0
    fired = list(experts) if pick == "All" else [pick]
    kept = [line for name, line in experts.items() if name not in fired]
    # the spec/experts/<expert>/ directories are kept
    with open(os.path.join(SPEC_DIR, "experts.md"), "w") as f:
        f.write("".join(f"{line}\n" for line in kept))
    print(f"fired {', '.join(fired)}; their directories are kept")
    return 0


def add_parser(sub):
    parser = sub.add_parser("experts", help="list project experts, hire or fire some")
    parser.add_argument(
        "action",
        nargs="?",
        choices=["hire", "fire", "hr", "speak"],
        help="hire: add experts; fire: pick experts to remove; "
        "hr: keep/fire/promote/demote verdicts; "
        "speak: talk to one expert; omit to list them",
    )
    parser.add_argument(
        "expert",
        nargs="?",
        help="speak: the expert to talk to; omit to pick from a menu",
    )
    parser.set_defaults(func=cmd_experts)
