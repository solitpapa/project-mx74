#!/usr/bin/env python3
"""Build 18: explicit playlist changes and missing-track metadata, after B16."""
import ast
import shutil
import sys
from pathlib import Path
root = Path(sys.argv[1])
here = Path(__file__).resolve().parent
def edit(path, old, new, n=1):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == n, (path, old[:120], s.count(old), n)
    s = s.replace(old, new)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")

shutil.copyfile(here / "custom_playlist_edits.py", root / "waves/custom_playlist_edits.py")
backend = "waves/waves_ui/backend.py"
edit(backend, "from waves import custom_replacements as _replacement\n", "from waves import custom_replacements as _replacement\nfrom waves import custom_playlist_edits as _playlist_edit\nfrom tidalapi.playlist import UserPlaylist\n")
edit(backend, '_TRACK_DETAIL_KEYS = ("artist", "album", "isrc", "kind")', '_TRACK_DETAIL_KEYS = ("artist", "album", "isrc", "kind", "version")')
edit(backend, '''        "artist": str(artist),
        "album": album if isinstance(album, str) else "",''', '''        **_playlist_edit.metadata(media),
        "artist": str(artist),
        "album": album if isinstance(album, str) else "",''')
edit(backend, '''        else:
            row["status"] = ev["status"]
            if ev.get("refusal_reason"):''', '''        else:
            row["status"] = ev["status"]
            row.update(_playlist_edit.merge_metadata(row, ev))
            if ev.get("refusal_reason"):''')
edit(backend, '''                        "artist": _track_detail(tr)["artist"],
                        "duration": _fmt_duration(getattr(tr, "duration", 0)),''', '''                        **_track_detail(tr),
                        "duration": _fmt_duration(getattr(tr, "duration", 0)),''')
edit(backend, '''                        **entry,
                        "artist": entry.get("artist") or st.get("artist", ""),''', '''                        **entry,
                        **_playlist_edit.merge_metadata(st, entry),
                        "artist": entry.get("artist") or st.get("artist", ""),''')
edit(backend, '''                        "title": st.get("title", ""),
                        "artist": st.get("artist", ""),''', '''                        **_playlist_edit.merge_metadata({}, st),
                        "artist": st.get("artist", ""),''', n=2)
edit(backend, '''            "title": name_builder_title(track),
            "artist": ", ".join(dict.fromkeys(''', '''            **_playlist_edit.metadata(track),
            "artist": ", ".join(dict.fromkeys(''')
edit(backend, "    _replacementReady = Signal(object)\n", '''    _replacementReady = Signal(object)
    playlistEditResult = Signal(int, str, str, str, bool, str)
    _playlistEditReady = Signal(object)
''')
edit(backend, "        self._replacementReady.connect(self._on_replacement_ready)\n", '''        self._replacementReady.connect(self._on_replacement_ready)
        self._playlistEditReady.connect(self._on_playlist_edit_ready)
        self._playlist_edit_busy = False
        self._playlist_edit_stop = Event()
        self._playlist_edit_results = {}
''')
edit(backend, "                self._replacement_review = {}\n            if value:", '''                self._replacement_review = {}
                edit_stop = getattr(self, "_playlist_edit_stop", None)
                if edit_stop is not None:
                    edit_stop.set()
                self._playlist_edit_results = {}
            if value:''')
