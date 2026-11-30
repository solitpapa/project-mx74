"""B15: targeted replacement review changes; applied after verified B14 migration."""
import ast
from pathlib import Path
import sys
root = Path(sys.argv[1])

def edit(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path, old[:100], s.count(old))
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")

m = "waves/custom_replacements.py"
b = "waves/waves_ui/backend.py"
q = "waves/waves_ui/qml/Main.qml"
edit(m, "import json\n", "import json\nimport re\nfrom urllib.parse import urlsplit\n")
edit(m, "def title_key(value):", r'''def _clean(value):
    return " ".join(re.sub(r"[^\w]+", " ", norm(value)).split())

def title_parts(value):
    """Separate explicit guest credits and mix suffixes without losing mix names."""
    text = str(value or "").strip()
    guests = []
    def extract(match):
        guests.extend(_clean(x) for x in re.split(r",\s*|\s+(?:feat\.?|ft\.?|featuring|with)\s+", match.group(1), flags=re.I) if _clean(x))
        return " "
    text = re.sub(r"[\[(]\s*(?:feat\.?|ft\.?|featuring|with)\s+([^\])]+)[\])]", extract, text, flags=re.I)
    version = ""
    suffix = re.search(r"\s*(?:\(([^()]*)\)|\[([^\[\]]*)\]|\s+[-–—]\s+(.+))\s*$", text)
    if suffix:
        label = next(x for x in suffix.groups() if x is not None)
        v = _clean(label)
        if re.search(r"\b(mix|remix|edit|version|live|acoustic|instrumental|remaster(?:ed)?|dub|sped up|slowed|radio|extended|vocal|original|mixcut)\b", v):
            version = "" if v in ("original", "original mix", "original version") else v
            text = text[:suffix.start()]
    return _clean(text), version, frozenset(guests)

def title_key(value):''')
# Replace the migrated function body, not the original patch.
edit(m, '''    """Ignore ONLY an explicit original-version suffix, never named mixes."""
    title = norm(value)
    for suffix in ("(original mix)", "(original version)", "(original)",
                   "[original mix]", "[original version]", "[original]"):
        if title.endswith(" " + suffix):
            return title[:-len(suffix)].strip()
    return title''', '''    base, version, _ = title_parts(value)
    return (base, version) if base else ()''')
edit(m, "def rejection_reason(source, candidate):", r'''def normalized_credits(row):
    return frozenset(_clean(a) for a in artist_key(row.get("artist")) if _clean(a)) | title_parts(row.get("title"))[2]

def score(source, candidate):
    if not match(source, candidate):
        return 0
    a, b = normalized_credits(source), normalized_credits(candidate)
    delta = abs(seconds(source.get("duration")) - seconds(candidate.get("duration")))
    return 35 + 25 + 20 + max(0, 15 - 2*delta) + (5 if a == b else 2)

def candidate_pool(rows):
    """Use only the already-held playlist ledger; no extra enumeration or I/O."""
    if not isinstance(rows, dict):
        return ()
    return tuple(descriptor(row) for row in rows.values()
                 if isinstance(row, dict) and row.get("status") in ("done", "skipped", "downloaded", "owned", "success")
                 and row.get("id") and row.get("title") and row.get("artist") and seconds(row.get("duration")))

def track_link(value):
    """Accept only exact official track URLs or numeric track IDs."""
    raw = str(value or "").strip()
    if raw.isascii() and raw.isdigit() and len(raw) <= 20:
        return raw
    try:
        p = urlsplit(raw)
        if p.scheme != "https" or p.netloc.lower() not in ("tidal.com", "www.tidal.com", "listen.tidal.com"):
            return ""
        m = re.fullmatch(r"/(?:browse/)?track/([0-9]{1,20})(?:/u)?/?", p.path)
        return m.group(1) if m else ""
    except ValueError:
        return ""

def search_queries(source):
    """Deterministic bounded catalogue lookup; only fall back after no eligible result."""
    base, version, guests = title_parts(source.get("title"))
    first = str(source.get("artist") or "").split(", ", 1)[0].strip()
    ordered = [search_query(source)]
    isrc = str(source.get("isrc") or "").strip()
    if isrc:
        ordered.append(isrc)
    if guests:
        ordered.append(" ".join([base, first, *sorted(guests)]))
    if version:
        ordered.append(" ".join([base, version]))
    ordered.append(base)
    seen = set()
    for query in ordered:
        query = query.strip()[:99]
        key = norm(query)
        if query and key not in seen:
            seen.add(key)
            yield query

def rejection_reason(source, candidate):''')
edit(m, "    if not compatible_credits(source, candidate):", "    if not compatible_credits(source, candidate) and not (normalized_credits(source) & normalized_credits(candidate) and _clean(str(source.get('artist') or '').split(', ', 1)[0]) == _clean(str(candidate.get('artist') or '').split(', ', 1)[0])):")
edit(m, "    return (title + \" \" + artist).strip()[:99]", '''    # Preserve readable original query for ordinary titles; strip explicit guests/mix.
    base, version, guests = title_parts(title)
    if guests or version:
        title = base
    return (title + " " + artist).strip()[:99]''')
