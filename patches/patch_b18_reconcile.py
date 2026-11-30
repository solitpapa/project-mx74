#!/usr/bin/env python3
"""B18: one-shot explicit replacement requests and positional file verification."""
import ast
import shutil
import sys
from pathlib import Path
root = Path(sys.argv[1])
here = Path(__file__).resolve().parent
def edit(path, old, new, n=1):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == n, (path, old[:100], s.count(old), n)
    s = s.replace(old, new)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")
def section(path, start, end, transform):
    p = root / path
    s = p.read_text(encoding="utf-8")
    a = s.index(start); b = s.index(end, a+len(start))
    t = transform(s[a:b])
    assert t != s[a:b], start
    s = s[:a]+t+s[b:]
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s,encoding="utf-8")

shutil.copyfile(here / "custom_collection_audit.py", root / "waves/custom_collection_audit.py")
p = "waves/custom_replacements.py"
edit(p, 'rows[source["id"]] = {"source": source, "candidate": candidate}', 'rows[source["id"]] = {"source": source, "candidate": candidate, "pending": True}')
edit(p, '''    if sum(len(v) for v in data.values() if isinstance(v, dict)) > MAX_APPROVALS:''', '''    return _write_data(path, data)

def pending(path, account, playlist):
    return {sid: rec for sid, rec in get(path, account, playlist).items()
            if rec.get("pending") is True}

def consume_pending(path, account, playlist, requested_ids):
    """One explicit action. Old records remain history, not active approval."""
    path = Path(path)
    key = scope(account, playlist)
    rows = get(path, account, playlist)
    selected = {sid: dict(rec) for sid, rec in rows.items()
                if sid in requested_ids and rec.get("pending") is True}
    if not selected:
        return {}
    data = read(path)
    for sid in selected:
        rows[sid]["pending"] = False
    data[key] = rows
    return selected if _write_data(path, data) else {}

def _write_data(path, data):
    if sum(len(v) for v in data.values() if isinstance(v, dict)) > MAX_APPROVALS:''')
p = "waves/waves_ui/backend.py"
edit(p, "from waves import custom_replacements as _replacement\n", "from waves import custom_replacements as _replacement\nfrom waves import custom_collection_audit as _collection_audit\nfrom waves.metadata import read_item_id as _audit_read_item_id\n")
edit(p, '''        if approval and not self.event_abort.is_set() and not (event_stop and event_stop.is_set()):
            original = media''', '''        # Historical approvals can only recognise a physical copy already at
        # this job's destination. Never resolve or fetch a deleted replacement
        # on a normal playlist run; only a newly and explicitly approved job
        # may proceed down the existing replacement branch.
        if approval and str(media.id) not in getattr(self, "_custom_active_replacements", {}):
            rec = None
            try:
                lookup = getattr(self, "_ownership_of", None)
                rec = lookup(str(media.id)) if lookup else None
                path = (rec or {}).get("path")
                if (self._owned_at_destination(rec or {}, media, file_template, placement)
                        and self._custom_file_present(path)
                        and str(_audit_read_item_id(path) or "") in
                        {str(media.id), str(approval["candidate"]["id"])}):
                    return self._emit_skip(media, {"kind": "destination", "path": str(path),
                        "pos": int(placement.get("list_position") or 0)})
            except (OSError, ValueError, TypeError):
                pass
            media = copy.copy(media)
            if hasattr(media, "waves_custom_replacement_id"):
                delattr(media, "waves_custom_replacement_id")
            approval = None
            verdict, detail = self._claim_decision(media, file_template, placement)
            if verdict == "skip":
                return self._emit_skip(media, detail)
        if approval and not self.event_abort.is_set() and not (event_stop and event_stop.is_set()):
            original = media''')
