#!/usr/bin/env python3
"""Port the complete, verified B15 delta onto the pinned 0.2.11 author release.
Preserve upstream changes; normalize only the two known overlapping edits before
the three-way merge, then restore their custom semantics. Fail closed on any
unreviewed conflict or unexpected loss of a custom-only path.
"""
import ast
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
BASE = "f61f617013e21ff4f3a1070d78b3953790fdfc94"
NEW = "55211f0b277eb9bf82a163ff0d2f0a86a64f80d3"
DOWNLOAD = "waves/download.py"
BACKEND = "waves/waves_ui/backend.py"
QML = "waves/waves_ui/qml/Main.qml"

def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()

def edit(path, old, new):
    p = ROOT / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path, old, s.count(old))
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=path)
    p.write_text(s, encoding="utf-8")

def commit(message):
    git("-c", "user.name=Migration build", "-c", "user.email=build@example.invalid", "commit", "-qm", message)

assert git("rev-parse", "HEAD") == BASE
assert git("rev-parse", "v0.2.11^{commit}") == NEW
git("add", "waves")
git("diff", "--cached", "--check")
custom_paths = set(git("diff", "--cached", "--name-only", BASE).splitlines())
assert len(custom_paths) == 13, custom_paths
assert {DOWNLOAD, BACKEND, QML, "waves/custom_replacements.py", "waves/lyrics.py"}.issubset(custom_paths)
commit("Record exact verified B15 delta at 0.2.10 before author update")
b15 = git("rev-parse", "HEAD")

# 0.2.11 adds Lavender immediately beside the LRCLIB import. Keep our cached
# LRCLIB fallback after the merge; no change to the new Lavender preference.
cached = "from waves.lyrics import fetch_lrclib_lyrics_cached as fetch_lrclib_lyrics, lyrics_file_choice"
uncached = "from waves.lyrics import fetch_lrclib_lyrics, lyrics_file_choice"
edit(DOWNLOAD, cached, uncached)
# 0.2.11 changes active-job duplicate acknowledgement from a boolean to the
# actual queued/running row. Retain our one-shot mode cleanup in that branch.
pop = '                getattr(self, "_custom_next_download_mode", {}).pop(str(media_id), None)\n'
edit(BACKEND, "            if dup:\n" + pop, "            if dup:\n")
git("add", DOWNLOAD, BACKEND)
commit("Normalize two reviewed overlap anchors before merging author release")

author_paths = set(git("diff", "--name-only", BASE, NEW).splitlines())
p = subprocess.run(["git", "-C", str(ROOT), "-c", "user.name=Migration build", "-c", "user.email=build@example.invalid", "merge", "--no-commit", "--no-ff", NEW],
                   text=True, capture_output=True)
print(p.stdout, p.stderr, flush=True)
if p.returncode:
    print(git("diff", "--name-only", "--diff-filter=U"), flush=True)
    subprocess.run(["git", "-C", str(ROOT), "diff", "--cc", "--"], check=False)
    raise SystemExit("Unreviewed 0.2.11 merge conflict; no automatic ours/theirs choice")
assert git("rev-parse", "MERGE_HEAD") == NEW

edit(DOWNLOAD, uncached, cached)
edit(BACKEND, "            if dup is not None:\n                # Acknowledge the click with the matching row's own state:", "            if dup is not None:\n" + pop + "                # Acknowledge the click with the matching row's own state:")

git("add", "waves")
git("diff", "--cached", "--check")
remaining = set(git("diff", "--cached", "--name-only", NEW).splitlines())
assert remaining == custom_paths, ("lost or unexpected custom paths", remaining ^ custom_paths)
for path in sorted(custom_paths - author_paths):
    # Every custom-only file must be byte-for-byte identical to the B15 commit.
    actual = (ROOT / path).read_bytes()
    expected = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{b15}:{path}"])
    assert actual == expected, ("custom-only content changed", path)
for path in remaining:
    if path.endswith(".py"):
        ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=path)

checks = {
    DOWNLOAD: ("fetch_lavender_lyrics", "fetch_lrclib_lyrics_cached as fetch_lrclib_lyrics",
               'lyrics_use_lavender', "_custom_collection_counts"),
    BACKEND: ("def findReplacements(", "_replacement.search_queries", "_replacement.candidate_pool",
              "def downloadApprovedReplacements(", "_custom_next_download_mode", 'if dup is not None:',
              'downloadState.emit(media_id, "running" if dup.get("status") == "running" else "queued")',
              "def lavenderState(", "def getLavender(", "def _first_days_reload(", "_libraryLandedHeld.connect",
              "_config_writer.flush()", 'f["child_key"] = "lyrics_use_lavender"'),
    QML: ("BUILD 15", "Waves Custom · Build 15", "customReplacementCandidateCredits",
          "customReplacementManualQuery", "modelData.candidate.artist", "coverLibState", "Popup.NoAutoClose",
          'ownGateKind === "playlist" && liveSt === "done"'),
    "waves/waves_ui/qml/SettingsPage.qml": ("LavenderSprig", "function getLavender()", "lavenderKey"),
    "waves/custom_replacements.py": ("def title_parts(", "def normalized_credits(", "def search_queries(", "def track_link("),
}
for path, needles in checks.items():
    text = (ROOT / path).read_text(encoding="utf-8")
    for needle in needles:
        assert needle in text, (path, needle)
assert tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"] == "0.2.11"
assert '0.2.11' in (ROOT / "waves/waves_ui/__init__.py").read_text()
assert (ROOT / "waves/lavender_get.py").is_file()
assert (ROOT / "waves/lyrics_lavender.py").is_file()
print(git("diff", "--cached", "--stat", NEW))
print("PASS: pinned 0.2.11 + full B15 delta, exact custom-only files preserved; reviewed overlaps reconciled.")
