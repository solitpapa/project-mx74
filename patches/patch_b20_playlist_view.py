#!/usr/bin/env python3
"""B20: filter/sort the actual opened playlist, not its download or TIDAL order."""
import ast
import shutil
import sys
from pathlib import Path
root = Path(sys.argv[1])
here = Path(__file__).resolve().parent

def edit(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path, old[:140], s.count(old))
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")

p = "waves/waves_ui/backend.py"
edit(p, "from waves.helper.playlist_sort import added_date as _playlist_added_date, sort_playlists",
     "from waves.helper.playlist_sort import added_date as _playlist_added_date, sort_playlists, date_key as _playlist_date_key")
edit(p, "def _all_playlist_items(playlist, stop_check: Callable[[], None] | None = None) -> tuple[list, bool]:",
     "def _all_playlist_items(playlist, stop_check: Callable[[], None] | None = None, *, ceiling: int = 10000) -> tuple[list, bool]:")
edit(p, "    while off <= 10000:\n        if stop_check is not None:\n            stop_check()\n        page_items = playlist.items",
     "    while off <= ceiling:\n        if stop_check is not None:\n            stop_check()\n        page_items = playlist.items")
edit(p, "        # Browsing surface: a ceiling-truncated page is still\n            # worth rendering (see loadPlaylistTracks).\n            tracks, _complete = _all_playlist_items(obj)",
     "        # Only the opened playlist view gets the larger bounded scan.\n            # Keep all download/inline expansion callers at their old limits.\n            tracks, _complete = _all_playlist_items(obj, ceiling=25000)\n            if not _complete:\n                tracks = tracks[:25000]")
edit(p, '            items.append(row)\n        if kind == "album":\n            # Every row IS this album:',
     '''            if kind == "playlist":
                # tidalapi 0.8.11 maps /items wrapper.created into the
                # media item's date_added. Never use creation/release dates
                # or dates from a separate favorites lookup as a substitute.
                row["playlist_added"] = _playlist_date_key(getattr(t, "date_added", None))
                row["version"] = str(getattr(t, "version", "") or "")
            items.append(row)
        if kind == "album":
            # Every row IS this album:''')
edit(p, '                "num_tracks": len(tracks),\n                # Total play length',
     '                "num_tracks": len(tracks),\n                **({"playlist_scan_complete": _complete} if kind == "playlist" else {}),\n                # Total play length')
edit(p, '        media_id = str((payload.get("header") or {}).get("id") or "")\n        if not media_id:',
     '''        header = payload.get("header") or {}
        # A partial scan must never replace a complete ownership membership.
        if header.get("kind") == "playlist" and header.get("playlist_scan_complete") is False:
            return
        media_id = str(header.get("id") or "")
        if not media_id:''')
# Don't speculatively issue up to 251 requests just for a hover.
edit(p, '''        key = f"item:{kind}:{media_id}"
        cached = self._browse_pages.get(key)
        if cached is not None:
            # Known page (maybe restored from disk at launch):''',
     '''        key = f"item:{kind}:{media_id}"
        cached = self._browse_pages.get(key)
        if cached is None and kind == "playlist":
            known = self._objs.get("playlist", {}).get(media_id)
            if known is not None and int(getattr(known, "num_tracks", 0) or 0) + max(0, int(getattr(known, "num_videos", 0) or 0)) > 500:
                return
        if cached is not None:
            # Known page (maybe restored from disk at launch):''')

