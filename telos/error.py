import sys


def fail(what: str, fix: str, why: str = "") -> None:
    """Print an error in the rules.md Always 12 shape and exit 1."""
    print(f"error: {what}", file=sys.stderr)
    if why:
        print(f"why: {why}", file=sys.stderr)
    print(f"fix: {fix}", file=sys.stderr)
    sys.exit(1)
