#!/usr/bin/env python3
"""Exercise new controls in B16's real QML runtime regression."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"tests/test_custom_build10.py"
s=p.read_text()
def edit(old,new):
    global s
    assert s.count(old)==1, (old[:120],s.count(old))
    s=s.replace(old,new,1)
edit('assert root.property("title") == "Waves Custom · Build 16"','assert root.property("title") == "Waves Custom · Build 18"')
edit('assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 16"','assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 18"')
edit('            self.downloads = []','            self.downloads = []\n            self.playlist_edits = []\n            self.edit_results = {}')
edit('        @Slot(int, result=bool)\n        def downloadApprovedReplacements(self, qid):','''        @Slot(int, result="QVariantMap")
        def playlistEditSnapshot(self, qid):
            return dict(self.edit_results)
        @Slot(int, str, str, str, result=bool)
        def editReplacementPlaylist(self, qid, sid, cid, action):
            self.playlist_edits.append((qid, sid, cid, action))
            self.edit_results["remove:" + sid if action == "remove" else "add:" + cid] = True
            self.playlistEditResult.emit(qid, sid, cid, action, True, "Verified")
            return True

        @Slot(int, result=bool)
        def downloadApprovedReplacements(self, qid):''')
edit('''    click(control("customReplacementAllTracks"))
    click(control("customDownloadApproved"))''','''    # Exercise actual detail-delegate buttons. Local approval stays independent
    # of each remote playlist operation; the fake bridge never contacts TIDAL.
    detail = control("customReplacementDetailList")
    add_controls = []
    def visit_add(item):
        if (item.objectName() == "customAddCandidateToPlaylist" and item.property("visible")
                and item.property("candidateId") == candidate["id"]):
            add_controls.append(item)
        for child in item.childItems():
            visit_add(child)
    visit_add(detail)
    assert len(add_controls) == 1
    click(add_controls[0])
    assert bridge.playlist_edits == [(42,source["id"],candidate["id"],"add")]
    assert add_controls[0].property("label") == "ADDED TO PLAYLIST"
    assert evaluate('isCandidateApproved("100000106","100000107")')
    remove = control("customRemoveOriginalFromPlaylist")
    click(remove)
    assert len(bridge.playlist_edits) == 1
    assert remove.property("label") == "CONFIRM REMOVE"
    click(control("customCancelPlaylistRemoval"))
    assert remove.property("label") == "REMOVE FROM PLAYLIST"
    click(remove)
    click(remove)
    assert bridge.playlist_edits[-1] == (42,source["id"],"","remove")
    assert len(bridge.playlist_edits) == 2 and not remove.property("enabled")
    assert evaluate('isCandidateApproved("100000106","100000107")')
    click(control("customReplacementAllTracks"))
    click(control("customDownloadApproved"))''')
p.write_text(s)
print("B18 UI regression extended without dropping B16 navigation assertions")
