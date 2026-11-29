"""Build 9: manually reviewed catalogue replacements, scoped to account/playlist."""
from pathlib import Path
import ast
import sys
root = Path(sys.argv[1])

def edit(name, old, new):
    p = root / name
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, f"Unexpected source anchor in {name}: {old[:100]}"
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")

module = r'''
"""Local approval store and conservative catalogue matching. No network I/O here."""
import json
import os
import tempfile
import unicodedata
from pathlib import Path

NAME = "custom_replacements.json"
MAX_BYTES = 4 * 1024 * 1024
MAX_APPROVALS = 5000
PAGE = 20
CANDIDATES = 5

def norm(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())

def seconds(value):
    try:
        parts = str(value or "").split(":")
        n = 0
        for part in parts:
            n = n * 60 + int(part)
        return n if n > 0 else 0
    except (ValueError, TypeError):
        return 0

def descriptor(row):
    return {
        "id": str(row.get("id") or ""),
        "title": str(row.get("title") or ""),
        "artist": str(row.get("artist") or ""),
        "duration": seconds(row.get("duration")),
        "isrc": str(row.get("isrc") or "").strip().upper(),
        "album": str(row.get("album") or ""),
    }

def match(source, candidate):
    """Strict title/credit, known close duration, no contradictory ISRC.
    Matching catalogue fields are evidence, not proof of identical audio."""
    if not source.get("id") or not candidate.get("id") or source["id"] == candidate["id"]:
        return False
    if not norm(source.get("title")) or not norm(source.get("artist")):
        return False
    if norm(source["title"]) != norm(candidate.get("title")):
        return False
    if norm(source["artist"]) != norm(candidate.get("artist")):
        return False
    a, b = seconds(source.get("duration")), seconds(candidate.get("duration"))
    if not a or not b or abs(a-b) > 2:
        return False
    x, y = source.get("isrc"), candidate.get("isrc")
    return not (x and y and norm(x) != norm(y))

def read(path):
    try:
        path = Path(path)
        if path.stat().st_size > MAX_BYTES:
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}

def scope(account, playlist):
    if not account or not playlist:
        return ""
    return str(account) + ":" + str(playlist)

def get(path, account, playlist):
    key = scope(account, playlist)
    rows = read(path).get(key, {}) if key else {}
    if not isinstance(rows, dict):
        return {}
    return {k: v for k, v in rows.items()
            if isinstance(v, dict) and isinstance(v.get("source"), dict)
            and isinstance(v.get("candidate"), dict)
            and k == v["source"].get("id") and match(v["source"], v["candidate"])}

def save(path, account, playlist, source, candidate):
    key = scope(account, playlist)
    if not key or not source.get("id") or (candidate is not None and not match(source, candidate)):
        return False
    path = Path(path)
    data = read(path)
    rows = get(path, account, playlist)
    if candidate is None:
        rows.pop(source["id"], None)
    else:
        rows[source["id"]] = {"source": source, "candidate": candidate}
    if rows:
        data[key] = rows
    else:
        data.pop(key, None)
    if sum(len(v) for v in data.values() if isinstance(v, dict)) > MAX_APPROVALS:
        return False
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(payload) > MAX_BYTES:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=NAME + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return True
'''
p = root / "waves/custom_replacements.py"
ast.parse(module)
p.write_text(module, encoding="utf-8")

backend = "waves/waves_ui/backend.py"
edit(backend, 'from .bridge_flac import REPORTS_DIR, FlacCheckMixin',
     'from .bridge_flac import REPORTS_DIR, FlacCheckMixin\nfrom waves import custom_replacements as _replacement')
edit(backend, '    _missingTracksWritten = Signal(int, int, str)  # worker -> GUI thread, see exportMissingTracks',
     '    _missingTracksWritten = Signal(int, int, str)  # worker -> GUI thread, see exportMissingTracks\n'
     '    replacementResults = Signal(int, "QVariantList", str, int, int)\n'
     '    _replacementReady = Signal(object)')
edit(backend, '        self._missingTracksWritten.connect(self._on_missing_tracks_written)',
     '        self._missingTracksWritten.connect(self._on_missing_tracks_written)\n'
     '        self._replacementReady.connect(self._on_replacement_ready)\n'
     '        self._replacement_busy = False\n'
     '        self._replacement_review = {}\n'
     '        self._replacement_stop = Event()')
edit(backend, '    "waves_dev.log",\n)',
     '    "waves_dev.log",\n    "custom_replacements.json",\n)')