shutil.copyfile(here / "PlaylistTrackView.js", root / "waves/waves_ui/qml/PlaylistTrackView.js")
p = "waves/waves_ui/qml/Main.qml"
edit(p, "import QtMultimedia\n\nApplicationWindow", 'import QtMultimedia\nimport "PlaylistTrackView.js" as PlaylistTrackView\n\nApplicationWindow')
edit(p, 'title: "Waves Custom · Build 19"', 'title: "Waves Custom · Build 20"')
edit(p, '" CUSTOM · BUILD 19"', '" CUSTOM · BUILD 20"')
edit(p, '''        readonly property var items: growth ? ((sec.items || []).concat(growth.items)) : ((sec && sec.items) || [])''',
     '''        readonly property var sourceItems: growth ? ((sec.items || []).concat(growth.items)) : ((sec && sec.items) || [])
        readonly property bool playlistView: !landing && !!sec && sec.rowKind === "tracks"
            && !!root.browsePage && !!root.browsePage.header && root.browsePage.header.kind === "playlist"
        objectName: playlistView ? "customPlaylistTrackSection" : ""
        property string playlistQuery: ""
        property string playlistOrder: "original"
        property bool playlistAscending: true
        // Search all fetched positions. Limit only the visual shells, not
        // the search/sort input; avoid building 25,000 QML Loader objects.
        readonly property int playlistPageSize: 500
        readonly property var playlistMatches: playlistView
            ? PlaylistTrackView.visibleRows(sourceItems, playlistQuery, playlistOrder, playlistAscending) : []
        property int playlistPage: playlistView ? PlaylistTrackView.pageFor(playlistMatches, root.browseHighlightId, playlistPageSize) : 0
        readonly property int playlistPages: Math.max(1, Math.ceil(playlistMatches.length / playlistPageSize))
        readonly property int playlistCurrentPage: Math.max(0, Math.min(playlistPage, playlistPages - 1))
        readonly property var items: playlistView
            ? playlistMatches.slice(playlistCurrentPage * playlistPageSize, (playlistCurrentPage + 1) * playlistPageSize)
            : sourceItems
        function applyPlaylistFilter() {
            if (!playlistView) return
            playlistPage = 0
            playlistQuery = playlistFilterField.text
        }
        function changePlaylistOrder(order) {
            if (!playlistView) return
            playlistPage = 0
            playlistOrder = order
            playlistAscending = order !== "added" && order !== "release"
        }
        function flipPlaylistOrder() {
            if (playlistOrder === "original") return
            playlistPage = 0
            playlistAscending = !playlistAscending
        }
        function movePlaylistPage(delta) {
            playlistPage = Math.max(0, Math.min(playlistCurrentPage + delta, playlistPages - 1))
            if (pane) pane.contentY = Math.max(0, Math.min(secTop - 8, pane.contentHeight - pane.height))
        }''')
edit(p, "visible: !bsec.artStyle && bsec.showHeadline\n            label:",
     "visible: !bsec.playlistView && !bsec.artStyle && bsec.showHeadline\n            label:")
edit(p, "visible: bsec.artStyle && bsec.showHeadline\n            textFormat:",
     "visible: !bsec.playlistView && bsec.artStyle && bsec.showHeadline\n            textFormat:")
