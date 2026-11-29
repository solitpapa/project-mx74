#!/usr/bin/env python3
"""Reconstruct the verified old custom delta and port it onto pinned 0.2.10.
Fail closed on conflicts or unexpected paths; never take either side wholesale."""
import ast
from pathlib import Path
import subprocess
import sys

OLD = "742f8efd7b7903533a73ffa6eb85bf5ae4241c68"
NEW = "f61f617013e21ff4f3a1070d78b3953790fdfc94"
ROOT = Path(sys.argv[1]).resolve()
PATCHES = Path(__file__).resolve().parent / "patches"
EXPECTED = {
    "waves/helper/path.py", "waves/waves_ui/backend.py", "waves/download.py",
    "waves/waves_ui/updater.py", "waves/lyrics.py", "waves/custom_recovery.py",
    "waves/custom_replacements.py", "waves/missing_tracks.py",
    "waves/waves_ui/qml/Main.qml", "waves/ownership.py",
    "waves/waves_ui/manifest.py", "waves/waves_ui/qml/SettingsPage.qml",
    "waves/waves_ui/diagnostics.py",
}

def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()

def edit(path, old, new):
    p = ROOT / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, f"Unexpected migration anchor: {path}: {old[:100]}"
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")

assert git("rev-parse", "HEAD") == OLD
assert git("rev-parse", "v0.2.10^{commit}") == NEW
for name in ("patch_waves", "patch_queue", "patch_stability", "patch_lyrics_cache",
             "patch_recovery", "patch_efficiency", "patch_crash_stability",
             "patch_build6", "patch_build7", "patch_build8", "patch_build9"):
    subprocess.run([sys.executable, str(PATCHES / (name + ".py")), str(ROOT)], check=True)
git("add", "waves")
git("diff", "--cached", "--check")
assert set(git("diff", "--cached", "--name-only").splitlines()) == EXPECTED
# Author's per-token filename/folder logic and legacy filename detection win.
git("restore", "--source=HEAD", "--staged", "--worktree", "waves/helper/path.py")
git("-c", "user.name=Migration build", "-c", "user.email=build@example.invalid",
    "commit", "-qm", "Reconstruct 0.2.9 Custom delta without duplicate naming implementation")
custom = git("rev-parse", "HEAD")
git("checkout", "--detach", NEW)
print(git("-c", "user.name=Migration build", "-c", "user.email=build@example.invalid",
          "merge", "--no-commit", "--no-ff", custom))
assert not git("diff", "--name-only", "--diff-filter=U")

# Preserve the additional mixed Various Artists credit edge case from Custom.
# Do not replace upstream 0.2.10 format_path_media or its primary-only option.
edit("waves/helper/path.py", '''        # Otherwise use track artists as before
        if hasattr(media, "artists"):
            return name_builder_artist(media, delimiter=delimiter_artist)
        elif hasattr(media, "artist"):
            return media.artist.name
''', '''        # Custom: ignore generic compilation credit only with real credits.
        artists = getattr(media, "artists", None) or []
        actual = [a for a in artists
                  if getattr(a, "name", "").strip().casefold() != "various artists"]
        if actual:
            return delimiter_artist.join(a.name for a in actual)
        if artists:
            return name_builder_artist(media, delimiter=delimiter_artist)
        primary = getattr(media, "artist", None)
        if primary is not None:
            return getattr(primary, "name", "") or ""
''')
edit("waves/waves_ui/qml/Main.qml", '    title: "Waves Custom · Build 11 R2"\n',
     '    title: "Waves Custom · Build 14"\n')
edit("waves/waves_ui/qml/Main.qml", '" CUSTOM · BUILD 11 R2"', '" CUSTOM · BUILD 14"')

# History pagination: recheck after the previous page has been applied.
edit("waves/waves_ui/qml/Main.qml", "            root.historyReady = true\n        }\n        // One entry was written, or (\"\") the list was cleared.", "            root.historyReady = true\n            // A layout or scroll event may have happened while the previous\n            // request was busy. Re-evaluate once after the model/layout update.\n            // The existing near-end and in-flight guards prevent duplicate loads.\n            Qt.callLater(function() {\n                if (root.historyShown) root.libMaybeLoadMore(libHistoryList, \"history\")\n            })\n        }\n        // One entry was written, or (\"\") the list was cleared.")