edit(backend, '    @Slot(int)\n    def exportMissingTracks(self, qid: int) -> None:', r'''
    def _replacement_path(self):
        return pathlib.Path(self.settings.file_path).parent / _replacement.NAME

    @staticmethod
    def _replacement_description(track):
        return _replacement.descriptor({
            "id": str(getattr(track, "id", "") or ""),
            "title": name_builder_title(track),
            "artist": name_builder_artist(track),
            "duration": int(getattr(track, "duration", 0) or 0),
            "isrc": _track_isrc(track) or "",
            "album": getattr(getattr(track, "album", None), "name", "") or "",
        })

    def _replacement_scope(self, qid):
        item = self._queue_item(qid)
        account = self._cache_user_id()
        if (not self._logged_in or not account or not item
                or item.get("type") != "playlist"
                or item.get("status") not in ("done", "failed", "stopped")
                or not item.get("media_id")
                or getattr(self, "_factory_reset", False)):
            return None
        return account, str(item["media_id"])

    @Slot(int, int)
    def findReplacements(self, qid, offset):
        """One explicit bounded catalogue search per source; never fetch a stream here."""
        scope = self._replacement_scope(qid)
        if not scope:
            self.replacementResults.emit(qid, [], "Open a finished playlist with missing tracks.", 0, 0)
            return
        if getattr(self, "_replacement_busy", False):
            self.replacementResults.emit(qid, [], "A replacement search is still running.", 0, 0)
            return
        if any(r.get("status") in ("queued", "running") for r in self._queue):
            self.replacementResults.emit(qid, [], "Finish active downloads before searching.", 0, 0)
            return
        account, playlist = scope
        rows, _ = self._missing_rows(qid)
        unique = {}
        for row in rows:
            if row.get("status") != "unavailable" or row.get("kind") != "track":
                continue
            source = _replacement.descriptor(row)
            if source["id"]:
                unique.setdefault(source["id"], source)
        sources = list(unique.values())
        offset = max(0, min(int(offset), max(0, len(sources)-1)))
        if not sources:
            self.replacementResults.emit(qid, [], "No unavailable audio tracks to search.", 0, 0)
            return
        batch = sources[offset:offset+_replacement.PAGE]
        approved = _replacement.get(self._replacement_path(), account, playlist)
        session = self.tidal.session
        stop = Event()
        self._replacement_stop = stop
        self._replacement_busy = True
        self._replacement_review = {}

        def work():
            output = []
            message = "Catalogue matches only; playback and audio identity not verified. Approve individually."
            api_waits_wake_for(stop)
            try:
                for source in batch:
                    if stop.is_set() or not self._logged_in or self.tidal.session is not session:
                        message = "Search cancelled."
                        break
                    if not source["title"] or not source["artist"] or not source["duration"]:
                        output.append({"source": source, "candidate": {}, "note": "Insufficient source metadata"})
                        continue
                    result = session.search((source["title"] + " " + source["artist"])[:99],
                                            models=[Track], limit=10)
                    prior = approved.get(source["id"], {}).get("candidate")
                    candidates = {}
                    if prior and _replacement.match(source, prior):
                        candidates[prior["id"]] = prior
                    for track in result.get("tracks") or []:
                        candidate = self._replacement_description(track)
                        if _replacement.match(source, candidate):
                            candidates.setdefault(candidate["id"], candidate)
                    if not candidates:
                        output.append({"source": source, "candidate": {}, "note": "No sufficiently close catalogue match"})
                    else:
                        for candidate in list(candidates.values())[:_replacement.CANDIDATES]:
                            output.append({"source": source, "candidate": candidate,
                                           "approved": bool(prior and prior["id"] == candidate["id"]),
                                           "note": "ISRC agrees" if source["isrc"] and candidate["isrc"] else "ISRC not confirmed"})
            except Exception as exc:
                logger.info("Replacement catalogue search stopped: %s", type(exc).__name__)
                message = "Search stopped on catalogue error; no automatic retry."
            finally:
                api_waits_wake_for(None)
            self._emit_from_worker("_replacementReady",
                (qid, account, playlist, output, message, offset, len(sources), stop.is_set()))

        self.threadpool.start(Worker(work))

    @Slot(object)
    def _on_replacement_ready(self, payload):
        qid, account, playlist, rows, message, offset, total, cancelled = payload
        self._replacement_busy = False
        if cancelled or self._replacement_scope(qid) != (account, playlist):
            return
        self._replacement_review = {
            "qid": qid, "scope": (account, playlist),
            "rows": {(r["source"]["id"], r["candidate"]["id"]): r for r in rows if r["candidate"]},
        }
        self.replacementResults.emit(qid, rows, message, offset, total)

    @Slot()
    def cancelReplacementSearch(self):
        stop = getattr(self, "_replacement_stop", None)
        if stop is not None:
            stop.set()
        self._replacement_review = {}

    @Slot(int, str, str, bool, result=bool)
    def approveReplacement(self, qid, source_id, candidate_id, approve):
        review = getattr(self, "_replacement_review", {})
        scope = self._replacement_scope(qid)
        row = review.get("rows", {}).get((source_id, candidate_id))
        if not row or review.get("qid") != qid or not scope or review.get("scope") != scope:
            return False
        try:
            return _replacement.save(self._replacement_path(), *scope, row["source"],
                                     row["candidate"] if approve else None)
        except OSError:
            logger.exception("Could not save local replacement approval")
            return False

    @Slot(int, result=bool)
    def hasApprovedReplacements(self, qid):
        scope = self._replacement_scope(qid)
        return bool(scope and _replacement.get(self._replacement_path(), *scope))

    @Slot(int, result=bool)
    def downloadApprovedReplacements(self, qid):
        scope = self._replacement_scope(qid)
        if not scope or not _replacement.get(self._replacement_path(), *scope):
            return False
        if any(r.get("status") in ("queued", "running") for r in self._queue):
            return False
        item = self._queue_item(qid)
        obj = self._row_object(item)
        if obj is None:
            return False
        # Explicit missing-only action; original playlist and order are unchanged.
        self.registerDownloadMissing(item["media_id"])
        self._download(obj, item["type"], item["name"], item["template"],
                       item["collection"], item["media_id"],
                       keep_ask=(str(item.get("askQuality") or ""),
                                 str(item.get("quality") or ""), item.get("askAtmos")))
        return True

    @Slot(int)
    def exportMissingTracks(self, qid: int) -> None:''')

