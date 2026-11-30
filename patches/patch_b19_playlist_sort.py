#!/usr/bin/env python3
"""B19: repair local My Tidal playlist date sorting on the verified B18 tree."""
import ast
import shutil
import sys
from pathlib import Path
root = Path(sys.argv[1])
here = Path(__file__).resolve().parent

def edit(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path, old[:150], s.count(old))
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")

shutil.copyfile(here / "playlist_sort.py", root / "waves/helper/playlist_sort.py")
p = "waves/helper/collection_paging.py"
edit(p, "from tidalapi.exceptions import TooManyRequests\n",
     "from tidalapi.exceptions import TooManyRequests\nfrom waves.helper.playlist_sort import capture\n")
edit(p, "def _take_rows(items: list, parse: Callable[[dict], Any], seen: set[str], listing: Listing) -> tuple[int, int]:",
     """def _take_rows(items: list, parse: Callable[[dict], Any], seen: set[str], listing: Listing,
               *, playlists: bool = False, date_desc: bool = False) -> tuple[int, int]:""")
edit(p, "        seen.add(key)\n        listing.rows.append(row)",
     """        seen.add(key)
        if playlists:
            capture(row, item, len(listing.rows) if date_desc else None)
        listing.rows.append(row)""")
edit(p, "        fresh, bad = _take_rows(items, parse, seen, listing)",
     """        fresh, bad = _take_rows(items, parse, seen, listing,
                                playlists=include_only == "PLAYLIST",
                                date_desc=order == "DATE" and direction == "DESC")""")
p = "waves/helper/tidal.py"
edit(p, "from waves.helper.collection_paging import page_listing\n",
     "from waves.helper.collection_paging import page_listing\nfrom waves.helper.playlist_sort import merge_date\n")
edit(p, "            by_id.setdefault(str(playlist.id), playlist)",
     """            previous = by_id.setdefault(str(playlist.id), playlist)
            if previous is not playlist:
                merge_date(previous, playlist)""")
p = "waves/helper/folders.py"
edit(p, 'listing = page_listing(session, node.id, "PLAYLIST", _parse_folder_playlist(session))',
     'listing = page_listing(session, node.id, "PLAYLIST", _parse_folder_playlist(session), order="DATE", direction="DESC")')
p = "waves/waves_ui/backend.py"
edit(p, "from waves.helper.folders import FOLDER_PATH_TOKEN, apply_folder_path, walk_playlist_tree\n",
     "from waves.helper.folders import FOLDER_PATH_TOKEN, apply_folder_path, walk_playlist_tree\nfrom waves.helper.playlist_sort import added_date as _playlist_added_date, sort_playlists\n")
edit(p, '"added": _date_added(playlist),', '"added": _playlist_added_date(playlist),')
edit(p, "    def _library_page(self, category: str, offset: int, limit: int, order_override=None) -> tuple[list, bool]:",
     """    def _library_page(self, category: str, offset: int, limit: int, order_override=None,
                      *, reuse_media_lists: bool = False) -> tuple[list, bool]:""")
edit(p, 'lists, tree = self._media_lists(refresh=offset == 0, walk=category == "playlists")',
     'lists, tree = self._media_lists(refresh=offset == 0 and not reuse_media_lists, walk=category == "playlists")')
edit(p, "                full = self._sort_local_library(full, order_spec)\n                roots = sorted(",
     "                full = sort_playlists(full, order_spec)\n                roots = sorted(")
edit(p, "        rows = [self._folder_dict(n, tree) for n in subs] + [self._playlist_dict(p) for p in node.playlists]",
     """        order = getattr(self, "_lib_sort", {}).get("playlists") or ("date", "desc")
        rows = [self._folder_dict(n, tree) for n in subs] + [
            self._playlist_dict(p) for p in sort_playlists(node.playlists, order)]""")
edit(p, "    def loadLibrary(self, category: str, quiet: bool = False) -> None:",
     "    def loadLibrary(self, category: str, quiet: bool = False, *, reuse_media_lists: bool = False) -> None:")