# History performance: batch insert emits one Qt rowsInserted notification
# instead of one per row (Qt 6.11.3 QQmlListModel::append supports JS arrays).
# Keep the in-flight flag set throughout model mutation to prevent reentrant
# pagination from contentHeightChanged. Re-evaluate only after the commit.
edit("waves/waves_ui/qml/Main.qml",
     '            if (root.libraryCategory === "history") root.libLoadingMore = false\n            if (offset === 0)',
     '            if (root.libraryCategory === "history") root.libLoadingMore = true\n            if (offset === 0)')
edit("waves/waves_ui/qml/Main.qml",
     '                root.appendPlain(libHistoryModel, items.filter(function(it) { return !have[it.id] }))',
     '                var additions = items.filter(function(it) { return !have[it.id] })\n                if (additions.length) {\n                    root.historyPendingRows = additions\n                    root.historyPendingMore = more\n                    root.libCatHasMore["history"] = true\n                    historyPageCommit.start()\n                    return\n                }')
edit("waves/waves_ui/qml/Main.qml",
     '            root.historyReady = true\n            // A layout or scroll event',
     '            root.historyReady = true\n            if (root.libraryCategory === "history") root.libLoadingMore = false\n            // A layout or scroll event')
# Pace model updates across separate event-loop turns. Cancel pending rows
# when the filter/reset requests page zero. The history-specific guard also
# prevents a navigation away/back from accidentally starting a second page.
edit("waves/waves_ui/qml/Main.qml",
     '    property bool historyReady: false\n',
     '''    property bool historyReady: false
    property var historyPendingRows: []
    property bool historyPendingMore: false
    Timer {
        id: historyPageCommit
        interval: 16
        repeat: true
        onTriggered: {
            var pending = root.historyPendingRows
            if (pending.length) {
                var chunk = pending.slice(0, 8)
                root.historyPendingRows = pending.slice(8)
                libHistoryModel.append(chunk)
            }
            if (!root.historyPendingRows.length) {
                stop()
                // Publish end-of-list only after ALL rows of the page exist.
                root.libCatHasMore["history"] = root.historyPendingMore
                root.historyReady = true
                if (root.libraryCategory === "history") root.libLoadingMore = false
                Qt.callLater(function() {
                    if (root.historyShown) root.libMaybeLoadMore(libHistoryList, "history")
                })
            }
        }
    }
''')
edit("waves/waves_ui/qml/Main.qml",
     '    function historyLoad(offset, limit) { waves.loadHistory(offset, historyKind, historyOldest, limit || 0, historyQuery.trim()) }',
     '''    function historyLoad(offset, limit) {
        if (offset === 0) {
            historyPageCommit.stop()
            historyPendingRows = []
            historyPendingMore = false
        }
        waves.loadHistory(offset, historyKind, historyOldest, limit || 0, historyQuery.trim())
    }''')
edit("waves/waves_ui/qml/Main.qml",
     '        if (cat !== root.libraryCategory || !root.libCatHasMore[cat] || root.libLoadingMore) return\n',
     '        if (cat !== root.libraryCategory || !root.libCatHasMore[cat] || root.libLoadingMore) return\n        if (cat === "history" && (historyPageCommit.running || root.historyPendingRows.length)) return\n')
# Only history delegates are affected; no catalogue paging changes.
edit("waves/waves_ui/qml/Main.qml",
     '                    cat: "history"; model: libHistoryModel\n                    delegate: HistoryRow {',
     '                    cat: "history"; model: libHistoryModel\n                    cacheBuffer: 320\n                    delegate: HistoryRow {')

