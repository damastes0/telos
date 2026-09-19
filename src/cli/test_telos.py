"""Self-check: run with `python test_telos.py` (needs jinja2, yaml)."""

import importlib.machinery
import importlib.util
import os
import pty
import select
import time
import tempfile
from pathlib import Path

spec = importlib.util.spec_from_loader(
    "telos", importlib.machinery.SourceFileLoader("telos", str(Path(__file__).with_name("telos")))
)
telos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(telos)


def test_skill_prompt():
    assert telos.Telos.skill_prompt("telos-idea") == "/telos-idea"
    assert telos.Telos.skill_prompt("telos-idea", "a cache") == "/telos-idea a cache"
    assert telos.Telos.skill_prompt("telos-prepare", "") == "/telos-prepare"


def test_update_writes_skills():
    with tempfile.TemporaryDirectory() as d:
        cwd = os.getcwd()
        os.chdir(d)
        try:
            assert telos.Telos().update() == 0
            assert Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()
            assert Path(telos.SKILLS_DIR, "telos-prepare", "SKILL.md").exists()
        finally:
            os.chdir(cwd)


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


def test_select_menu():
    assert _menu([b"\r"]) == "'a'"
    assert _menu([b"\x1b[B", b"\r"]) == "'b'"
    assert _menu([b"\x1b[A", b"\r"]) == "'c'"
    assert _menu([b"2"]) == "'b'"
    assert _menu([b"\x1b"], allow_none=True) == "None"
    assert _menu([b"q"], allow_none=True) == "None"


if __name__ == "__main__":
    test_skill_prompt()
    test_update_writes_skills()
    test_select_menu()
    print("ok")