# Existing copies stay valid; when an explicit job starts, only its own
# requested IDs may enter the existing replacement logic. No ordinary
# playlist job, REDOWNLOAD, folder recovery, or RETRY auto-activates history.
def enqueue(s):
    old = "        ask_atmos: bool | None = None,\n"
    assert s.count(old)==1
    s=s.replace(old,old+'        explicit_replacement_ids: tuple = (),\n')
    return s.replace('            "askCustomMode": mode,','            "askCustomMode": mode,\n            "explicitReplacementIds": list(explicit_replacement_ids),\n            "verification": "",\n            "verificationReport": "",')
section(p, "    def _enqueue(\n", "    def _reindex_queue(", enqueue)
def download(s):
    s=s.replace("        keep_ask: tuple | None = None,\n", "        keep_ask: tuple | None = None,\n        explicit_replacement_ids: tuple = (),\n",1)
    s=s.replace("merge_plan, keep_ask=keep_ask\n", "merge_plan, keep_ask=keep_ask, explicit_replacement_ids=explicit_replacement_ids\n")
    old="            ask_atmos=ask_atmos,\n"
    assert s.count(old)==1
    return s.replace(old,old+'            **({"explicit_replacement_ids": explicit_replacement_ids} if explicit_replacement_ids else {}),\n')
section(p, "    def _download(\n", "    def _on_job_finished(", download)
edit(p, '''        # Snapshot local approvals for this job only; no account-wide substitutions.''', '''        dl._custom_audit_enabled = type_media == "playlist"
        dl._custom_active_replacements = {}
        # Snapshot historical aliases for local identity checks only.''')
edit(p, '''                self._replacement_path(), self._cache_user_id(), str(media_id))
        if not self._speed_poll.isActive():''', '''                self._replacement_path(), self._cache_user_id(), str(media_id))
            requested = set((self._queue_item(qid) or {}).get("explicitReplacementIds", ()))
            if requested:
                try:
                    dl._custom_active_replacements = _replacement.consume_pending(
                        self._replacement_path(), self._cache_user_id(), str(media_id), requested)
                except OSError:
                    logger.warning("Could not consume replacement approvals; no automatic replacement")
        if not self._speed_poll.isActive():''')
# Only fresh pending approvals are active in review. Legacy choices remain
# visible as prior candidates, but require a new click.
edit(p, '''"source": unique[sid], "candidate": candidate, "approved": True,''', '''"source": unique[sid], "candidate": candidate, "approved": record.get("pending") is True,''')
edit(p, '''            sid: row for sid, row in approved.items() if sid in unique}}''', '''            sid: row for sid, row in approved.items() if sid in unique and row.get("pending") is True}}''')
edit(p, '''output.append({"source": source, "candidate": prior, "approved": True,''', '''output.append({"source": source, "candidate": prior, "approved": prior_record.get("pending") is True,''')
edit(p, '''                            chosen = bool(prior and prior["id"] == cid)''', '''                            chosen = bool(prior and prior["id"] == cid and prior_record.get("pending") is True)''')
edit(p, '''                            note = _replacement.manual_note(source, candidate)
                            if cid in blocked:''', '''                            note = _replacement.manual_note(source, candidate)
                            if prior and prior["id"] == cid and not chosen:
                                note = "PREVIOUS CHOICE — APPROVE AGAIN | " + note
                            if cid in blocked:''')
edit(p, '''        return bool(scope and _replacement.get(self._replacement_path(), *scope))''', '''        if not scope:
            return False
        sources = {str(r.get("id")) for r in self._missing_rows(qid)[0]}
        return bool(sources & _replacement.pending(self._replacement_path(), *scope).keys())''')
def explicit(s):
    a=s.index("        scope = self._replacement_scope(qid)")
    b=s.index('        if any(r.get("status")',a)
    s=s[:a]+'''        scope = self._replacement_scope(qid)
        if not scope or getattr(self, "_playlist_edit_busy", False):
            return False
        sources = {str(r.get("id")) for r in self._missing_rows(qid)[0]}
        requested = tuple(sources & _replacement.pending(self._replacement_path(), *scope).keys())
        if not requested:
            return False
'''+s[b:]
    return s.replace('item.get("askAtmos")))', 'item.get("askAtmos")), explicit_replacement_ids=requested)')