# Build 14: original-version suffix and reordered full credits; no extra calls.
edit("waves/custom_replacements.py", "def match(source, candidate):\n    \"\"\"Strict title/credit, known close duration, no contradictory ISRC.\n    Matching catalogue fields are evidence, not proof of identical audio.\"\"\"\n    if not source.get(\"id\") or not candidate.get(\"id\") or source[\"id\"] == candidate[\"id\"]:\n        return False\n    if not norm(source.get(\"title\")) or not norm(source.get(\"artist\")):\n        return False\n    if norm(source[\"title\"]) != norm(candidate.get(\"title\")):\n        return False\n    if norm(source[\"artist\"]) != norm(candidate.get(\"artist\")):\n        return False\n    a, b = seconds(source.get(\"duration\")), seconds(candidate.get(\"duration\"))\n    if not a or not b or abs(a-b) > 2:\n        return False\n    x, y = source.get(\"isrc\"), candidate.get(\"isrc\")\n    return not (x and y and norm(x) != norm(y))\n", "def title_key(value):\n    \"\"\"Ignore ONLY an explicit original-version suffix, never named mixes.\"\"\"\n    title = norm(value)\n    for suffix in (\"(original mix)\", \"(original version)\", \"(original)\",\n                   \"[original mix]\", \"[original version]\", \"[original]\"):\n        if title.endswith(\" \" + suffix):\n            return title[:-len(suffix)].strip()\n    return title\n\ndef artist_key(value):\n    # Catalogue credits are joined by comma+space by name_builder_artist.\n    # Do not split ampersands, 'feat.' or other parts of a credited name.\n    return frozenset(norm(a) for a in str(value or \"\").split(\", \") if norm(a))\n\ndef rejection_reason(source, candidate):\n    if not source.get(\"id\") or not candidate.get(\"id\") or source[\"id\"] == candidate[\"id\"]:\n        return \"same-or-missing-id\"\n    if not title_key(source.get(\"title\")) or title_key(source.get(\"title\")) != title_key(candidate.get(\"title\")):\n        return \"title-or-version\"\n    if not artist_key(source.get(\"artist\")) or artist_key(source.get(\"artist\")) != artist_key(candidate.get(\"artist\")):\n        return \"artist-credits\"\n    a, b = seconds(source.get(\"duration\")), seconds(candidate.get(\"duration\"))\n    if not a or not b or abs(a-b) > 2:\n        return \"duration\"\n    x, y = norm(source.get(\"isrc\")), norm(candidate.get(\"isrc\"))\n    if x and y and x != y:\n        return \"isrc-conflict\"\n    return \"\"\n\ndef match(source, candidate):\n    \"\"\"Conservative metadata match, still requiring individual approval.\"\"\"\n    return not rejection_reason(source, candidate)\n\ndef search_query(source):\n    # Keep one bounded catalogue lookup per source. Use the neutral title\n    # and first credit rather than requiring every compilation credit in\n    # the search string; the full set is still checked before approval.\n    title = str(source.get(\"title\") or \"\").strip()\n    for suffix in (\"(original mix)\", \"(original version)\", \"(original)\",\n                   \"[original mix]\", \"[original version]\", \"[original]\"):\n        if title.casefold().endswith(\" \" + suffix):\n            title = title[:-len(suffix)].strip()\n            break\n    artist = str(source.get(\"artist\") or \"\").split(\", \", 1)[0].strip()\n    return (title + \" \" + artist).strip()[:99]\n\ndef rank(source, candidate):\n    # Identical known ISRC and duration take precedence, then exact title.\n    x, y = norm(source.get(\"isrc\")), norm(candidate.get(\"isrc\"))\n    return (0 if x and x == y else 1,\n            abs(seconds(source.get(\"duration\")) - seconds(candidate.get(\"duration\"))),\n            0 if norm(source.get(\"title\")) == norm(candidate.get(\"title\")) else 1)\n\n")
edit("waves/waves_ui/backend.py", "                    result = session.search((source[\"title\"] + \" \" + source[\"artist\"])[:99],\n                                            models=[Track], limit=10)", "                    result = session.search(_replacement.search_query(source),\n                                            models=[Track], limit=20)")
edit("waves/waves_ui/backend.py", "                    for track in result.get(\"tracks\") or []:\n                        candidate = self._replacement_description(track)\n                        if _replacement.match(source, candidate):\n                            candidates.setdefault(candidate[\"id\"], candidate)", "                    rejected = {}\n                    for track in result.get(\"tracks\") or []:\n                        candidate = self._replacement_description(track)\n                        reason = _replacement.rejection_reason(source, candidate)\n                        if not reason:\n                            candidates.setdefault(candidate[\"id\"], candidate)\n                        else:\n                            rejected[reason] = rejected.get(reason, 0) + 1\n                    logger.info(\"Replacement review: %d candidates, rejection counts=%s\",\n                                len(candidates), rejected)")
edit("waves/waves_ui/backend.py", "                        for candidate in list(candidates.values())[:_replacement.CANDIDATES]:", "                        ordered = sorted(candidates.values(), key=lambda c: (\n                            0 if prior and prior[\"id\"] == c[\"id\"] else 1, _replacement.rank(source, c)))\n                        for candidate in ordered[:_replacement.CANDIDATES]:")