edit(backend, '            skip_existing=self._job_skip_existing(qid),\n        )\n        if not self._speed_poll.isActive():', r'''            skip_existing=self._job_skip_existing(qid),
        )
        # Snapshot local approvals for this job only; no account-wide substitutions.
        if (type_media == "playlist" and self._job_skip_existing(qid)
                and callable(getattr(self, "_replacement_path", None))):
            dl._custom_replacements = _replacement.get(
                self._replacement_path(), self._cache_user_id(), str(media_id))
        if not self._speed_poll.isActive():''')

edit(backend, '        verdict, detail = self._claim_decision(media, file_template, placement)\n        if verdict == "skip":\n            return self._emit_skip(media, detail)\n        force =', r'''        approval = None
        if isinstance(media, Track) and not getattr(media, "waves_identity_id", None):
            approval = getattr(self, "_custom_replacements", {}).get(str(media.id))
            if approval:
                # Test the old path first; an approved alias is valid only in
                # this playlist job. No request when the file is already there.
                media = copy.copy(media)
                media.waves_custom_replacement_id = approval["candidate"]["id"]
        verdict, detail = self._claim_decision(media, file_template, placement)
        if verdict == "skip":
            return self._emit_skip(media, detail)
        if approval and not self.event_abort.is_set() and not (event_stop and event_stop.is_set()):
            original = media
            try:
                api_waits_wake_for(event_stop or self.event_abort)
                fresh = self.session.track(approval["candidate"]["id"])
                candidate = WavesBridge._replacement_description(fresh)
                if candidate["id"] != approval["candidate"]["id"] or not _replacement.match(approval["source"], candidate):
                    raise ValueError("Approved replacement metadata no longer matches")
                media = copy.copy(fresh)
                media.waves_identity_id = str(original.id)
                media.waves_custom_replacement_id = candidate["id"]
                media.waves_custom_replacement = True
                # Preserve source metadata, avoid another track/album lookup
                # dropping the local identity. The stream is requested by the
                # new catalogue ID through the normal engine.
                kwargs["keep_album"] = True
                verdict, detail = self._claim_decision(media, file_template, placement)
                if verdict == "skip":
                    return self._emit_skip(media, detail)
            except Exception as exc:
                logger.info("Approved replacement could not be resolved: %s", type(exc).__name__)
                self._note_outcome(False)
                if self._track_signals is not None:
                    self._track_signals.track_event.emit({
                        "id": str(original.id), "title": name_builder_title(original),
                        "num": int(getattr(original, "track_num", 0) or 0),
                        "vol": int(getattr(original, "volume_num", 1) or 1),
                        "duration": _fmt_duration(getattr(original, "duration", 0)),
                        "pos": int(kwargs.get("list_position") or 0),
                        **_track_detail(original), "status": "failed",
                    })
                return False, ""
        force =''')

