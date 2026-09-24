import contextlib
import io
import os
import pty
import select
import sys
import time
import unittest

from telos_loader import telos


def _menu(keys, **kw):
    """Drive select_menu(["a", "b", "c"]) over a pty and return the printed result."""
    pid, fd = pty.fork()
    if pid == 0:
        print("RESULT", repr(telos.select_menu(["a", "b", "c"], "pick", **kw)), flush=True)
        os._exit(0)
    time.sleep(0.3)
    for k in keys:
        os.write(fd, k)
        time.sleep(0.1)
    out, deadline = b"", time.time() + 3
    while time.time() < deadline:
        if select.select([fd], [], [], 0.2)[0]:
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            out += data
    os.kill(pid, 9)
    os.waitpid(pid, 0)
    line = [l for l in out.decode(errors="replace").splitlines() if "RESULT" in l]
    return line[-1].split("RESULT ")[1].strip() if line else "HUNG"


class TestCli(unittest.TestCase):
    def test_skill_prompt(self):
        assert telos.Telos.skill_prompt("telos-idea") == "/telos-idea"
        assert telos.Telos.skill_prompt("telos-idea", "a cache") == "/telos-idea a cache"
        assert telos.Telos.skill_prompt("telos-prepare", "") == "/telos-prepare"

    def test_select_menu(self):
        assert _menu([b"\r"]) == "'a'"
        assert _menu([b"\x1b[B", b"\r"]) == "'b'"
        assert _menu([b"\x1b[A", b"\r"]) == "'c'"
        assert _menu([b"2"]) == "'b'"
        assert _menu([b"\x1b"], allow_none=True) == "None"
        assert _menu([b"q"], allow_none=True) == "None"

    def test_no_args_prints_help(self):
        buf = io.StringIO()
        old = sys.argv
        sys.argv = ["telos"]
        try:
            with contextlib.redirect_stdout(buf):
                assert telos.main() == 2
        finally:
            sys.argv = old
        out = buf.getvalue()
        assert "usage: telos" in out
        for cmd in ("init", "update", "idea", "prepare", "backlog", "todo", "tree", "run"):
            assert cmd in out