# Build 14: collection path accounting, no I/O and no skip-policy changes.
edit("waves/download.py", "class CustomFlacMismatch(ValueError):", "def _custom_collection_counts(items, result_paths):\n    \"\"\"Count positions and distinct returned paths, without filesystem I/O.\n\n    Paths were checked by the individual item jobs. This is an accounting\n    snapshot, not a fresh physical disk audit or proof of audio identity.\n    \"\"\"\n    ids = [str(getattr(item, \"id\", \"\") or \"\") for item in items]\n    known = [tid for tid in ids if tid]\n    paths = [pathlib.Path(path).absolute() for path in result_paths if path]\n    unique = set(paths)\n    return {\n        \"positions\": len(ids),\n        \"known_ids\": len(known),\n        \"unique_ids\": len(set(known)),\n        \"duplicate_id_positions\": len(known) - len(set(known)),\n        \"returned_paths\": len(paths),\n        \"unique_paths\": len(unique),\n        \"shared_path_positions\": len(paths) - len(unique),\n        \"positions_without_path\": max(0, len(ids) - len(paths)),\n        \"destination_dirs\": len({path.parent for path in unique}),\n    }\n\n\nclass CustomFlacMismatch(ValueError):")
edit("waves/download.py", "        # Create playlist file if requested.\n        self._playlist_for_collection(media, file_name_relative, result_paths)", "        # Report position/path reconciliation without extra disk or network reads.\n        # Repeated playlist positions can legitimately refer to the same file.\n        counts = _custom_collection_counts(items, result_paths)\n        if counts[\"positions_without_path\"] or counts[\"shared_path_positions\"] or counts[\"duplicate_id_positions\"]:\n            self.fn_logger.warning(f\"Collection accounting (paths at completion, not disk scan): {counts}\")\n        else:\n            self.fn_logger.info(f\"Collection accounting (paths at completion, not disk scan): {counts}\")\n\n        # Create playlist file if requested.\n        self._playlist_for_collection(media, file_name_relative, result_paths)")

# Build 14: full artist credits in the queue ledger; no additional network requests.
edit("waves/waves_ui/backend.py", "                        \"title\": name_builder_title(tr),\n                        \"duration\": _fmt_duration(getattr(tr, \"duration\", 0)),\n                        # The catalog's advertised ceiling", "                        \"title\": name_builder_title(tr),\n                        \"artist\": _track_detail(tr)[\"artist\"],\n                        \"duration\": _fmt_duration(getattr(tr, \"duration\", 0)),\n                        # The catalog's advertised ceiling")
edit("waves/waves_ui/backend.py", "                        **entry,\n                        \"status\": st.get(\"status\", \"pending\"),\n                        \"pct\": float(st.get(\"pct\", 0.0)),", "                        **entry,\n                        \"artist\": entry.get(\"artist\") or st.get(\"artist\", \"\"),\n                        \"status\": st.get(\"status\", \"pending\"),\n                        \"pct\": float(st.get(\"pct\", 0.0)),")
for _ in range(2):
    # Registry-only and extra rows both need credits.
    p = ROOT / "waves/waves_ui/backend.py"
    s = p.read_text(encoding="utf-8")
    assert s.count("                        \"title\": st.get(\"title\", \"\"),\n                        \"duration\": st.get(\"duration\", \"\"),\n                        \"status\": st.get(\"status\", \"pending\"),") == 2 - _
    p.write_text(s.replace("                        \"title\": st.get(\"title\", \"\"),\n                        \"duration\": st.get(\"duration\", \"\"),\n                        \"status\": st.get(\"status\", \"pending\"),", "                        \"title\": st.get(\"title\", \"\"),\n                        \"artist\": st.get(\"artist\", \"\"),\n                        \"duration\": st.get(\"duration\", \"\"),\n                        \"status\": st.get(\"status\", \"pending\"),", 1), encoding="utf-8")