engine = "waves/download.py"
edit(engine, '    ids = (getattr(media, "waves_identity_id", ""), getattr(media, "id", ""))',
     '    ids = (getattr(media, "waves_identity_id", ""), getattr(media, "id", ""),\n'
     '           getattr(media, "waves_custom_replacement_id", ""))')
edit(engine, '                item_id=_waves_item_id(track),',
     '                item_id=str(track.id) if getattr(track, "waves_custom_replacement", False) else _waves_item_id(track),')
# Add diagnostics without exposing response bodies, tokens or signed URLs.
edit(engine, '        except (ObjectNotFound, StreamNotAvailable, AssetNotAvailable):\n            # TIDAL no longer carries this item',
     '        except (ObjectNotFound, StreamNotAvailable, AssetNotAvailable) as error:\n'
     '            self.fn_logger.info("Catalogue preparation refused: %s", type(error).__name__)\n'
     '            # TIDAL no longer carries this item')
edit(engine, '        if refused:\n            self._note_unavailable(media)\n            self.fn_logger.info(',
     '        if refused:\n            self._note_unavailable(media)\n'
     '            self.fn_logger.info("Stream request refused: %s HTTP=%s", type(error).__name__,\n'
     '                                getattr(getattr(error, "response", None), "status_code", ""))\n'
     '            self.fn_logger.info(')

qml = "waves/waves_ui/qml/Main.qml"
# Disable the automatic startup overlay only in this private custom build.
edit(qml, 'property bool supportNoteEnabled: Qt.platform.pluginName !== "offscreen"',
     'property bool supportNoteEnabled: false')
