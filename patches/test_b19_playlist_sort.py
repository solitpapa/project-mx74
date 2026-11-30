"""B19 regression of raw date capture and reversible, cached playlist sorting."""
from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from _collection_server import CollectionServer, playlist_row
from waves.helper.playlist_sort import added_date, capture, date_key, sort_playlists
from waves.helper.tidal import user_media_lists
from waves.helper.folders import FolderNode, FolderTree, walk_playlist_tree
from waves.waves_ui.backend import WavesBridge

def ids(rows):
    return [str(x.id) for x in rows]

def row(ident, name=None, date=None, rank=None):
    value = SimpleNamespace(id=ident, name=name or ident, num_tracks=1,
                            user_date_added=None, created="2020-01-01T00:00:00Z")
    capture(value, {"dateAdded":date}, rank)
    return value

@pytest.mark.parametrize("value", ["", None, "invalid", "2026-99-31", 123])
def test_bad_dates_are_unknown(value):
    assert date_key(value) == ""

def test_utc_date_normalization():
    assert date_key("2026-11-30T12:00:00+02:00") == date_key("2026-11-30T10:00:00Z")
    assert date_key(datetime(2026,11,30,10,tzinfo=timezone.utc)) == date_key("2026-11-30T10:00:00Z")

def test_wrapper_date_survives_parser_which_only_reads_data():
    raw = playlist_row("p")
    raw["dateAdded"] = "2026-11-30T10:00:00Z"
    raw["data"]["created"] = "2020-01-01T00:00:00Z"
    server = CollectionServer(by_order={"DATE":[raw]},count=1)
    item, = user_media_lists(server.session())["playlists"]
    assert added_date(item) == date_key(raw["dateAdded"])
    assert item._waves_collection_rank == 0

def test_explicit_nested_date_and_real_parsed_date():
    p = SimpleNamespace(user_date_added="2026-10-01T00:00:00Z")
    capture(p, {"data":{"dateAdded":"2026-11-01T00:00:00Z"}}, 3)
    assert added_date(p) == date_key("2026-11-01T00:00:00Z")
    p = SimpleNamespace(user_date_added="2026-10-01T00:00:00Z")
    capture(p, {"data":{"created":"2026-11-01T00:00:00Z"}}, 4)
    assert added_date(p) == date_key("2026-10-01T00:00:00Z")

def test_creation_and_last_track_date_are_never_collection_added():
    p = SimpleNamespace(created="2026-01-01",last_item_added_at="2026-11-30")
    capture(p, {"created":"2025-01-01","data":{"created":"2026-01-01","lastItemAddedAt":"2026-11-30"}},0)
    assert added_date(p) == ""

def test_known_dates_both_directions_not_alphabetical():
    items = [row("new","Z", "2026-11-30",0), row("old","A","2026-01-01",2), row("mid","M","2026-07-01",1)]
    assert ids(sort_playlists(items,("date","desc"))) == ["new","mid","old"]
    assert ids(sort_playlists(items,("date","asc"))) == ["old","mid","new"]
    assert ids(items) == ["new","old","mid"]
    assert ids(sort_playlists(items,("name","asc"))) == ["old","mid","new"]
    assert ids(sort_playlists(items,("name","desc"))) == ["new","mid","old"]

def test_no_dates_reverses_real_server_order_without_refetch():
    server = CollectionServer(by_order={"DATE":["zebra","apple","mango"]},count=3)
    rows = user_media_lists(server.session())["playlists"]
    calls = len(server.calls)
    assert ids(sort_playlists(rows,("date","desc"))) == ["zebra","apple","mango"]
    assert ids(sort_playlists(rows,("date","asc"))) == ["mango","apple","zebra"]
    assert len(server.calls)==calls

def test_rank_is_global_across_cursor_pages():
    expected = [f"p{i}" for i in range(137)]
    server = CollectionServer(by_order={"DATE":expected},count=137)
    items=user_media_lists(server.session())["playlists"]
    assert [x._waves_collection_rank for x in items] == list(range(137))
    assert ids(sort_playlists(items,("date","asc"))) == expected[::-1]

def test_name_fill_unknown_date_is_last_not_falsely_newest():
    server=CollectionServer(by_order={"DATE":["p1","p2"],"NAME":["p3","p2","p1"]},count=3)
    items=user_media_lists(server.session())["playlists"]
    assert items[-1]._waves_collection_rank is None
    assert ids(sort_playlists(items,("date","desc"))) == ["p1","p2","p3"]
    assert ids(sort_playlists(items,("date","asc"))) == ["p2","p1","p3"]