edit(p, '''        // full-listing wrap grid (drilled "show more" pages).''',
     '''        RowLayout {
            visible: bsec.playlistView
            width: parent.width; spacing: 8
            Text {
                textFormat: Text.PlainText
                text: bsec.playlistQuery === "" ? bsec.sourceItems.length + " tracks"
                    : bsec.playlistMatches.length + " / " + bsec.sourceItems.length + " tracks"
                color: root.textHi; font.pixelSize: 17; font.bold: true
                Layout.fillWidth: true; elide: Text.ElideRight
            }
            TextField {
                id: playlistFilterField
                objectName: "customPlaylistTrackFilter"
                Layout.preferredWidth: Math.min(280, Math.max(135, bsec.width * 0.30))
                implicitHeight: 40
                color: root.textHi; placeholderTextColor: root.textLo
                placeholderText: "Filter tracks…"; selectByMouse: true
                font.pixelSize: 14
                Accessible.name: "Filter tracks in this playlist"
                background: Rectangle { radius: 8; color: root.surface2; border.color: playlistFilterField.activeFocus ? root.accent : root.outline }
                onTextChanged: playlistFilterDelay.restart()
                onAccepted: { playlistFilterDelay.stop(); bsec.applyPlaylistFilter() }
                Keys.onEscapePressed: { text = ""; playlistFilterDelay.stop(); bsec.applyPlaylistFilter() }
                Timer { id: playlistFilterDelay; interval: 160; onTriggered: bsec.applyPlaylistFilter() }
            }
            Button {
                objectName: "customPlaylistTrackClear"
                visible: playlistFilterField.text !== ""
                text: "×"; implicitWidth: 34; implicitHeight: 40
                contentItem: Text { textFormat: Text.PlainText; text: parent.text; color: root.textHi; font.pixelSize: 18; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                background: Rectangle { radius: 8; color: root.surface2; border.color: root.outline }
                onClicked: { playlistFilterField.text = ""; playlistFilterDelay.stop(); bsec.applyPlaylistFilter(); playlistFilterField.forceActiveFocus() }
            }
            ComboBox {
                id: playlistSortBox
                objectName: "customPlaylistTrackSort"
                implicitWidth: 150; implicitHeight: 40
                model: ["Original order", "Date added", "Release date", "Track title", "Artist"]
                readonly property var keys: ["original", "added", "release", "title", "artist"]
                currentIndex: Math.max(0, keys.indexOf(bsec.playlistOrder))
                onActivated: function(index) { bsec.changePlaylistOrder(keys[index]) }
                background: Rectangle { radius: 8; color: root.surface2; border.color: playlistSortBox.popup.visible ? root.accent : root.outline }
                contentItem: Text { textFormat: Text.PlainText; text: playlistSortBox.displayText; color: root.textHi; font.pixelSize: 14; leftPadding: 10; rightPadding: 24; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
                delegate: ItemDelegate {
                    width: playlistSortBox.width
                    contentItem: Text { textFormat: Text.PlainText; text: modelData; color: root.textHi; verticalAlignment: Text.AlignVCenter }
                    background: Rectangle { color: highlighted ? root.surface3 : root.surface2 }
                    highlighted: playlistSortBox.highlightedIndex === index
                }
            }
            Button {
                objectName: "customPlaylistTrackDirection"
                enabled: bsec.playlistOrder !== "original"
                text: bsec.playlistAscending ? "↑" : "↓"
                implicitWidth: 42; implicitHeight: 40
                Accessible.name: "Reverse playlist display sort"
                contentItem: Text { textFormat: Text.PlainText; text: parent.text; color: parent.enabled ? root.textHi : root.textDim; font.pixelSize: 20; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                background: Rectangle { radius: 8; color: root.surface2; border.color: root.outline }
                onClicked: bsec.flipPlaylistOrder()
            }
        }
        Text {
            visible: bsec.playlistView && (bsec.playlistOrder === "added" || (root.browsePage.header.playlist_scan_complete !== true))
            width: parent.width; wrapMode: Text.WordWrap
            textFormat: Text.PlainText
            text: (root.browsePage && root.browsePage.header && root.browsePage.header.playlist_scan_complete !== true
                ? "Playlist snapshot not confirmed complete; reopening refreshes the list. " : "")
                + (bsec.playlistOrder === "added" ? "Date column: added to playlist. Unknown dates are last in both directions." : "")
            color: root.textLo; font.pixelSize: 12
        }
        component PlaylistTrackPager: RowLayout {
            visible: bsec.playlistView && bsec.playlistPages > 1
            width: bsec.width; spacing: 8
            Text {
                Layout.fillWidth: true; textFormat: Text.PlainText
                text: (bsec.playlistCurrentPage * bsec.playlistPageSize + 1) + "–"
                    + Math.min((bsec.playlistCurrentPage + 1) * bsec.playlistPageSize, bsec.playlistMatches.length)
                    + " of " + bsec.playlistMatches.length
                color: root.textLo
            }
            Button { text: "Previous"; enabled: bsec.playlistCurrentPage > 0; onClicked: bsec.movePlaylistPage(-1) }
            Text { textFormat: Text.PlainText; text: (bsec.playlistCurrentPage + 1) + " / " + bsec.playlistPages; color: root.textLo }
            Button { text: "Next"; enabled: bsec.playlistCurrentPage + 1 < bsec.playlistPages; onClicked: bsec.movePlaylistPage(1) }
        }
        PlaylistTrackPager {}
        Text {
            visible: bsec.playlistView && bsec.playlistMatches.length === 0 && bsec.playlistQuery !== ""
            width: parent.width; textFormat: Text.PlainText
            text: "No matching tracks"; color: root.textLo; topPadding: 16; bottomPadding: 16
        }
        // full-listing wrap grid (drilled "show more" pages).''')