edit(qml, '    id: root\n', r'''    id: root
    Dialog {
        id: replacementDialog
        objectName: "customReplacementDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        modal: true
        closePolicy: Popup.NoAutoClose
        padding: 14
        width: Math.min(root.width - 40, 780)
        height: Math.min(root.height - 40, 640)
        title: "Find replacements"
        background: Rectangle { color: root.surface; radius: 12; border.color: root.outline }
        header: RowLayout {
            spacing: 10
            Text {
                Layout.fillWidth: true; Layout.leftMargin: 14; Layout.topMargin: 12
                text: "Find replacements"; textFormat: Text.PlainText
                color: root.textHi; font.family: root.uiFont; font.bold: true; font.pixelSize: 18
            }
            SpecBtn {
                objectName: "customCloseReplacement"
                Layout.rightMargin: 14; Layout.topMargin: 12
                icon: "close"
                onClicked: replacementDialog.close()
            }
        }
        property int qid: -1
        property int offset: 0
        property int total: 0
        property bool searchBusy: false
        property var reviewRows: []
        property string reviewMessage: ""
        property bool reviewHasApproved: false
        // Approval state is separate from the page model. Never replace
        // reviewRows when toggling: that resets the list and its scroll position.
        property var approvedBySource: ({})
        function isCandidateApproved(sid, cid) {
            return !!cid && approvedBySource["id:" + sid] === cid
        }
        function setCandidateApproval(sid, cid, approve) {
            if (!waves.approveReplacement(replacementDialog.qid, sid, cid, approve)) {
                replacementDialog.reviewMessage = "Approval could not be saved."
                return
            }
            var updated = {}
            for (var key in replacementDialog.approvedBySource)
                updated[key] = replacementDialog.approvedBySource[key]
            if (approve) updated["id:" + sid] = cid
            else delete updated["id:" + sid]
            replacementDialog.reviewHasApproved = waves.hasApprovedReplacements(replacementDialog.qid)
            replacementDialog.reviewMessage = approve ? "Approved locally. Download with the button below." : "Approval revoked."
            replacementDialog.approvedBySource = updated
        }
        function searchPage(n) {
            replacementDialog.reviewRows = []
            replacementDialog.approvedBySource = ({})
            replacementDialog.searchBusy = true
            replacementDialog.reviewMessage = "Searching catalogue..."
            replacementDialog.reviewHasApproved = waves.hasApprovedReplacements(replacementDialog.qid)
            waves.findReplacements(replacementDialog.qid, n)
        }
        function showFor(q) {
            replacementDialog.qid = q
            replacementDialog.offset = 0
            replacementDialog.total = 0
            replacementDialog.open()
            replacementDialog.searchPage(0)
        }
        onClosed: {
            replacementDialog.qid = -1
            waves.cancelReplacementSearch()
            replacementDialog.searchBusy = false
            replacementDialog.reviewRows = []
            replacementDialog.approvedBySource = ({})
            replacementDialog.reviewHasApproved = false
        }
        contentItem: ColumnLayout {
            spacing: 10
            Text {
                Layout.fillWidth: true; Layout.preferredHeight: 36; wrapMode: Text.WordWrap
                color: root.textHi; font.family: root.uiFont
                verticalAlignment: Text.AlignVCenter
                textFormat: Text.PlainText; text: replacementDialog.reviewMessage
            }
            Text {
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                color: root.textLo; font.family: root.uiFont; textFormat: Text.PlainText
                text: "Approvals are local to this playlist/account. No edits to your TIDAL playlist. Missing-only downloads use the current configured folder."
            }
            ListView {
                id: replacementList
                objectName: "customReplacementList"
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true; spacing: 6; model: replacementDialog.reviewRows
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: Rectangle {
                    required property var modelData
                    width: ListView.view.width
                    height: 104
                    radius: 8; color: root.surface2
                    border.width: 1; border.color: root.border1
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 9; spacing: 10
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text {
                                Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; color: root.textHi
                                text: modelData.source.artist + " — " + modelData.source.title
                            }
                            Text {
                                Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; color: root.textLo
                                text: "Original " + modelData.source.id + " · " + modelData.source.duration + " s"
                            }
                            Text {
                                Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; color: root.textHi
                                text: modelData.candidate.id ? "Candidate " + modelData.candidate.id + " · " + modelData.candidate.duration + " s · " + modelData.candidate.album : "No candidate"
                            }
                            Text { Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; color: root.textLo; text: modelData.note }
                        }
                        SpecBtn {
                            objectName: "customApproveCandidate"
                            property string sourceId: modelData.source.id
                            property string candidateId: modelData.candidate.id || ""
                            property bool approvedNow: replacementDialog.isCandidateApproved(sourceId, candidateId)
                            visible: !!candidateId
                            Layout.preferredWidth: 100
                            primary: !approvedNow
                            danger: approvedNow
                            label: approvedNow ? "REVOKE" : "APPROVE"
                            onClicked: replacementDialog.setCandidateApproval(sourceId, candidateId, !approvedNow)
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                SpecBtn { objectName: "customPreviousReplacement"; label: "PREVIOUS"; opacity: enabled ? 1 : 0.4; enabled: !replacementDialog.searchBusy && replacementDialog.offset > 0; onClicked: replacementDialog.searchPage(Math.max(0, replacementDialog.offset-20)) }
                SpecBtn { objectName: "customNextReplacement"; label: "NEXT"; opacity: enabled ? 1 : 0.4; enabled: !replacementDialog.searchBusy && replacementDialog.offset+20 < replacementDialog.total; onClicked: replacementDialog.searchPage(replacementDialog.offset+20) }
                Item { Layout.fillWidth: true }
                SpecBtn {
                    objectName: "customDownloadApproved"
                    primary: true
                    label: "DOWNLOAD APPROVED"
                    opacity: enabled ? 1 : 0.4
                    enabled: !replacementDialog.searchBusy && replacementDialog.reviewHasApproved
                    onClicked: {
                        if (waves.downloadApprovedReplacements(replacementDialog.qid)) replacementDialog.close()
                        else replacementDialog.reviewMessage = "Cannot start now. Finish active downloads or reopen this playlist."
                    }
                }
            }
        }
    }
    Connections {
        target: waves
        function onReplacementResults(qid, rows, message, offset, total) {
            if (replacementDialog.qid !== qid) return
            var selected = {}
            for (var i = 0; i < rows.length; ++i) {
                var row = rows[i]
                if (row.approved && row.candidate.id)
                    selected["id:" + row.source.id] = row.candidate.id
            }
            replacementDialog.approvedBySource = selected
            replacementDialog.reviewRows = rows
            replacementDialog.reviewMessage = message
            replacementDialog.offset = offset
            replacementDialog.total = total
            replacementDialog.reviewHasApproved = waves.hasApprovedReplacements(qid)
            replacementDialog.searchBusy = false
        }
    }
''')
edit(qml, '                                        onClicked: waves.exportMissingTracks(qrow.model.qid)\n                                    }\n                                }\n                                ListView {',
     r'''                                        onClicked: waves.exportMissingTracks(qrow.model.qid)
                                    }
                                }
                                SpecBtn {
                                    visible: ledgerBar.visible && qrow.qexp && qrow.model.type === "playlist"
                                             && (qrow.st === "done" || qrow.st === "failed" || qrow.st === "stopped")
                                    Layout.fillWidth: true
                                    label: "FIND REPLACEMENTS"
                                    onClicked: replacementDialog.showFor(qrow.model.qid)
                                }
                                ListView {''')