section(p,"    def downloadApprovedReplacements(self, qid):","    @Slot(int)\n    def exportMissingTracks",explicit)
# The engine records each future's exact position and return value; no extra
# network reads, no dependence on the ID-keyed display registry.
d = "waves/download.py"
edit(d, "from waves.download_slots import STREAM_SLOTS, JobToken, Ticket\n", "from waves.download_slots import STREAM_SLOTS, JobToken, Ticket\nfrom waves import custom_collection_audit as _collection_audit\n")
edit(d, '''        # Execute downloads
        result_paths: list[pathlib.Path] = self._execute_collection_downloads(''', '''        # Execute downloads
        if getattr(self, "_custom_audit_enabled", False):
            self._custom_position_results = {}
        result_paths: list[pathlib.Path] = self._execute_collection_downloads(''')
edit(d, '''        # Report position/path reconciliation without extra disk or network reads.''', '''        if (getattr(self, "_custom_audit_enabled", False)
                and not self.event_abort.is_set() and not (event_stop and event_stop.is_set())):
            # This is on the collection worker, never the Qt event loop.
            # Only actual audio entries are enumerated when videos are excluded.
            total = getattr(media, "num_tracks", len(items))
            if video_download:
                total += max(0, int(getattr(media, "num_videos", 0) or 0))
            try:
                self._custom_audit_result = _collection_audit.reconcile(
                    items, self._custom_position_results,
                    getattr(self, "_custom_replacements", {}), read_item_id,
                    catalogue_total=total)
            except Exception:
                self.fn_logger.warning("Collection verification could not complete")
                self._custom_audit_result = None
            finally:
                self._custom_position_results = {}
        # Report position/path reconciliation without extra disk or network reads.''')
edit(d, '''                # Release references to completed futures before the next batch.
                del download_futures''', '''                if getattr(self, "_custom_audit_enabled", False):
                    records = self._custom_position_results
                    for index, future in enumerate(download_futures, offset+1):
                        if not future.done() or future.cancelled():
                            continue
                        try:
                            ok, path = future.result()
                            records[index] = (bool(ok), str(path) if path else "")
                        except Exception:
                            records[index] = (False, "")
                # Release references to completed futures before the next batch.
                del download_futures''')
# Small summary and report path cross to GUI only once per completed job.
edit(p, '''    _replacementReady = Signal(object)
''', '''    _replacementReady = Signal(object)
    _playlistVerificationReady = Signal(int, str, str)
''')
edit(p, '''        self._replacementReady.connect(self._on_replacement_ready)
''', '''        self._replacementReady.connect(self._on_replacement_ready)
        self._playlistVerificationReady.connect(self._on_playlist_verification_ready)
''')
edit(p, '''    @Slot(int)
    def exportMissingTracks''', '''    @Slot(int, str, str)
    def _on_playlist_verification_ready(self, qid, summary, path):
        item = self._queue_item(qid)
        if item is None:
            return
        item["verification"] = summary
        item["verificationReport"] = path
        self._queue_mark_changed(qid)
        self._emit_queue()

    @Slot(int)
    def revealPlaylistVerification(self, qid):
        item = self._queue_item(qid)
        path = (item or {}).get("verificationReport", "")
        if path:
            LibraryMixin._reveal_in_file_manager(path if sys.platform == "darwin" else os.path.dirname(path))

    @Slot(int)
    def exportMissingTracks''')
