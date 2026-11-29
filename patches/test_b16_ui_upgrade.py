#!/usr/bin/env python3
"""Extend the real B15 QML runtime regression in the staged B16 test tree."""
import ast
import sys
from pathlib import Path
root = Path(sys.argv[1])
p = root / "tests/test_custom_build10.py"
s = p.read_text(encoding="utf-8")
def edit(old,new):
    global s
    assert s.count(old) == 1, (old[:120],s.count(old))
    s = s.replace(old,new,1)

edit('assert root.property("title") == "Waves Custom · Build 15"', 'assert root.property("title") == "Waves Custom · Build 16"')
edit('assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 15"', 'assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 16"')
edit('''        @Slot(int, int)
        def findReplacements(self, qid, offset):
            self.searches.append((qid, offset))
            if offset == 0:''','''        @Slot(int, result="QVariantMap")
        def replacementSnapshot(self, qid):
            if qid != 42:
                return {}
            sources = [source if i == 10 else dict(source, id=str(1000+i)) for i in range(20)]
            sources += [dict(source, id="999")] + [dict(source, id=str(1000+i)) for i in range(21,26)]
            return {"key":"fixture:42", "sources":sources, "approved":{
                sid: {"source":source, "candidate":candidate}
                for sid, cid in self.approved.items() if cid == candidate["id"]}}
        @Slot(int, int)
        @Slot(int, int, str, str)
        def findReplacements(self, qid, offset, sid="", manual=""):
            if sid:
                self.searches.append((qid, offset, sid, manual))
                src = source if sid == source["id"] else dict(source, id=sid)
                rows = [{"source":src, "candidate":candidate,
                         "approved":self.approved.get(sid) == candidate["id"],
                         "note":"Synthetic manual match"}]
                self.replacementResults.emit(qid, rows, "Manual catalogue match", offset, 26)
                return
            self.searches.append((qid, offset))
            if offset == 0:''')
edit('''    click(control("customPreviousReplacement"))
    assert bridge.searches[-1] == (42, 0)''','''    click(control("customPreviousReplacement"))
    assert bridge.searches == [(42,0),(42,20)], "Visited page must not re-query the catalogue"
    assert evaluate("reviewRows.length") == 20
    assert evaluate("mainRows.length") == 26, "Complete local source list is independent of searched pages"''')
edit('''    assert abs(listing.property("contentY") - initial_y) <= 1, "Second approval scrolled the list"
    assert control("customDownloadApproved").property("primary") is True''','''    assert abs(listing.property("contentY") - initial_y) <= 1, "Second approval scrolled the list"
    # Actual detail navigation, selection and query cache, not a string-only mock.
    before = len(bridge.searches)
    assert evaluate('openTrack("100000106")') is None or dialog.property("detailOpen")
    QTest.qWait(200)
    assert dialog.property("detailOpen")
    assert evaluate("detailRows.length") == 1
    assert evaluate('isCandidateApproved("100000106","100000107")')
    assert len(bridge.searches) == before
    click(control("customReplacementManualMode"))
    field = control("customReplacementManualQuery")
    assert field.setProperty("text", "Fixture Four manual query")
    click(control("customReplacementManualSearch"))
    assert bridge.searches[-1] == (42,0,"100000106","Fixture Four manual query")
    assert evaluate("detailRows.length") == 1
    assert dialog.property("reviewMessage") == "Manual catalogue match"
    before = len(bridge.searches)
    click(control("customNextTrack"))
    assert dialog.property("manualSource") == "1011"
    click(control("customPreviousTrack"))
    assert dialog.property("manualSource") == "100000106"
    assert field.property("text") == "Fixture Four manual query"
    assert dialog.property("searchMode") == "manual"
    assert dialog.property("reviewMessage") == "Manual catalogue match"
    assert evaluate("detailRows.length") == 1
    assert evaluate('isCandidateApproved("100000106","100000107")')
    assert len(bridge.searches) == before, "Track navigation must never issue a search"
    click(control("customReplacementAllTracks"))
    QTest.qWait(200)
    assert not dialog.property("detailOpen")
    assert evaluate("mainRows.length") == 26
    assert abs(listing.property("contentY") - initial_y) <= 1, "Back lost original scroll"
    assert len(bridge.searches) == before
    assert control("customDownloadApproved").property("primary") is True''')
edit('''    evaluate("showFor(42)")
    QTest.qWait(200)
    assert control("customDownloadApproved").property("enabled")
    click(control("customDownloadApproved"))''','''    evaluate("showFor(42)")
    QTest.qWait(200)
    assert control("customDownloadApproved").property("enabled")
    assert len(bridge.searches) == before, "Reopening same job reissued a search"
    evaluate('openTrack("100000106")')
    QTest.qWait(120)
    assert field.property("text") == "Fixture Four manual query"
    assert evaluate("detailRows.length") == 1
    assert evaluate('isCandidateApproved("100000106","100000107")')
    click(control("customReplacementAllTracks"))
    click(control("customDownloadApproved"))''')
ast.parse(s, filename=str(p))
p.write_text(s,encoding="utf-8")
p = root / "tests/test_custom_build15.py"
s = p.read_text(encoding="utf-8")
old='engine.rootContext().setContextProperty("modelData", {'
new='engine.rootContext().setContextProperty("shownRow", {'
assert s.count(old)==1
s=s.replace(old,new,1)
ast.parse(s,filename=str(p))
p.write_text(s,encoding="utf-8")
print("B16 extended actual Main.qml regression: no duplicate queries, detail state, scroll, approvals and reopen.")
