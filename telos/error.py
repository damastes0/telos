import sys
from typing import NoReturn


def report(what: str, fix: str, why: str = "") -> None:
    """Print an error in the rules.md Always 12 shape."""
    print(f"error: {what}", file=sys.stderr)
    if why:
        print(f"why: {why}", file=sys.stderr)
    print(f"fix: {fix}", file=sys.stderr)


def fail(what: str, fix: str, why: str = "") -> NoReturn:
    """Print an error in the rules.md Always 12 shape and exit 1."""
    report(what, fix, why)
    sys.exit(1)