edit(p, '''                    # A collection reports success or failure per track without
''', '''                    if type_media == "playlist" and not job_abort.is_set():
                        audit = getattr(dl, "_custom_audit_result", None)
                        report = ""
                        message = "Playlist processed; physical-file verification unavailable."
                        if audit is not None:
                            summary, rows = audit
                            message = _collection_audit.summary_text(summary)
                            try:
                                if not getattr(self, "_factory_reset", False):
                                    report = _collection_audit.write_report(
                                        os.path.join(os.path.dirname(self.settings.file_path), REPORTS_DIR), summary, rows)
                            except OSError:
                                logger.warning("Could not save playlist verification report")
                            # A reported success with no valid physical file
                            # is not complete. Preserve real refusal states;
                            # do not confuse a duplicate ID with an absent ID.
                            present_ids = {r["id"] for r in rows if r["status"] in
                                           ("VERIFIED", "VERIFIED_REPLACEMENT", "IDENTITY_UNVERIFIED")}
                            failed_ids = set()
                            for row in rows:
                                sid = row["id"]
                                if (not sid or sid in present_ids or sid in failed_ids
                                        or row["status"] not in ("MISSING_ON_DISK", "WRONG_FILE_ID")):
                                    continue
                                failed_ids.add(sid)
                                signals.track_event.emit({"id": sid, "title": row["title"],
                                    "artist": row["artist"], "version": row["version"],
                                    "album": row["album"], "pos": row["position"],
                                    "kind": "track", "status": "failed"})
                        self._emit_from_worker("_playlistVerificationReady", qid, message, report)
                    # A collection reports success or failure per track without
''')
q="waves/waves_ui/qml/Main.qml"
edit(q, '''                 missingIds: it.missingIds || 0,''', '''                 missingIds: it.missingIds || 0,
                 verification: it.verification || "",
                 verificationReport: it.verificationReport || "",''')
for idx in ("idx", "i"):
    anchor = 'if (row.missingIds !== (it.missingIds || 0)) m.setProperty('+idx+', "missingIds", it.missingIds || 0)'
    indent = "                " if idx == "idx" else "        "
    edit(q,anchor,anchor+'\n'+indent+'if (row.verification !== (it.verification || "")) m.setProperty('+idx+', "verification", it.verification || "")\n'+indent+'if (row.verificationReport !== (it.verificationReport || "")) m.setProperty('+idx+', "verificationReport", it.verificationReport || "")')
edit(q,'''                                            if (qrow.st === "failed") return a + (model.reason ? model.reason : "Failed")''', '''                                            if (model.verification && (qrow.st === "done" || qrow.st === "failed"))
                                                return a + model.verification
                                            if (qrow.st === "failed") return a + (model.reason ? model.reason : "Failed")''')
edit(q, '''                                SpecBtn {
                                    visible: ledgerBar.visible && qrow.qexp && qrow.model.type === "playlist"''', '''                                Text {
                                    visible: qrow.qexp && !!qrow.model.verification
                                    Layout.fillWidth: true
                                    textFormat: Text.PlainText
                                    wrapMode: Text.WordWrap
                                    text: qrow.model.verification || ""
                                    color: root.textLo; font.family: root.mono; font.pixelSize: 11
                                }
                                SpecBtn {
                                    objectName: "qPlaylistVerification"
                                    visible: qrow.qexp && !!qrow.model.verificationReport
                                    Layout.fillWidth: true
                                    label: "EXPORT VERIFICATION REPORT"
                                    onClicked: waves.revealPlaylistVerification(qrow.model.qid)
                                }
                                SpecBtn {
                                    visible: ledgerBar.visible && qrow.qexp && qrow.model.type === "playlist"''')
# Prior tests exercise the explicit replacement action (not normal replay).
edit("tests/test_custom_build9.py", '''    td._custom_replacements = {"100000101": {"source": desc(), "candidate": candidate()}}
''', '''    td._custom_replacements = {"100000101": {"source": desc(), "candidate": candidate()}}
    td._custom_active_replacements = dict(td._custom_replacements)
''')
print("PASS: B18 explicit one-shot replacement and per-position local verification")