edit(qml, '+ "/" + model.tracks + " tracks"',
     '+ "/" + model.tracks + (qrow.st === "done" ? " tracks processed" : " tracks")')

# Keep the existing registry/counters, but record the actual failing stage.
edit(backend, '    def _take_unavailable(self) -> bool:',
     '    def _custom_refusal_reason(self, stage, error):\n'
     '        status = getattr(getattr(error, "response", None), "status_code", None)\n'
     '        self._tls.custom_refusal_reason = stage + ": " + type(error).__name__ + (f" (HTTP {status})" if isinstance(status, int) else "")\n\n'
     '    def _take_unavailable(self) -> bool:')
edit(backend, '        self._tls.last_refused = False  # see took_refusal',
     '        self._tls.last_refused = False  # see took_refusal\n        self._tls.custom_refusal_reason = ""')
edit(engine, '            self.fn_logger.info("Catalogue preparation refused: %s", type(error).__name__)',
     '            reason_hook = getattr(self, "_custom_refusal_reason", None)\n'
     '            if callable(reason_hook):\n'
     '                reason_hook("Catalogue metadata", error)\n'
     '            self.fn_logger.info("Catalogue preparation refused: %s", type(error).__name__)')
edit(engine, '            self.fn_logger.info("Stream request refused: %s HTTP=%s", type(error).__name__,',
     '            reason_hook = getattr(self, "_custom_refusal_reason", None)\n'
     '            if callable(reason_hook):\n'
     '                reason_hook("Playback stream", error)\n'
     '            self.fn_logger.info("Stream request refused: %s HTTP=%s", type(error).__name__,')
edit(backend, '        event = {**base, "status": status}\n        # Carry the final path',
     '        event = {**base, "status": status}\n'
     '        if refused and getattr(self._tls, "custom_refusal_reason", ""):\n'
     '            event["refusal_reason"] = self._tls.custom_refusal_reason\n'
     '        # Carry the final path')
edit(backend, '            row["status"] = ev["status"]\n            if ev.get("expected")',
     '            row["status"] = ev["status"]\n'
     '            if ev.get("refusal_reason"):\n'
     '                row["refusal_reason"] = ev["refusal_reason"]\n'
     '            elif ev["status"] != "unavailable":\n'
     '                row.pop("refusal_reason", None)\n'
     '            if ev.get("expected")')
edit("waves/missing_tracks.py", '        STATUS_WORDS.get(status, status.capitalize()),',
     '        ("Unavailable via Waves — " + _cell(row.get("refusal_reason")))\n'
     '        if status == "unavailable" and row.get("refusal_reason")\n'
     '        else STATUS_WORDS.get(status, status.capitalize()),')
# The collapsed counter is incremental: no new per-track full scans.
edit(backend, '            "artist": artist,\n            "tracks": tracks,',
     '            "artist": artist,\n            "tracks": tracks,\n            "missingIds": 0,')
edit(backend, '            counts[qid] = counts.get(qid, 0) + (-1 if was_missing else 1)\n            self.missingTracksChanged.emit()',
     '            counts[qid] = counts.get(qid, 0) + (-1 if was_missing else 1)\n'
     '            if item is not None:\n'
     '                item["missingIds"] = max(0, counts[qid])\n'
     '                self._queue_mark_changed(qid)\n'
     '                self._emit_queue()\n'
     '            self.missingTracksChanged.emit()')
edit(qml, '                 collection: it.collection, artist: it.artist || "", tracks: it.tracks || 0,',
     '                 collection: it.collection, artist: it.artist || "", tracks: it.tracks || 0,\n'
     '                 missingIds: it.missingIds || 0,')
