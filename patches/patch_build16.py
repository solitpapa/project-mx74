#!/usr/bin/env python3
"""B16: scoped review cache, persistent manual approvals, separate detail navigation.
Apply only after the verified v0.2.11+B15 migration. All edits are exact anchors.
"""
import ast
import sys
from pathlib import Path
root = Path(sys.argv[1])
m = "waves/custom_replacements.py"
b = "waves/waves_ui/backend.py"
q = "waves/waves_ui/qml/Main.qml"

def edit(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path, old[:120], s.count(old))
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=path)
    p.write_text(s, encoding="utf-8")

edit(m, "def read(path):", '''def manual_eligible(source, candidate):
    """Manual selection is not automatic matching. It must name a distinct,
    identifiable catalogue track. Access still belongs to the normal player.
    """
    sid, cid = str(source.get("id") or ""), str(candidate.get("id") or "")
    return bool(sid and cid and sid != cid and cid.isascii() and cid.isdigit()
                and len(cid) <= 20 and norm(candidate.get("title")) and norm(candidate.get("artist")))

def manual_score(source, candidate):
    a, v, _ = title_parts(source.get("title"))
    c, w, _ = title_parts(candidate.get("title"))
    x, y = normalized_credits(source), normalized_credits(candidate)
    sd, cd = seconds(source.get("duration")), seconds(candidate.get("duration"))
    si, ci = norm(source.get("isrc")), norm(candidate.get("isrc"))
    return (35 * bool(a and a == c) + 10 * bool(v == w and a and a == c)
            + 25 * bool(x and x & y) + 5 * bool(x and x == y)
            + (max(0, 15 - 2*abs(sd-cd)) if sd and cd else 0)
            + 10 * bool(si and si == ci))

def manual_note(source, candidate):
    if match(source, candidate):
        return review_note(source, candidate)
    a, v, _ = title_parts(source.get("title"))
    c, w, _ = title_parts(candidate.get("title"))
    notes = ["MANUAL REVIEW"]
    if not a or a != c: notes.append("title differs or unknown")
    if v != w: notes.append("version differs")
    if normalized_credits(source) != normalized_credits(candidate): notes.append("credits differ")
    sd, cd = seconds(source.get("duration")), seconds(candidate.get("duration"))
    notes.append(f"duration {cd-sd:+d}s" if sd and cd else "duration unknown")
    si, ci = norm(source.get("isrc")), norm(candidate.get("isrc"))
    notes.append("ISRC differs" if si and ci and si != ci else
                 "ISRC agrees" if si and si == ci else "ISRC unconfirmed")
    notes.append(f"{manual_score(source, candidate)}/100 metadata similarity")
    return " | ".join(notes)

def approval_valid(approval, fresh=None):
    """Only explicit manual approvals may differ from the original metadata.
    Manual selections must still be the exact catalogue recording approved.
    Revalidation does not change the service's playback/access checks.
    """
    if not isinstance(approval, dict):
        return False
    source, candidate = approval.get("source"), approval.get("candidate")
    if not isinstance(source, dict) or not isinstance(candidate, dict):
        return False
    actual = candidate if fresh is None else fresh
    if not isinstance(actual, dict) or actual.get("id") != candidate.get("id"):
        return False
    if approval.get("manual") is True:
        return manual_eligible(source, candidate) and descriptor(candidate) == descriptor(actual)
    return match(source, candidate) and match(source, actual)

def read(path):''')
edit(m, '            and k == v["source"].get("id") and match(v["source"], v["candidate"])}',
        '            and k == v["source"].get("id") and approval_valid(v)}')
edit(m, '''def save(path, account, playlist, source, candidate):
    key = scope(account, playlist)
    if not key or not source.get("id") or (candidate is not None and not match(source, candidate)):
        return False''', '''def save(path, account, playlist, source, candidate, *, manual=False):
    key = scope(account, playlist)
    if not key or not source.get("id") or (candidate is not None and not
            (manual_eligible(source, candidate) if manual is True else match(source, candidate))):
        return False''')
edit(m, '        rows[source["id"]] = {"source": source, "candidate": candidate}', '''        rows[source["id"]] = {"source": source, "candidate": candidate}
        if manual is True:
            rows[source["id"]]["manual"] = True''')
edit(b, '                if candidate["id"] != approval["candidate"]["id"] or not _replacement.match(approval["source"], candidate):',
        '                if not _replacement.approval_valid(approval, candidate):')
