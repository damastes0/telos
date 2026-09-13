#!/usr/bin/env python3
"""Self-check for the telos CLI. Run: python3 test_telos.py"""
import importlib.util
import json
import tempfile
from importlib.machinery import SourceFileLoader
from pathlib import Path

loader = SourceFileLoader("telos_cli", str(Path(__file__).parent.parent / "src" / "cli" / "telos"))
spec = importlib.util.spec_from_loader(loader.name, loader)
telos_cli = importlib.util.module_from_spec(spec)
loader.exec_module(telos_cli)


def run(args_list):
    args = telos_cli.build_parser().parse_args(args_list)
    args.func(args)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    workspace = tmp / "ws"
    project = tmp / "proj"
    project.mkdir()

    run(["init", str(workspace)])
    assert (workspace / ".telos" / "projects.json").exists()
    assert json.loads((workspace / ".telos" / "projects.json").read_text()) == []

    run(["project", "add", str(workspace), str(project)])
    projects = telos_cli.Projects(str(workspace)).list()
    assert projects == [str(project.resolve())]

    try:
        run(["project", "add", str(workspace), str(project)])
        assert False, "adding the same project twice should fail"
    except SystemExit:
        pass

    try:
        telos_cli.Projects(str(tmp / "never-inited")).list()
        assert False, "listing an uninitialized dir should fail"
    except SystemExit:
        pass

print("ok")