edit(qml, '                if (row.tracks !== it.tracks) m.setProperty(idx, "tracks", it.tracks || 0)',
     '                if (row.tracks !== it.tracks) m.setProperty(idx, "tracks", it.tracks || 0)\n'
     '                if (row.missingIds !== (it.missingIds || 0)) m.setProperty(idx, "missingIds", it.missingIds || 0)')
edit(qml, '        if (row.tracks !== it.tracks) { m.setProperty(i, "tracks", it.tracks || 0); root._qwDirty = true }',
     '        if (row.tracks !== it.tracks) { m.setProperty(i, "tracks", it.tracks || 0); root._qwDirty = true }\n'
     '        if (row.missingIds !== (it.missingIds || 0)) m.setProperty(i, "missingIds", it.missingIds || 0)')
edit(qml, '+ "/" + model.tracks + (qrow.st === "done" ? " tracks processed" : " tracks")',
     '+ "/" + model.tracks + (qrow.st === "done" ? " tracks processed" : " tracks") + (model.missingIds > 0 ? " · " + model.missingIds + " missing IDs" : "")')

print("PASS: Build 9 manual catalogue replacements, local approvals, truthful status and refusal diagnostics")

# Custom build identification; never invoke the upstream updater from the status bar.
edit(qml, "                    // \"checking\" while the probe is out, \"current\" for a few\n                    // seconds after a check that found nothing. A check that\n                    // DOES find something needs no state here: appUpdAvailable\n                    // flips and the gold notice takes this slot instead.\n                    property string verState: \"\"\n                    Text {\n                        textFormat: Text.PlainText\n                        text: \"TIDAL · WAVES CONSOLE · \"\n                        color: root.textDim; font.family: root.mono; font.pixelSize: 11; font.letterSpacing: 0.5\n                    }\n                    Text {\n                        id: verMark\n                        textFormat: Text.PlainText\n                        // Hover only brightens: swapping in a longer label would\n                        // shove the whole wordmark sideways under the cursor.\n                        // The transient check states are allowed to resize, they\n                        // follow a deliberate click.\n                        text: statusMark.verState === \"checking\" ? \"CHECKING…\"\n                            : statusMark.verState === \"current\" ? \"UP TO DATE\"\n                            : statusMark.verState === \"failed\" ? \"COULD NOT CHECK\"\n                            : \"v\" + waves.appVersion\n                        color: statusMark.verState === \"current\" ? root.accent\n                             : statusMark.verState === \"failed\" ? root.red\n                             : verMa.containsMouse ? root.textLo : root.textDim\n                        font.family: root.mono; font.pixelSize: 11; font.letterSpacing: 0.5\n                        Behavior on color { ColorAnimation { duration: 140 } }\n                        MouseArea {\n                            id: verMa\n                            anchors.fill: parent; anchors.margins: -4\n                            hoverEnabled: true\n                            cursorShape: statusMark.verState === \"checking\" ? Qt.ArrowCursor\n                                                                           : Qt.PointingHandCursor\n                            // The same check the Settings card runs. Not marked\n                            // manual: the user is nowhere near the updater, so a\n                            // found update should still raise its toast.\n                            onClicked: {\n                                if (statusMark.verState === \"checking\") return\n                                statusMark.verState = \"checking\"\n                                waves.checkAppUpdate(false)\n                            }\n                        }\n                    }\n                    // A check that comes back empty says so, then goes quiet.\n                    Timer {\n                        id: verSettle\n                        interval: 3200\n                        onTriggered: statusMark.verState = \"\"\n                    }\n                    Connections {\n                        target: waves\n                        function onAppUpdateChecked(available, current, latest, manual) {\n                            if (statusMark.verState !== \"checking\") return\n                            // An empty latest means the check threw (offline,\n                            // API error): say so rather than \"up to date\".\n                            statusMark.verState = available ? \"\" : (latest === \"\" ? \"failed\" : \"current\")\n                            if (!available) verSettle.restart()\n                        }\n                    }", "                    Text {\n                        textFormat: Text.PlainText\n                        text: \"TIDAL · WAVES CONSOLE · \"\n                        color: root.textDim; font.family: root.mono; font.pixelSize: 11; font.letterSpacing: 0.5\n                    }\n                    Text {\n                        id: verMark\n                        objectName: \"customBuildVersion\"\n                        textFormat: Text.PlainText\n                        text: \"v\" + waves.appVersion + \" CUSTOM · BUILD 11 R2\"\n                        color: root.textDim; font.family: root.mono; font.pixelSize: 11; font.letterSpacing: 0.5\n                    }")
edit(qml, '    title: "Waves"\n', '    title: "Waves Custom · Build 11 R2"\n')

