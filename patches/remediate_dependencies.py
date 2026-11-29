#!/usr/bin/env python3
"""Apply exact security remediation to the pinned upstream project manifest.

Run poetry lock after this step and audit the resolved environment. This script
does not bypass audit failures or change service authentication or download code.
"""
from pathlib import Path
import sys
import tomllib

root = Path(sys.argv[1])
path = root / "pyproject.toml"
source = path.read_text(encoding="utf-8")
parsed = tomllib.loads(source)
expected = sys.argv[2] if len(sys.argv) > 2 else "0.2.10"
assert expected in ("0.2.10", "0.2.11")
assert parsed["project"]["version"] == expected
pins = {}
for line in Path(__file__).with_name("security_dependency_constraints.txt").read_text().splitlines():
    line = line.strip()
    if line and not line.startswith("#"):
        key, value = line.split("==", 1)
        pins[key] = value
assert set(pins) == {"black", "certifi", "filelock", "pillow", "virtualenv"}

def replace_once(old, new):
    global source
    assert source.count(old) == 1, f"Unexpected upstream dependency: {old}"
    source = source.replace(old, new, 1)

replace_once('certifi = ">=2026.7.22"', 'certifi = "==' + pins["certifi"] + '"')
replace_once('pillow = "^12.0.0"', 'pillow = "==' + pins["pillow"] + '"')
replace_once('black = "^25.11.0"', '\n'.join(
    key + ' = "==' + pins[key] + '"' for key in ("black", "filelock", "virtualenv")))
result = tomllib.loads(source)
for key in pins:
    group = (result["tool"]["poetry"]["dependencies"] if key == "certifi"
             else result["tool"]["poetry"]["group"]["dev"]["dependencies"])
    assert group[key] == "==" + pins[key]
path.write_text(source, encoding="utf-8")
print("Applied five exact candidate security pins; lock and audit remain mandatory.")