edit(p, "                items, more = self._library_page(category, 0, _LIBRARY_PAGE)",
     """                if reuse_media_lists:
                    items, more = self._library_page(category, 0, _LIBRARY_PAGE, reuse_media_lists=True)
                else:
                    items, more = self._library_page(category, 0, _LIBRARY_PAGE)""")
edit(p, "        self._lib_loading.discard(category)\n        self.loadLibrary(category)\n\n    @Slot()",
     """        self._lib_loading.discard(category)
        if category == "playlists":
            self.loadLibrary(category, reuse_media_lists=True)
        else:
            self.loadLibrary(category)

    @Slot()""")
p = "waves/waves_ui/qml/Main.qml"
edit(p, 'title: "Waves Custom · Build 18"', 'title: "Waves Custom · Build 19"')
edit(p, '" CUSTOM · BUILD 18"', '" CUSTOM · BUILD 19"')
edit(p, '        waves.setLibrarySort(cat, key, asc ? "asc" : "desc")',
     '''        waves.setLibrarySort(cat, key, asc ? "asc" : "desc")
        if (cat === "playlists" && root.plCurrentFolder !== "") {
            // The folder has an independent model; a root reload cannot reorder it.
            var stack = root.plFolderStack.map(function(entry) {
                return { id: entry.id, title: entry.title, y: 0 }
            })
            root.plFolderStack = stack
            libFolderList.pendingY = 0
            waves.openPlaylistFolder(root.plCurrentFolder)
        }''')
edit(p, '                    id: libSortBox\n',
     '''                    id: libSortBox
                    ToolTip.visible: hovered && root.libraryCategory === "playlists" && root.libSortGet("playlists").key === "date"
                    ToolTip.text: "Uses actual collection-added dates where supplied. Undated playlists follow TIDAL's date order; playlists with neither date nor rank remain last."
''')
p = "tests/test_custom_build10.py"
edit(p, 'assert root.property("title") == "Waves Custom · Build 18"',
        'assert root.property("title") == "Waves Custom · Build 19"')
edit(p, 'assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 18"',
        'assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 19"')
# Real QML function call, with an isolated fake bridge for the remote boundary.
edit(p, "            self.edit_results = {}\n",
     """            self.edit_results = {}
            self.sort_calls = []
            self.folder_calls = []

        @Slot(str, str, str)
        def setLibrarySort(self, cat, order, direction):
            self.sort_calls.append((cat, order, direction))

        @Slot(str)
        def openPlaylistFolder(self, fid):
            self.folder_calls.append(fid)
""")
edit(p, '    assert root.property("supportNoteEnabled") is False\n',
     '''    # Exercise the actual QML sort handler, including the independent
    # folder model refresh, and restore the initial state for B18 scenarios.
    def sort_expr(code):
        e = QQmlExpression(engine.rootContext(), root, code)
        result = e.evaluate()
        assert not e.hasError(), e.error().toString()
        return result[0] if isinstance(result, tuple) else result
    sort_expr('libApplySort("playlists", "date", true)')
    assert bridge.sort_calls[-1] == ("playlists", "date", "asc")
    assert bridge.folder_calls == []
    sort_expr('plFolderStack = [{id:"f1", title:"Folder", y:42}]; plCurrentFolder = "f1"')
    sort_expr('libApplySort("playlists", "date", false)')
    assert bridge.sort_calls[-1] == ("playlists", "date", "desc")
    assert bridge.folder_calls == ["f1"]
    assert sort_expr("plFolderStack[0].y") == 0
    sort_expr('libApplySort("playlists", "name", true)')
    assert bridge.folder_calls == ["f1", "f1"]
    assert bridge.sort_calls[-1] == ("playlists", "name", "asc")
    sort_expr('plFolderReset(); libSort = ({})')
    assert root.property("supportNoteEnabled") is False
''')
print("PASS: B19 collection dates, reversible cached fallback, folder sort, no TIDAL transfer changes")