# QML inline components cannot be nested. Lift the pager to a sibling of
# BrowseSection, using an explicit section reference rather than captured IDs.
q = root / p
s = q.read_text(encoding="utf-8")
start = s.index("        component PlaylistTrackPager: RowLayout {")
end = s.index("        PlaylistTrackPager {}", start)
part = s[start:end]
part = part.replace("component PlaylistTrackPager: RowLayout {\n", "component PlaylistTrackPager: RowLayout {\n            required property var section\n")
part = part.replace("bsec.", "section.")
part = "\n".join(line[4:] if line.startswith("    ") else line for line in part.split("\n"))
s = s[:start] + s[end:]
s = s.replace("        PlaylistTrackPager {}", "        PlaylistTrackPager { section: bsec }", 1)
anchor = "    component BrowseSection: Column {"
assert s.count(anchor) == 1
q.write_text(s.replace(anchor, part + "\n" + anchor, 1), encoding="utf-8")
edit(p, '''        // Sub-page links (genre / mood / decade / label tiles).''',
     '''        PlaylistTrackPager { section: bsec }
        // Sub-page links (genre / mood / decade / label tiles).''')
edit(p, '        property string date: ""\n        property string duration: ""\n        property int durationSec: 0',
     '        property string date: ""\n        property string playlistAddedDate: ""\n        property bool showPlaylistAdded: false\n        property string duration: ""\n        property int durationSec: 0')
edit(p, '''                Text { textFormat: Text.PlainText; text: root.dateText(date !== "" ? date : year); color: root.textLo; font.family: root.mono; font.pixelSize: 12; Layout.preferredWidth: 84; Layout.alignment: Qt.AlignVCenter }
                Text { textFormat: Text.PlainText; text: duration;''',
     '''                Text {
                    textFormat: Text.PlainText
                    text: trow.showPlaylistAdded ? (trow.playlistAddedDate ? root.dateText(trow.playlistAddedDate.slice(0,10)) : "—")
                          : root.dateText(trow.date !== "" ? trow.date : trow.year)
                    color: root.textLo; font.family: root.mono; font.pixelSize: 12; Layout.preferredWidth: 84; Layout.alignment: Qt.AlignVCenter
                    HoverHandler { id: playlistDateHover }
                    ToolTip.visible: playlistDateHover.hovered && (trow.showPlaylistAdded || trow.playlistAddedDate !== "")
                    ToolTip.text: "Release: " + (root.dateText(trow.date !== "" ? trow.date : trow.year) || "unknown")
                        + "\\nAdded: " + (trow.playlistAddedDate ? root.dateText(trow.playlistAddedDate.slice(0,10)) : "unknown")
                }
                Text { textFormat: Text.PlainText; text: duration;''')
edit(p, '''                        duration: btrLd.row.duration || ""; durationSec: btrLd.row.duration_sec || 0; quality: btrLd.row.quality || "";''',
     '''                        playlistAddedDate: bsec.playlistView ? (btrLd.row.playlist_added || "") : ""
                        showPlaylistAdded: bsec.playlistView && bsec.playlistOrder === "added"
                        duration: btrLd.row.duration || ""; durationSec: btrLd.row.duration_sec || 0; quality: btrLd.row.quality || "";''')
p = "tests/test_custom_build10.py"
edit(p, 'assert root.property("title") == "Waves Custom · Build 19"',
     'assert root.property("title") == "Waves Custom · Build 20"')
edit(p, 'assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 19"',
     'assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 20"')
print("PASS: B20 local whole-playlist filter/sort, original position identity, bounded visual pages; download paths untouched")