edit(backend, '''    @Slot(int, result=bool)
    def hasApprovedReplacements''', '''    @Slot(int, result="QVariantMap")
    def playlistEditSnapshot(self, qid):
        scope = self._replacement_scope(qid)
        if not scope:
            return {}
        return dict(getattr(self, "_playlist_edit_results", {}).get((qid, scope), {}))

    @Slot(int, str, str, str, result=bool)
    def editReplacementPlaylist(self, qid, source_id, candidate_id, action):
        """Explicit user request from a finished playlist's review only."""
        scope = self._replacement_scope(qid)
        if not scope or getattr(self, "_playlist_edit_busy", False) or getattr(self, "_replacement_busy", False):
            return False
        if any(r.get("status") in ("queued", "running") for r in self._queue):
            return False
        if action not in ("add", "remove") or not source_id.isdigit():
            return False
        rows, _ = self._missing_rows(qid)
        if not any(r.get("status") == "unavailable" and r.get("kind") == "track" and
                   str(r.get("id")) == source_id for r in rows):
            return False
        if action == "add":
            review = getattr(self, "_replacement_review", {})
            candidate = review.get("rows", {}).get((source_id, candidate_id))
            if (not candidate_id.isdigit() or candidate_id == source_id or not candidate
                    or candidate.get("blocked") or review.get("qid") != qid or review.get("scope") != scope):
                return False
        else:
            candidate_id = ""
        account, playlist_id = scope
        session = self.tidal.session
        stop = Event()
        self._playlist_edit_stop = stop
        self._playlist_edit_busy = True
        def check():
            if (stop.is_set() or not self._logged_in or self.tidal.session is not session or
                    self._cache_user_id() != account):
                raise RuntimeError("Account changed")
        def work():
            api_waits_wake_for(stop)
            try:
                with self._browse_lock:
                    ok, msg = _playlist_edit.edit_playlist(session, account, playlist_id,
                        source_id, candidate_id, action, check, UserPlaylist)
            except Exception:
                ok, msg = False, "Playlist edit not verified; refresh TIDAL before retrying."
            finally:
                api_waits_wake_for(None)
            self._emit_from_worker("_playlistEditReady", (qid, scope, source_id,
                candidate_id, action, ok, msg, stop.is_set()))
        self.threadpool.start(Worker(work))
        return True

    @Slot(object)
    def _on_playlist_edit_ready(self, payload):
        qid, scope, sid, cid, action, ok, msg, stopped = payload
        self._playlist_edit_busy = False
        if stopped or self._replacement_scope(qid) != scope:
            return
        if ok:
            # Keep completed download ledger historical; invalidate only cached
            # playlist objects so the next normal playlist load is fresh.
            results = getattr(self, "_playlist_edit_results", {})
            records = results.setdefault((qid, scope), {})
            records["remove:" + sid if action == "remove" else "add:" + cid] = True
            self._playlist_edit_results = results
            bucket = getattr(self, "_objs", {}).get("playlist", {})
            bucket.pop(scope[1], None)
        self.playlistEditResult.emit(qid, sid, cid, action, ok, msg)

    @Slot(int, result=bool)
    def hasApprovedReplacements''')
# Keep local approval and playlist mutations independent. Do not start a
# catalogue search or a download while an explicit mutation is in flight.
edit(backend, '''        if getattr(self, "_replacement_busy", False):
            self.replacementResults.emit''', '''        if getattr(self, "_replacement_busy", False) or getattr(self, "_playlist_edit_busy", False):
            self.replacementResults.emit''')
edit(backend, '''        if not scope or not _replacement.get(self._replacement_path(), *scope):
            return False''', '''        if (not scope or getattr(self, "_playlist_edit_busy", False)
                or not _replacement.get(self._replacement_path(), *scope)):
            return False''')
# Preserve separate version for explicit metadata without changing legacy
# descriptor shape for old records lacking a version.
p = "waves/custom_replacements.py"
edit(p, "from pathlib import Path\n", "from pathlib import Path\nfrom waves.custom_playlist_edits import full_title\n")
edit(p, '''def descriptor(row):
    return {''', '''def descriptor(row):
    version = str(row.get("version") or "")
    return {**({"version": version} if version else {}),''')
edit(p, '''        "title": str(row.get("title") or ""),''', '''        "title": full_title(row.get("title"), version),''')
# Manual approval equality must continue to accept B16 records whose title
# already carried the version; the explicit version only enriches that title.
edit(p, '''descriptor(candidate) == descriptor(actual)''', '''{k: v for k, v in descriptor(candidate).items() if k != "version"} == {k: v for k, v in descriptor(actual).items() if k != "version"}''')
p = "waves/missing_tracks.py"
edit(p, '''    "TIDAL ID",
    "TIDAL link",''', '''    "TIDAL ID",
    "Version",
    "TIDAL link",''')
edit(p, '''        media_id if media_id.isdigit() else "",
        tidal_link(media_id, kind),''', '''        media_id if media_id.isdigit() else "",
        _cell(row.get("version", "")),
        tidal_link(media_id, kind),''')
# The existing expected CSV row gains a genuinely new column; every
# previous field and escaping assertion remains intact.
edit("tests/test_missing_tracks_export.py", '''        "101",
        "https://tidal.com/browse/track/101",''', '''        "101",
        "",
        "https://tidal.com/browse/track/101",''')
print("PASS: B18 explicit playlist edits, version metadata in registry, review and CSV")