edit("waves/waves_ui/backend.py", "                \"status\": \"skipped\",\n            }\n            if detail:\n                event[\"owned\"]", "                \"status\": \"skipped\",\n                **_track_detail(media),\n            }\n            if detail:\n                event[\"owned\"]")
edit("waves/waves_ui/qml/Main.qml", "                    if (row.owned) copy[i].owned = row.owned\n                    found = true", "                    if (row.owned) copy[i].owned = row.owned\n                    if (row.artist && !copy[i].artist) copy[i].artist = row.artist\n                    found = true")
edit("waves/waves_ui/qml/Main.qml", "            if (!found) copy.push({ id: row.id, num: copy.length + 1, title: row.title,\n                                    duration: row.duration,", "            if (!found) copy.push({ id: row.id, num: copy.length + 1, title: row.title,\n                                    artist: row.artist || \"\", duration: row.duration,")
edit("waves/waves_ui/qml/Main.qml", "                                            objectName: \"qTrackTitle\"\n                                            textFormat: Text.PlainText\n                                            text: td.title || \"\"", "                                            objectName: \"qTrackTitle\"\n                                            textFormat: Text.PlainText\n                                            text: root.queueLedgerLabel(td.artist, td.title)\n                                            ToolTip.visible: ledgerTitleHover.hovered && truncated\n                                            ToolTip.text: text\n                                            HoverHandler { id: ledgerTitleHover }")
edit("waves/waves_ui/qml/Main.qml", "    function queueTrackTier(delivered, status, target, expected) {", "    function queueLedgerLabel(artist, title) {\n        return artist ? artist + (title ? \" - \" + title : \"\") : (title || \"\")\n    }\n    function queueTrackTier(delivered, status, target, expected) {")

# Build 14: review additional/missing guest credits and duration differences.
edit("waves/custom_replacements.py", "def rejection_reason(source, candidate):", "def compatible_credits(source, candidate):\n    a, b = artist_key(source.get(\"artist\")), artist_key(candidate.get(\"artist\"))\n    if not a or not b:\n        return False\n    # A missing/added guest is compatible; distinct guest sets may also be\n    # reviewed if the first credited artist agrees. Never match disjoint acts.\n    first_a = norm(str(source.get(\"artist\") or \"\").split(\", \", 1)[0])\n    first_b = norm(str(candidate.get(\"artist\") or \"\").split(\", \", 1)[0])\n    return a <= b or b <= a or (first_a == first_b and first_a in a & b)\n\ndef rejection_reason(source, candidate):")
edit("waves/custom_replacements.py", "    if not artist_key(source.get(\"artist\")) or artist_key(source.get(\"artist\")) != artist_key(candidate.get(\"artist\")):\n        return \"artist-credits\"", "    if not compatible_credits(source, candidate):\n        return \"artist-credits\"")
edit("waves/custom_replacements.py", "    if not a or not b or abs(a-b) > 2:", "    if not a or not b or abs(a-b) > 5:")
edit("waves/custom_replacements.py", "def rank(source, candidate):\n    # Identical known ISRC and duration take precedence, then exact title.\n    x, y = norm(source.get(\"isrc\")), norm(candidate.get(\"isrc\"))\n    return (0 if x and x == y else 1,\n            abs(seconds(source.get(\"duration\")) - seconds(candidate.get(\"duration\"))),\n            0 if norm(source.get(\"title\")) == norm(candidate.get(\"title\")) else 1)\n", "def review_level(source, candidate):\n    if not match(source, candidate):\n        return 3\n    changed = artist_key(source.get(\"artist\")) != artist_key(candidate.get(\"artist\"))\n    delta = abs(seconds(source.get(\"duration\")) - seconds(candidate.get(\"duration\")))\n    return int(changed) + int(delta > 2)\n\ndef review_note(source, candidate):\n    level = review_level(source, candidate)\n    if level == 3:\n        return \"Not eligible\"\n    notes = [(\"HIGH MATCH\", \"LIKELY MATCH\", \"POSSIBLE MATCH\")[level]]\n    if artist_key(source.get(\"artist\")) != artist_key(candidate.get(\"artist\")):\n        notes.append(\"credits differ\")\n    delta = seconds(candidate.get(\"duration\")) - seconds(source.get(\"duration\"))\n    notes.append(f\"duration {delta:+d}s\")\n    x, y = norm(source.get(\"isrc\")), norm(candidate.get(\"isrc\"))\n    notes.append(\"ISRC agrees\" if x and x == y else \"ISRC unconfirmed\")\n    return \" | \".join(notes)\n\ndef rank(source, candidate):\n    x, y = norm(source.get(\"isrc\")), norm(candidate.get(\"isrc\"))\n    return (0 if x and x == y else 1, review_level(source, candidate),\n            abs(seconds(source.get(\"duration\")) - seconds(candidate.get(\"duration\"))),\n            0 if norm(source.get(\"title\")) == norm(candidate.get(\"title\")) else 1)\n")
edit("waves/waves_ui/backend.py", "\"note\": \"ISRC agrees\" if source[\"isrc\"] and candidate[\"isrc\"] else \"ISRC not confirmed\"", "\"note\": _replacement.review_note(source, candidate)")
edit("waves/waves_ui/backend.py", "                    logger.info(\"Replacement review: %d candidates, rejection counts=%s\",\n                                len(candidates), rejected)", "                    logger.info(\"Replacement review source=%s: %d candidates, rejection counts=%s\",\n                                source[\"id\"], len(candidates), rejected)")

