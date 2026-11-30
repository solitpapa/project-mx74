#!/usr/bin/env python3
"""Approved B18 UI: separate catalogue mutation buttons, no implicit edits."""
from pathlib import Path
import sys
root = Path(sys.argv[1])
p = root / "waves/waves_ui/qml/Main.qml"
s = p.read_text(encoding="utf-8")
def edit(old,new,n=1):
    global s
    assert s.count(old)==n, (old[:120],s.count(old),n)
    s=s.replace(old,new)
edit('title: "Waves Custom · Build 16"', 'title: "Waves Custom · Build 18"')
edit('" CUSTOM · BUILD 16"', '" CUSTOM · BUILD 18"')
edit('        property bool searchBusy: false\n', '''        property bool searchBusy: false
        property bool editBusy: false
        property var editResults: ({})
        property string confirmRemoveId: ""
        function requestPlaylistEdit(sid, cid, action) {
            if (searchBusy || editBusy) return
            if (action === "remove" && confirmRemoveId !== sid) {
                confirmRemoveId = sid
                reviewMessage = "Confirm removal of this original from the TIDAL playlist. No local files will be removed."
                return
            }
            confirmRemoveId = ""
            editBusy = true
            reviewMessage = action === "add" ? "Adding to playlist..." : "Removing original from playlist..."
            if (!waves.editReplacementPlaylist(qid, sid, cid, action)) {
                editBusy = false
                reviewMessage = "Playlist edit could not start. Finish active downloads or refresh."
            }
        }
''')
edit('                onClicked: replacementDialog.close()\n', '                enabled: !replacementDialog.editBusy\n                onClicked: replacementDialog.close()\n')
edit('            sessionKey = ""; allSources = []; reviewRows = []; pageCache = ({})', '            editBusy = false; editResults = ({}); confirmRemoveId = ""\n            sessionKey = ""; allSources = []; reviewRows = []; pageCache = ({})')
edit('            if (searchBusy) return\n            var src = sourceFor(sid)', '            if (searchBusy || editBusy) return\n            confirmRemoveId = ""\n            var src = sourceFor(sid)')
edit('            if (searchBusy || !detailOpen) return\n            rememberDetail()', '            if (searchBusy || editBusy || !detailOpen) return\n            confirmRemoveId = ""\n            rememberDetail()')
edit('            if (searchBusy) return\n            manualSource = ""; requestSource = ""; requestMode = ""', '            if (searchBusy || editBusy) return\n            confirmRemoveId = ""\n            manualSource = ""; requestSource = ""; requestMode = ""')
edit('            if (!detailOpen || searchBusy) return', '            if (!detailOpen || searchBusy || editBusy) return')
edit('            qid = q\n            if (snapshot.sources', '            qid = q\n            editResults = waves.playlistEditSnapshot(q)\n            if (snapshot.sources')
edit('            qid = -1\n            waves.cancelReplacementSearch()', '            qid = -1\n            confirmRemoveId = ""; editBusy = false\n            waves.cancelReplacementSearch()')
edit('!replacementDialog.searchBusy', '!replacementDialog.searchBusy && !replacementDialog.editBusy', n=s.count('!replacementDialog.searchBusy'))
edit('Layout.preferredHeight: 68\n                radius: 8; color: root.surface2; border.color: root.border1', 'Layout.preferredHeight: 104\n                radius: 8; color: root.surface2; border.color: root.border1')
edit('''                    Text { text: "ORIGINAL TRACK"; color: root.textLo; font.pixelSize: 11 }''', '''                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            Layout.fillWidth: true
                            color: root.textLo; font.pixelSize: 11; textFormat: Text.PlainText
                            text: replacementDialog.editResults["remove:" + replacementDialog.detailSource.id] ? "REMOVED FROM PLAYLIST (VERIFIED)" : "ORIGINAL TRACK"
                        }
                        SpecBtn {
                            objectName: "customCancelPlaylistRemoval"
                            label: "CANCEL"
                            visible: replacementDialog.confirmRemoveId !== ""
                            enabled: !replacementDialog.editBusy
                            onClicked: replacementDialog.confirmRemoveId = ""
                        }
                        SpecBtn {
                            objectName: "customRemoveOriginalFromPlaylist"
                            danger: true
                            label: replacementDialog.confirmRemoveId === replacementDialog.detailSource.id ? "CONFIRM REMOVE" : "REMOVE FROM PLAYLIST"
                            enabled: !!replacementDialog.detailSource.id && !replacementDialog.searchBusy && !replacementDialog.editBusy && !replacementDialog.editResults["remove:" + replacementDialog.detailSource.id]
                            onClicked: replacementDialog.requestPlaylistEdit(replacementDialog.detailSource.id, "", "remove")
                        }
                    }''')
