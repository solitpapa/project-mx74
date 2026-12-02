#!/usr/bin/env python3
"""B22: minimal pinned upstream 0.2.13 integration on exact B21 source.
Never overwrite the B21 UI/backend or weaken a regression assertion.
"""
import ast
import hashlib
from pathlib import Path
import subprocess
import sys
import tomllib

root=Path(sys.argv[1]).resolve()
BASE="e6aba553fcacf06268c704ac0efe3dafaf3a67f0"
TARGET="3579a7f1a56a5600496be929b1542413cdabc45a"
def git(*args):
    return subprocess.check_output(["git","-C",str(root),*args])
assert git("rev-parse","v0.2.12^{commit}").decode().strip()==BASE
assert git("rev-parse","v0.2.13^{commit}").decode().strip()==TARGET

# Verified bytes in the published B21 source archive, SHA256 7dc6c7a7a402bb16c02ddd1adf11566f9c503f6c186496193eec6d2b4fb3bc9d.
baseline={
    "waves/waves_ui/qml/Main.qml":"e8a2aace16503b485d9a6f62ddf64b2ad56299117016a15d491864a3f31b2d71",
    "waves/waves_ui/qml/SettingsPage.qml":"d02b0f0ea42e1408d93b3a824c3de1ccb39b690796249d5f0d20bed4aba4d11b",
    "waves/waves_ui/backend.py":"98368c5ead03780c8afe4d67aaef082ab6a2756950087be448c1ccbd19f8f6e3",
    "tests/test_settings_lavender_key.py":"166930ab745816b4331d62be85ff886ede0fea90b8a86ac18887e7dda894e990",
    "tests/test_custom_build10.py":"0d05cd0f24e7457a7bde0efb9ae193cc121ce52091999c6e76ab813f927e3514",
    "waves/waves_ui/__init__.py":"1df7bd320713e452b508bb4ab5d191dc32570f99562fa1d0877c72ad76146d53",
    "pyproject.toml":"73f25a3e7eef5b2bf1ef5a94c1773eb9b5b3bbefbc4998e14392a6f7a908d392",
}
def sha(p):
    return hashlib.sha256((root/p).read_bytes()).hexdigest()
for p,d in baseline.items():
    assert sha(p)==d,(p,"B21 baseline mismatch",sha(p),d)
print("PASS: seven critical B21 files exactly match released source")

changed=set(git("diff","--name-only",BASE,TARGET).decode().splitlines())
expected={"CHANGELOG.md","assets/star-history/.star-history.sig","assets/star-history/star-history-dark.svg",
"assets/star-history/star-history-light.svg","assets/star-history/star-history.png","poetry.lock",
"pyproject.toml","tests/test_settings_lavender_key.py","waves/waves_ui/__init__.py","waves/waves_ui/qml/SettingsPage.qml"}
assert changed==expected,changed
def edit(path,old,new):
    p=root/path
    s=p.read_text(encoding="utf-8")
    assert s.count(old)==1,(path,old[:120],s.count(old))
    s=s.replace(old,new,1)
    if p.suffix==".py": ast.parse(s,filename=str(p))
    p.write_text(s,encoding="utf-8")
for p in sorted(changed-{"poetry.lock","pyproject.toml","tests/test_settings_lavender_key.py","waves/waves_ui/qml/SettingsPage.qml"}):
    assert (root/p).read_bytes()==git("show",BASE+":"+p),(p,"locally changed")
    (root/p).write_bytes(git("show",TARGET+":"+p))
# Integrate the one upstream QML hunk at the exact click site. Retain the
# already-tested B20 acknowledged idle transition and B21 diagnostics.
p="waves/waves_ui/qml/SettingsPage.qml"
old='                                                                    onClicked: waves.cancelLavenderGet()'
new='                                                                    // The user\'s own x skips the bar\'s hold: the button comes back at once.\n                                                                    onClicked: { page.lavGetAt = 0; waves.cancelLavenderGet() }'
assert old in git("show",BASE+":"+p).decode()
assert new in git("show",TARGET+":"+p).decode()
edit(p,old,new)
s=(root/p).read_text()
assert 'if (want === "") {' in s and "faceHold.stop()" in s and "faceSwap.stop()" in s
p="tests/test_settings_lavender_key.py"
old='    settle(400)\n    if bar.isVisible() or not get_btn.isVisible() or q("settingsPage.lavGet") != "":\n        failures.append("the bar\'s red x did not cancel the download and bring the button back")'
new='    # About a second after DOWNLOAD: the x must not wait out the bar\'s 1.2 s hold.\n    settle(300)\n    if bar.isVisible() or not get_btn.isVisible() or q("settingsPage.lavGet") != "":\n        failures.append("the bar\'s red x did not cancel the download and bring the button back at once")'
assert old in git("show",BASE+":"+p).decode()
assert new in git("show",TARGET+":"+p).decode()
edit(p,old,new)
assert "fast cancel did not restore the idle UI and stop its worker during the hold" in (root/p).read_text()
p="pyproject.toml"
edit(p,'version = "0.2.12"\n','version = "0.2.13"\n')
for name,oldver,newver in [("certifi","2026.10.18","2026.11.20"),("filelock","4.2.1","4.3.2"),("virtualenv","21.14.13","21.15.14")]:
    edit(p,f'{name} = "=={oldver}"',f'{name} = "=={newver}"')
# B21 already resolved python-discovery 1.9.9; do not downgrade to 1.9.8.
edit(p,'virtualenv = "==21.15.14"','virtualenv = "==21.15.14"\npython-discovery = "==1.9.9"')
manifest=tomllib.loads((root/p).read_text())
assert manifest["tool"]["poetry"]["group"]["dev"]["dependencies"]["pillow"]=="==13.0.0"
assert manifest["tool"]["poetry"]["group"]["dev"]["dependencies"]["black"]=="==26.10.1"
upstream=tomllib.loads(git("show",TARGET+":poetry.lock").decode())
versions={p["name"]:p["version"] for p in upstream["package"]}
assert all(versions[n]==v for n,v in {"certifi":"2026.11.20","filelock":"4.3.2","virtualenv":"21.15.14","pillow":"13.0.0"}.items())
# Use the new upstream lock as initial resolver input, retaining explicit
# B21 custom pins and the newer python-discovery. Fresh lock + audit required.
(root/"poetry.lock").write_bytes(git("show",TARGET+":poetry.lock"))
p="waves/waves_ui/qml/Main.qml"
edit(p,'title: "Waves Custom · Build 21"','title: "Waves Custom · Build 22"')
edit(p,'" CUSTOM · BUILD 21"','" CUSTOM · BUILD 22"')
p="tests/test_custom_build10.py"
edit(p,'Waves Custom · Build 21','Waves Custom · Build 22')
edit(p,'v0.2.12 CUSTOM · BUILD 21','v0.2.13 CUSTOM · BUILD 22')
assert sha("waves/waves_ui/backend.py")==baseline["waves/waves_ui/backend.py"]
print("PASS: full 0.2.13 upstream delta classified; B21 core retained, Lavender merged, pinned dependencies updated")