edit(m, '    return " | ".join(notes)', '    notes.append(f"{score(source, candidate)}/100 metadata match")\n    return " | ".join(notes)')
edit(m, '    return (0 if x and x == y else 1, review_level(source, candidate),', '    return (0 if x and x == y else 1, -score(source, candidate), review_level(source, candidate),')
edit(b, '            "artist": name_builder_artist(track),\n            "duration": int(getattr(track, "duration", 0) or 0),', '''            "artist": ", ".join(dict.fromkeys(
                str(getattr(a, "name", "")).strip()
                for a in (getattr(track, "artists", None) or [])
                if getattr(a, "name", None))) or name_builder_artist(track),
            "duration": int(getattr(track, "duration", 0) or 0),''')
edit(b, '    @Slot(int, int)\n    def findReplacements(self, qid, offset):\n        """One explicit bounded catalogue search per source; never fetch a stream here."""', '''    @Slot(int, int)
    @Slot(int, int, str, str)
    def findReplacements(self, qid, offset, source_id="", manual=""):
        """Bounded catalogue search; no media requests and no automatic approval."""
        manual = str(manual or "").strip()[:256]
        source_id = str(source_id or "")''')
edit(b, '            api_waits_wake_for(stop)\n            try:\n                for source in batch:', '            api_waits_wake_for(stop)\n            try:\n                playlist_candidates = _replacement.candidate_pool(ledger)\n                for source in batch:')
edit(b, '        batch = sources[offset:offset+_replacement.PAGE]', '''        batch = sources[offset:offset+_replacement.PAGE]
        if source_id:
            batch = [source for source in sources if source["id"] == source_id]
            if not batch or not manual:
                self.replacementResults.emit(qid, [], "Choose an original and enter a search or track link.", offset, len(sources))
                return
        ledger = getattr(self, "_job_tracks", {}).get(qid, {})''')
edit(b, '''                    result = session.search(_replacement.search_query(source),
                                            models=[Track], limit=20)
                    prior = approved.get(source["id"], {}).get("candidate")
                    candidates = {}
                    if prior and _replacement.match(source, prior):
                        candidates[prior["id"]] = prior
                    rejected = {}
                    for track in result.get("tracks") or []:
                        candidate = self._replacement_description(track)
                        reason = _replacement.rejection_reason(source, candidate)
                        if not reason:
                            candidates.setdefault(candidate["id"], candidate)
                        else:
                            rejected[reason] = rejected.get(reason, 0) + 1''', '''                    prior = approved.get(source["id"], {}).get("candidate")
                    candidates = {}
                    if prior and _replacement.match(source, prior):
                        candidates[prior["id"]] = prior
                    rejected = {}
                    def consider(candidate):
                        reason = _replacement.rejection_reason(source, candidate)
                        if not reason:
                            candidates[candidate["id"]] = candidate
                        else:
                            rejected[reason] = rejected.get(reason, 0) + 1
                    # Check available cached playlist entries in the worker, never scan on GUI.
                    if not manual:
                        for candidate in playlist_candidates:
                            if stop.is_set():
                                break
                            consider(candidate)
                    tid = _replacement.track_link(manual)
                    if manual and ("://" in manual) and not tid:
                        output.append({"source": source, "candidate": {}, "note": "Invalid official TIDAL track link"})
                        continue
                    if tid:
                        if not stop.is_set():
                            consider(self._replacement_description(session.track(tid)))
                    else:
                        queries = [manual[:99]] if manual else _replacement.search_queries(source)
                        for query in queries:
                            if stop.is_set() or not self._logged_in or self.tidal.session is not session:
                                break
                            result = session.search(query, models=[Track], limit=20)
                            for track in result.get("tracks") or []:
                                consider(self._replacement_description(track))
                            if candidates:
                                break''')
