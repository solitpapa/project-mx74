#!/usr/bin/env python3
"""Offline verification of the fail-closed platform signature gate."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

p = Path(sys.argv[1]) / "waves/waves_ui/ffmpeg_manager.py"
nodes = [n for n in ast.walk(ast.parse(p.read_text())) if isinstance(n, ast.FunctionDef) and n.name == "_macos_verify"]
assert len(nodes) == 1
run = Mock()
env = {"Path": Path, "subprocess": SimpleNamespace(run=run)}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(p), "exec"), env)
fn = env["_macos_verify"]
for outcomes, expected in (([0, 0], True), ([1], False), ([0, 1], False)):
    run.reset_mock()
    run.side_effect = [SimpleNamespace(returncode=x) for x in outcomes]
    try:
        fn(None, Path("/fixture/ffmpeg"))
        passed = True
    except ValueError:
        passed = False
    assert passed == expected
    assert run.call_count == len(outcomes)
print("PASS: three offline signature gate cases")