# Keep B15 matching untouched for automatic queries. A single-source empty
# manual field is a dedicated automatic search for that track, not a bulk query.
edit(b, '''    @Slot(int, int)
    @Slot(int, int, str, str)
    def findReplacements(self, qid, offset, source_id="", manual=""):''', '''    @Slot(int, result="QVariantMap")
    def replacementSnapshot(self, qid):
        """Local immutable source order and approvals; no catalogue calls."""
        scope = self._replacement_scope(qid)
        if not scope:
            return {}
        rows, _ = self._missing_rows(qid)
        unique = {}
        for row in rows:
            if row.get("status") == "unavailable" and row.get("kind") == "track":
                source = _replacement.descriptor(row)
                if source["id"]:
                    unique.setdefault(source["id"], source)
        approved = _replacement.get(self._replacement_path(), *scope)
        # Account/playlist/job isolation; no credentials, no network.
        key = str(qid) + ":" + _replacement.scope(*scope)
        return {"key": key, "sources": list(unique.values()), "approved": {
            sid: row for sid, row in approved.items() if sid in unique}}

    @Slot(int, int)
    @Slot(int, int, str, str)
    def findReplacements(self, qid, offset, source_id="", manual=""):''')
edit(b, '            if not batch or not manual:\n                self.replacementResults.emit(qid, [], "Choose an original and enter a search or track link.", offset, len(sources))',
        '            if not batch:\n                self.replacementResults.emit(qid, [], "Choose an original from the current playlist.", offset, len(sources))')
edit(b, '''        self._replacement_busy = True
        self._replacement_review = {}

        def work():''', '''        self._replacement_busy = True
        review = getattr(self, "_replacement_review", {})
        if review.get("qid") != qid or review.get("scope") != scope:
            self._replacement_review = {}

        def work():''')
edit(b, '''                    if not source["title"] or not source["artist"] or not source["duration"]:
                        output.append({"source": source, "candidate": {}, "note": "Insufficient source metadata"})
                        continue
                    prior = approved.get(source["id"], {}).get("candidate")
                    candidates = {}
                    if prior and _replacement.match(source, prior):
                        candidates[prior["id"]] = prior
                    rejected = {}
                    def consider(candidate):
                        reason = _replacement.rejection_reason(source, candidate)
                        if not reason:
                            candidates[candidate["id"]] = candidate
                        else:
                            rejected[reason] = rejected.get(reason, 0) + 1''', '''                    prior_record = approved.get(source["id"], {})
                    prior = prior_record.get("candidate")
                    candidates = {}
                    blocked = set()
                    if prior and _replacement.approval_valid(prior_record):
                        candidates[prior["id"]] = prior
                    if not manual and not (source["title"] and source["artist"] and source["duration"]):
                        if prior:
                            output.append({"source": source, "candidate": prior, "approved": True,
                                           "manualOverride": bool(prior_record.get("manual")),
                                           "reviewKind": "auto",
                                           "note": _replacement.manual_note(source, prior)})
                        else:
                            output.append({"source": source, "candidate": {}, "note": "Insufficient source metadata; use manual search or link"})
                        continue
                    rejected = {}
                    def consider(candidate, unavailable=False):
                        reason = _replacement.rejection_reason(source, candidate)
                        if (not reason or (manual and _replacement.manual_eligible(source, candidate))):
                            candidates[candidate["id"]] = candidate
                            if unavailable:
                                blocked.add(candidate["id"])
                        else:
                            rejected[reason] = rejected.get(reason, 0) + 1''')
edit(b, '                            consider(self._replacement_description(session.track(tid)))', '''                            track = session.track(tid)
                            candidate = self._replacement_description(track)
                            if candidate["id"] != tid:
                                output.append({"source": source, "candidate": {}, "note": "Catalogue returned a different track ID"})
                                continue
                            consider(candidate, getattr(track, "allow_streaming", None) is False)''')
edit(b, '                                consider(self._replacement_description(track))\n                            if candidates:',
        '                                consider(self._replacement_description(track), bool(manual) and getattr(track, "allow_streaming", None) is False)\n                            if candidates:')
edit(b, '''                        ordered = sorted(candidates.values(), key=lambda c: (
                            0 if prior and prior["id"] == c["id"] else 1, _replacement.rank(source, c)))
                        for candidate in ordered[:_replacement.CANDIDATES]:
                            output.append({"source": source, "candidate": candidate,
                                           "approved": bool(prior and prior["id"] == candidate["id"]),
                                           "note": _replacement.review_note(source, candidate)})''', '''                        ordered = sorted(candidates.values(), key=lambda c: (
                            0 if prior and prior["id"] == c["id"] else 1,
                            0 if _replacement.match(source, c) else 1,
                            -_replacement.manual_score(source, c) if manual else 0,
                            _replacement.rank(source, c)))
                        limit = 21 if manual else _replacement.CANDIDATES
                        for candidate in ordered[:limit]:
                            cid = candidate["id"]
                            chosen = bool(prior and prior["id"] == cid)
                            override = not _replacement.match(source, candidate)
                            note = _replacement.manual_note(source, candidate)
                            if cid in blocked:
                                note += " | Catalogue marks unavailable"
                            output.append({"source": source, "candidate": candidate,
                                           "approved": chosen,
                                           "manualOverride": override,
                                           "reviewKind": "manual" if manual else "auto",
                                           "blocked": cid in blocked,
                                           "note": note})''')