edit(q, '" CUSTOM · BUILD 14"', '" CUSTOM · BUILD 15"')
edit(q, 'title: "Waves Custom · Build 14"', 'title: "Waves Custom · Build 15"')
edit(q, '        property bool searchBusy: false\n        property var reviewRows:', '''        property bool searchBusy: false
        property string manualSource: ""
        property var reviewRows:''')
edit(q, '            replacementDialog.qid = q\n            replacementDialog.offset = 0', '            replacementDialog.qid = q\n            replacementDialog.manualSource = ""\n            manualQuery.text = ""\n            replacementDialog.offset = 0')
edit(q, '                delegate: Rectangle {\n                    required property var modelData\n                    width: ListView.view.width\n                    height: 104', '                delegate: Rectangle {\n                    required property var modelData\n                    width: ListView.view.width\n                    height: 146')
edit(q, '''                                text: modelData.candidate.id ? "Candidate " + modelData.candidate.id + " · " + modelData.candidate.duration + " s · " + modelData.candidate.album : "No candidate"
                            }''', '''                                objectName: "customReplacementCandidateCredits"
                                text: modelData.candidate.id ? modelData.candidate.artist + " — " + modelData.candidate.title : "No candidate"
                                ToolTip.visible: candidateHover.hovered && truncated
                                ToolTip.text: text
                                HoverHandler { id: candidateHover }
                            }
                            Text {
                                Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; color: root.textLo
                                text: modelData.candidate.id ? "Candidate " + modelData.candidate.id + " · " + modelData.candidate.duration + " s · " + modelData.candidate.album : ""
                                ToolTip.visible: candidateInfoHover.hovered && truncated
                                ToolTip.text: text
                                HoverHandler { id: candidateInfoHover }
                            }''')
edit(q, '                            text: modelData.source.artist + " — " + modelData.source.title', '                            text: modelData.source.artist + " — " + modelData.source.title\n                                ToolTip.visible: originalHover.hovered && truncated\n                                ToolTip.text: text\n                                HoverHandler { id: originalHover }')
edit(q, '                        SpecBtn {\n                            objectName: "customApproveCandidate"', '''                        SpecBtn {
                            label: "SEARCH THIS"
                            enabled: !replacementDialog.searchBusy
                            Layout.preferredWidth: 105
                            onClicked: {
                                replacementDialog.manualSource = modelData.source.id
                                manualQuery.text = modelData.source.title + " " + modelData.source.artist
                                manualQuery.forceActiveFocus()
                            }
                        }
                        SpecBtn {
                            objectName: "customApproveCandidate"''')
edit(q, '            RowLayout {\n                Layout.fillWidth: true\n                SpecBtn { objectName: "customPreviousReplacement";', '''            RowLayout {
                Layout.fillWidth: true
                TextField {
                    id: manualQuery
                    objectName: "customReplacementManualQuery"
                    Layout.fillWidth: true
                    placeholderText: replacementDialog.manualSource ? "Search or paste TIDAL track link" : "Choose SEARCH THIS on an original"
                    enabled: !replacementDialog.searchBusy && !!replacementDialog.manualSource
                    selectByMouse: true
                    onAccepted: manualSearch.clicked()
                }
                SpecBtn {
                    id: manualSearch
                    objectName: "customReplacementManualSearch"
                    label: "SEARCH"
                    enabled: !replacementDialog.searchBusy && !!replacementDialog.manualSource && !!manualQuery.text.trim()
                    onClicked: {
                        if (!enabled) return
                        replacementDialog.searchBusy = true
                        replacementDialog.reviewMessage = "Searching catalogue..."
                        waves.findReplacements(replacementDialog.qid, replacementDialog.offset, replacementDialog.manualSource, manualQuery.text)
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                SpecBtn { objectName: "customPreviousReplacement";''')
print("B15 replacement normalization, bounded search, manual track link, full candidate credits applied")
