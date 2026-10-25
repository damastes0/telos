from .common import Telos


def cmd_rules(args):
    return Telos().run_skill("telos-rules")


def add_parser(sub):
    sub.add_parser("rules", help="discuss and maintain project rules").set_defaults(func=cmd_rules)