edit(b, '''        self._replacement_review = {
            "qid": qid, "scope": (account, playlist),
            "rows": {(r["source"]["id"], r["candidate"]["id"]): r for r in rows if r["candidate"]},
        }''', '''        review = getattr(self, "_replacement_review", {})
        merged = dict(review.get("rows", {})) if (
            review.get("qid") == qid and review.get("scope") == (account, playlist)) else {}
        # Keep the latest result set per source plus its saved choice. Retain
        # other sources, and never invalidate a cached page or detail on navigation.
        returned = {(r["source"]["id"], r.get("reviewKind", "auto"))
                    for r in rows if r["candidate"]}
        selected = _replacement.get(self._replacement_path(), account, playlist)
        merged = {k: v for k, v in merged.items()
                  if (k[0], v.get("reviewKind", "auto")) not in returned or
                  selected.get(k[0], {}).get("candidate", {}).get("id") == k[1]}
        for r in rows:
            if r["candidate"]:
                merged[(r["source"]["id"], r["candidate"]["id"])] = r
        # At most one bounded set per mode plus one saved choice per source.
        self._replacement_review = {"qid": qid, "scope": (account, playlist), "rows": merged}''')
edit(b, '''        self._replacement_review = {}

    @Slot(int, str, str, bool, result=bool)
    def approveReplacement(self, qid, source_id, candidate_id, approve):
        review = getattr(self, "_replacement_review", {})''', '''        # Retain this session's reviewed metadata for reopening the same job.
        # Scope is rechecked on every approval and cleared on a different job.
        review = getattr(self, "_replacement_review", {})
        qid = review.get("qid")
        if qid is None or self._replacement_scope(qid) != review.get("scope"):
            self._replacement_review = {}

    @Slot(int, str, str, bool, result=bool)
    def approveReplacement(self, qid, source_id, candidate_id, approve):
        return WavesBridge._approve_replacement(self, qid, source_id, candidate_id, approve, False)

    @Slot(int, str, str, bool, result=bool)
    def approveManualReplacement(self, qid, source_id, candidate_id, approve):
        return WavesBridge._approve_replacement(self, qid, source_id, candidate_id, approve, True)

    def _approve_replacement(self, qid, source_id, candidate_id, approve, manual):
        review = getattr(self, "_replacement_review", {})''')
edit(b, '''        try:
            return _replacement.save(self._replacement_path(), *scope, row["source"],
                                     row["candidate"] if approve else None)''', '''        if approve and (row.get("blocked") or (row.get("manualOverride") and not manual)):
            return False
        # Revocation must refer to the current choice, never another candidate.
        if not approve:
            saved = _replacement.get(self._replacement_path(), *scope).get(source_id, {})
            if saved.get("candidate", {}).get("id") != candidate_id:
                return False
        try:
            return _replacement.save(self._replacement_path(), *scope, row["source"],
                                     row["candidate"] if approve else None,
                                     manual=bool(approve and row.get("manualOverride") and manual))''')
# Seed backend approval review for persisted approved sources on opening,
# so a saved choice can be revoked even before a fresh catalogue lookup.
edit(b, '''        key = str(qid) + ":" + _replacement.scope(*scope)
        return {"key": key, "sources": list(unique.values()), "approved": {''', '''        key = str(qid) + ":" + _replacement.scope(*scope)
        review = getattr(self, "_replacement_review", {})
        merged = dict(review.get("rows", {})) if (
            review.get("qid") == qid and review.get("scope") == scope) else {}
        for sid, record in approved.items():
            if sid in unique:
                candidate = record["candidate"]
                merged.setdefault((sid, candidate["id"]), {
                    "source": unique[sid], "candidate": candidate, "approved": True,
                    "manualOverride": bool(record.get("manual")),
                    "note": _replacement.manual_note(unique[sid], candidate)})
        self._replacement_review = {"qid": qid, "scope": scope, "rows": merged}
        return {"key": key, "sources": list(unique.values()), "approved": {''')
# Clear reviewed candidates on sign-out, no reuse across accounts.
edit(b, '            self._logged_in = value\n', '''            self._logged_in = value
            if not value:
                stop = getattr(self, "_replacement_stop", None)
                if stop is not None:
                    stop.set()
                self._replacement_review = {}
''')
edit(q, 'title: "Waves Custom · Build 15"', 'title: "Waves Custom · Build 16"')
edit(q, '" CUSTOM · BUILD 15"', '" CUSTOM · BUILD 16"')
# QML update applied separately from a checked-in source fragment; no unrelated UI edits.
p = root / q
s = p.read_text(encoding="utf-8")
start = s.index("    Dialog {\n        id: replacementDialog\n")
end = s.index("    // The bridge's signed-in flag", start)
fragment = Path(__file__).with_name("replacement_b16.qmlpart").read_text(encoding="utf-8")
assert s.count("        id: replacementDialog\n") == 1
assert fragment.startswith("    Dialog {\n        id: replacementDialog\n") and fragment.endswith("\n")
p.write_text(s[:start] + fragment + s[end:], encoding="utf-8")
print("B16: local scoped navigation cache, explicit manual review, persisted choices, separate list and detail models")