edit('''                    Text { Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; color: root.textLo; text: (replacementDialog.detailSource.duration || 0) + " s · " + (replacementDialog.detailSource.album || "") + " · ID " + (replacementDialog.detailSource.id || "") }''', '''                    Text {
                        Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; color: root.textLo
                        text: "Version: " + (replacementDialog.detailSource.version || "Not supplied") + " · " + (replacementDialog.detailSource.duration || 0) + " s · " + (replacementDialog.detailSource.album || "") + " · ISRC " + (replacementDialog.detailSource.isrc || "—") + " · ID " + (replacementDialog.detailSource.id || "")
                        ToolTip.visible: originalMetaHover.hovered && truncated
                        ToolTip.text: text
                        HoverHandler { id: originalMetaHover }
                    }''')
# Keep the layout compact: approval and add are in their own button column.
edit('''                    SpecBtn {
                        objectName: "customApproveCandidate"''', '''                    ColumnLayout {
                        spacing: 5
                    SpecBtn {
                        objectName: "customApproveCandidate"''')
edit('''                        onClicked: replacementDialog.setCandidateApproval(sourceId, candidateId, !approvedNow, !!shownRow.manualOverride, shownRow)
                    }
                }
            }
        }
    }
    Connections {
        target: waves
        function onReplacementResults''', '''                        onClicked: replacementDialog.setCandidateApproval(sourceId, candidateId, !approvedNow, !!shownRow.manualOverride, shownRow)
                    }
                    SpecBtn {
                        objectName: "customAddCandidateToPlaylist"
                        Layout.preferredWidth: 150
                        property string candidateId: shownRow.candidate.id || ""
                        property bool addedNow: !!replacementDialog.editResults["add:" + candidateId]
                        visible: !!candidateId
                        enabled: !replacementDialog.searchBusy && !replacementDialog.editBusy && !shownRow.blocked && !addedNow
                        label: addedNow ? "ADDED TO PLAYLIST" : "ADD TO PLAYLIST"
                        onClicked: replacementDialog.requestPlaylistEdit(modelData.source.id, candidateId, "add")
                    }
                    }
                }
            }
        }
    }
    Connections {
        target: waves
        function onPlaylistEditResult(qid, sid, cid, action, ok, message) {
            if (replacementDialog.qid !== qid) return
            replacementDialog.editBusy = false
            replacementDialog.reviewMessage = message
            if (ok) {
                var results = replacementDialog.copyMap(replacementDialog.editResults)
                results[action === "remove" ? "remove:" + sid : "add:" + cid] = true
                replacementDialog.editResults = results
            }
        }
        function onReplacementResults''')
edit('''                    if (row.artist && !copy[i].artist) copy[i].artist = row.artist
                    found = true''', '''                    if (row.artist && !copy[i].artist) copy[i].artist = row.artist
                    if (row.version || !copy[i].title) {
                        copy[i].title = row.title || copy[i].title
                        copy[i].version = row.version || copy[i].version
                    }
                    found = true''')
edit('''                                    artist: row.artist || "", duration: row.duration, status: row.status, pct: row.pct,''', '''                                    artist: row.artist || "", version: row.version || "", duration: row.duration, status: row.status, pct: row.pct,''')
# Explicit version in a tooltip for the narrow queue ledger; text remains the
# full title and can be copied via the CSV without elision.
edit('''                                            ToolTip.visible: ledgerTitleHover.hovered && truncated
                                            ToolTip.text: text''', '''                                            ToolTip.visible: ledgerTitleHover.hovered
                                            ToolTip.text: text + (td.version ? "\\nVersion: " + td.version : "")''')
p.write_text(s,encoding="utf-8")
print("PASS: B18 explicit add, two-step remove, confirmed result badges, full metadata tooltip")