# A completed playlist is a historical run, not a proof of current membership.
# Keep the done badge but allow a fresh explicit request even when ownership
# is cold, partial, or invalidated. Running/preparing/queued remain guarded.
edit("waves/waves_ui/qml/Main.qml",
     '        readonly property bool canRedownload: (liveSt === "" || liveSt === "done") && owned && ownGateKind !== "" && mediaId !== ""',
     '        readonly property bool canRedownload: (liveSt === "" || liveSt === "done") && owned && ownGateKind !== "" && mediaId !== ""\n            || (ownGateKind === "playlist" && liveSt === "done" && mediaId !== "")')
# The existing playlist download engine enumerates .tracks/.items on each job;
# no additional polling, requests, or restart are needed. Do not cache those
# results for a new job or relax the active-job duplicate guard.
git("add", "waves")
git("diff", "--cached", "--check")
paths = set(git("diff", "--cached", "--name-only", NEW).splitlines())
assert paths == EXPECTED, f"Unexpected custom delta: {paths ^ EXPECTED}"
for path in sorted(paths):
    if path.endswith(".py"):
        ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=path)

# Check critical upstream 0.2.10 features and Custom fixes survived the merge.
checks = {
    "waves/helper/path.py": ("primary_artist_only_in_filename", "legacy_filename_artist", "actual = [a for a in artists"),
    "waves/download.py": ("_keep_album_artist_file_name", "CustomFlacMismatch"),
    "waves/ownership.py": ("def record_history(", "self._shared_reads = True"),
    "waves/waves_ui/backend.py": ("def _history_settle(", 'row["saved_at"]', "_custom_track_rollups",
                                   "def findReplacements(", "_custom_destination_only", "def downloadApprovedReplacements("),
    "waves/waves_ui/qml/Main.qml": ("Popup.NoAutoClose", "approvedBySource", "customBuildVersion",
                                   "BUILD 14", "property bool supportNoteEnabled: false", "customReplacementList"),
    "waves/waves_ui/diagnostics.py": ("def note_frame(", "waves_cpu=", "frames_slow="),
}
for path, needles in checks.items():
    s = (ROOT / path).read_text(encoding="utf-8")
    for needle in needles:
        assert needle in s, f"Migration lost {needle}: {path}"
s = (ROOT / "waves/waves_ui/diagnostics.py").read_text(encoding="utf-8")
assert "faulthandler.dump_traceback_later(" not in s
assert "faulthandler.cancel_dump_traceback_later(" not in s
assert 'version = "0.2.10"' in (ROOT / "pyproject.toml").read_text()
print(git("diff", "--cached", "--stat", NEW))
print("PASS: pinned 0.2.10 selective merge, 13 custom paths, Python syntax and critical feature checks")