def test_name_fill_can_recover_explicit_date_without_overwriting_rank():
    raw=playlist_row("p1")
    raw["dateAdded"]="2026-11-30"
    server=CollectionServer(by_order={"DATE":["p1"],"NAME":["p2",raw]},count=2)
    items=user_media_lists(server.session())["playlists"]
    assert items[0]._waves_collection_rank==0
    assert added_date(items[0])==date_key("2026-11-30")

def test_mixed_known_ranked_and_unknown_keeps_unknown_last():
    items=[row("unknown"),row("new",date="2026-11-30"),row("rank1",rank=1),
           row("old",date="2026-01-01"),row("rank2",rank=2)]
    assert ids(sort_playlists(items,("date","desc"))) == ["new","old","rank1","rank2","unknown"]
    assert ids(sort_playlists(items,("date","asc"))) == ["old","new","rank2","rank1","unknown"]

def test_tied_dates_have_repeatable_bidirectional_order():
    items=[row("p1",date="2026-11-30",rank=0),row("p2",date="2026-11-30",rank=1)]
    assert ids(sort_playlists(items,("date","desc"))) == ["p1","p2"]
    assert ids(sort_playlists(items,("date","asc"))) == ["p2","p1"]

def test_nested_folder_sweep_uses_date_order_and_preserves_every_row():
    server=CollectionServer(folders={"root":[("f1","One")],"f1":[("f2","Two")]},
                            playlists={"f1":["p1","p2"],"f2":["p3","p4"]})
    tree=walk_playlist_tree(server.session())
    calls=[x for x in server.calls if x["folderId"] in {"f1","f2"} and x["includeOnly"]=="PLAYLIST"]
    assert [(x["order"],x["orderDirection"]) for x in calls] == [("DATE","DESC"),("DATE","DESC")]
    assert ids(sort_playlists(tree.node_by_id("f2").playlists,("date","asc"))) == ["p4","p3"]
    assert tree.folder_path_of("p4") == "One/Two"

def test_folder_slot_uses_active_sort_and_subfolders_stay_first():
    tree=FolderTree()
    parent=FolderNode(None,"parent","Parent","Parent","")
    child=FolderNode(None,"child","Child","Parent/Child","Parent","parent")
    tree.nodes=[parent,child]
    parent.playlists=[row("recent","Z",rank=0),row("older","A",rank=1)]
    emitted=[]
    stub=SimpleNamespace(_current_folder_tree=lambda:tree,_lib_sort={},
                         _folder_dict=lambda n,t:{"id":n.id},
                         _playlist_dict=lambda p:{"id":p.id},
                         playlistFolderLoaded=SimpleNamespace(emit=lambda *x:emitted.append(x)))
    WavesBridge.openPlaylistFolder(stub,"parent")
    stub._lib_sort["playlists"]=("date","asc")
    WavesBridge.openPlaylistFolder(stub,"parent")
    stub._lib_sort["playlists"]=("name","desc")
    WavesBridge.openPlaylistFolder(stub,"parent")
    assert [[r["id"] for r in x[1]] for x in emitted] == [
        ["child","recent","older"],["child","older","recent"],["child","recent","older"]]

def test_root_sort_uses_cached_snapshot_and_slices_after_sort():
    calls=[]
    tree=FolderTree(nodes=[FolderNode(None,"f","Folder","Folder","")])
    data={"playlists":[row("p1",rank=0),row("p2",rank=1),row("p3",rank=2)]}
    def media_lists(refresh,walk):
        calls.append((refresh,walk))
        return data,tree
    stub=SimpleNamespace(tidal=SimpleNamespace(session=None),_lib_sort={"playlists":("date","asc")},
                         _media_lists=media_lists,_folder_dict=lambda n,t:{"id":n.id},
                         _playlist_dict=lambda p:{"id":p.id})
    a,more=WavesBridge._library_page(stub,"playlists",0,2,reuse_media_lists=True)
    b,end=WavesBridge._library_page(stub,"playlists",2,2)
    assert [r["id"] for r in a+b] == ["f","p3","p2","p1"]
    assert more and not end and calls == [(False,True),(False,True)]

def test_sort_request_uses_existing_sweep_only_for_playlists():
    calls=[]
    stub=SimpleNamespace(_logged_in=True,_lib_sort={},_lib_cache={"playlists":{}},
                         _lib_loading={"playlists"},loadLibrary=lambda *a,**k:calls.append((a,k)))
    WavesBridge.setLibrarySort(stub,"playlists","date","asc")
    assert stub._lib_sort["playlists"]==("date","asc")
    assert "playlists" not in stub._lib_cache and "playlists" not in stub._lib_loading
    assert calls[-1]==(("playlists",),{"reuse_media_lists":True})
    WavesBridge.setLibrarySort(stub,"playlists","date","desc")
    assert "playlists" not in stub._lib_sort
    WavesBridge.setLibrarySort(stub,"albums","name","asc")
    assert calls[-1]==(("albums",),{})