# P0: eliminate native dump re-arm/cancel from the GUI timer and shutdown.
edit("waves/waves_ui/diagnostics.py", "class _Watchdog:\n    \"\"\"GUI-thread freeze detector, active only in verbose mode.\n\n    A QTimer on the GUI thread re-arms ``faulthandler.dump_traceback_later``\n    on every tick; each re-arm resets the countdown, so the dump (all-thread\n    tracebacks into crash.log) fires only when the event loop is genuinely\n    stuck past the timeout. Stalls that recover before the dump still show as\n    a WARNING with the observed gap.\n    \"\"\"\n\n    def __init__(self) -> None:\n        self._timer = None\n        self._last_tick = 0.0\n\n    def start(self, crash_file) -> None:\n        if self._timer is not None:\n            return\n        try:\n            from PySide6.QtCore import QTimer\n        except Exception:\n            return\n        self._crash_file = crash_file\n        self._timer = QTimer()\n        self._timer.setInterval(_WATCHDOG_TICK_MS)\n        self._timer.timeout.connect(self._tick)\n        self._last_tick = time.monotonic()\n        self._timer.start()\n        self._tick()\n\n    def stop(self) -> None:\n        if self._timer is None:\n            return\n        self._timer.stop()\n        self._timer = None\n        with contextlib.suppress(Exception):\n            faulthandler.cancel_dump_traceback_later()\n\n    def _tick(self) -> None:\n        now = time.monotonic()\n        gap = now - self._last_tick\n        self._last_tick = now\n        if gap > _WATCHDOG_WARN_GAP_SEC:\n            logger.warning(\"[freeze] event loop blocked ~%.1fs (recovered)\", gap)\n        with contextlib.suppress(Exception):  # a failed re-arm only skips one tick\n            kwargs = {\"file\": self._crash_file} if self._crash_file else {}\n            faulthandler.dump_traceback_later(_WATCHDOG_DUMP_SEC, repeat=False, **kwargs)\n\n", "class _Watchdog:\n    \"\"\"Observe recovered GUI stalls without arming a native traceback timer.\n\n    In the compiled macOS app, rearming dump_traceback_later on the GUI\n    thread can wait indefinitely for the previous native dump to complete.\n    Keep the low-cost heartbeat, but deliberately omit scheduled all-thread\n    dumps. The independent fatal-signal faulthandler remains unchanged.\n    \"\"\"\n\n    def __init__(self) -> None:\n        self._timer = None\n        self._last_tick = 0.0\n\n    def start(self, crash_file) -> None:\n        if self._timer is not None:\n            return\n        try:\n            from PySide6.QtCore import QTimer\n        except Exception:\n            return\n        self._timer = QTimer()\n        self._timer.setInterval(_WATCHDOG_TICK_MS)\n        self._timer.timeout.connect(self._tick)\n        self._last_tick = time.monotonic()\n        self._timer.start()\n        self._tick()\n\n    def stop(self) -> None:\n        if self._timer is None:\n            return\n        self._timer.stop()\n        self._timer = None\n\n    def _tick(self) -> None:\n        now = time.monotonic()\n        gap = now - self._last_tick\n        self._last_tick = now\n        if gap > _WATCHDOG_WARN_GAP_SEC:\n            logger.warning(\"[freeze] event loop blocked ~%.1fs (recovered)\", gap)\n\n")
edit("waves/waves_ui/diagnostics.py", "    \"\"\"Stop the freeze watchdog and cancel any pending dump (teardown).\n\n    Quitting is the one time the GUI thread blocks on purpose: shutdown()\n    drains four worker pools after the event loop has already exited, up to\n    eight seconds of it, and the watchdog cannot tick through that. The\n    countdown armed by the last tick then expired and faulthandler appended a\n    full all-thread traceback to crash.log, so a quit during a download wrote\n    a freeze record for a freeze that never happened. Worse, that dump goes\n    straight to the file descriptor without passing the scrubber, and\n    crash.log is rotated only at process start, so the fabricated stacks piled\n    up and crowded the window export_bundle ships.\n\n    Idempotent, and safe to call when the watchdog was never started.\"\"\"", '    """Stop the heartbeat timer (idempotent). No native dump is armed."""')
