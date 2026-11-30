"""Offline B18 playlist and catalogue regression tests. No real account or writes."""
from types import SimpleNamespace
import pytest
from waves import custom_playlist_edits as p
from waves import custom_replacements as r
from waves import missing_tracks as m

class Editable:
    def __init__(self, state, owner="acct", ident="p"):
        self.state = state
        self.id = ident
        self.creator = SimpleNamespace(id=owner)
        self._etag = str(state["revision"])
        self.num_tracks = len(state["ids"])
        self.num_videos = 0

    def items(self, offset, limit):
        self._etag = str(self.state["revision"])
        return [SimpleNamespace(id=x) for x in self.state["ids"][offset:offset+limit]]

    def add(self, ids, allow_duplicates):
        assert self._etag == str(self.state["revision"])
        assert not allow_duplicates
        self.state["calls"].append(("add", ids))
        self.state["ids"].extend(x for x in ids if x not in self.state["ids"])
        self.state["revision"] += 1
        return [int(x) for x in ids]

    def remove_by_index(self, index):
        assert self._etag == str(self.state["revision"])
        self.state["calls"].append(("remove", index))
        del self.state["ids"][index]
        self.state["revision"] += 1
        return True

def fixture(ids, owner="acct"):
    state = {"ids": list(ids), "revision": 1, "calls": []}
    return state, SimpleNamespace(playlist=lambda ident: Editable(state, owner, ident))

def apply(session, action, check=lambda: None):
    return p.edit_playlist(session, "acct", "p", "101", "202", action, check, Editable)

@pytest.mark.parametrize("title,version,expected", [
    ("Song", "Extended Mix", "Song (Extended Mix)"),
    ("Song (Extended Mix)", "Extended Mix", "Song (Extended Mix)"),
    ("Song [Extended Mix]", "Extended Mix", "Song [Extended Mix]"),
    ("Song - Radio Edit", "Radio Edit", "Song - Radio Edit"),
    ("Song", "", "Song"),
])
def test_full_title(title,version,expected):
    assert p.full_title(title,version) == expected

def test_missing_full_name_falls_back_to_title_and_explicit_version():
    media = SimpleNamespace(full_name="", title="Song", version="Extended Mix")
    assert p.metadata(media) == {"title":"Song (Extended Mix)", "version":"Extended Mix"}

def test_version_in_title_and_sparse_event_preserves_metadata():
    data = p.metadata(SimpleNamespace(name="Song [Extended Mix]"))
    assert data == {"title":"Song [Extended Mix]","version":"Extended Mix"}
    assert p.merge_metadata(data, {"title":"Song", "version":""}) == data
    assert p.merge_metadata({"title":"Song"}, data) == data

def test_descriptor_and_csv_include_explicit_version():
    row = {"id":"101","title":"Song","version":"Extended Mix","artist":"A","duration":300}
    d = r.descriptor(row)
    assert d["title"] == "Song (Extended Mix)" and d["version"] == "Extended Mix"
    cells = dict(zip(m.COLUMNS,m.row_cells(d)))
    assert cells["Title"] == "Song (Extended Mix)" and cells["Version"] == "Extended Mix"

def test_csv_version_formula_safe():
    assert dict(zip(m.COLUMNS,m.row_cells({"version":"=1+1"})))["Version"] == "'=1+1"

def test_add_remove_independent_and_verified():
    state,sess = fixture(["101","7"])
    assert apply(sess,"add")[0]
    assert state["ids"] == ["101","7","202"]
    assert apply(sess,"remove")[0]
    assert state["ids"] == ["7","202"]
    assert state["calls"] == [("add",["202"]),("remove",0)]

def test_remove_then_add_is_independent():
    state,sess = fixture(["101","7"])
    assert apply(sess,"remove")[0]
    assert apply(sess,"add")[0]
    assert state["ids"] == ["7","202"]

@pytest.mark.parametrize("ids,action", [(["101","202"],"add"),(["7"],"remove")])
def test_idempotent_already_present_or_absent(ids,action):
    state,sess = fixture(ids)
    assert apply(sess,action)[0] and state["calls"] == []

def test_duplicate_original_is_not_ambiguously_removed():
    state,sess = fixture(["101","7","101"])
    ok,msg = apply(sess,"remove")
    assert not ok and "Duplicate" in msg and state["calls"] == []

def test_unowned_playlist_refused():
    state,sess = fixture(["101"],owner="other")
    assert not apply(sess,"remove")[0] and state["calls"] == []

def test_large_playlist_removal_keeps_correct_offset_and_order():
    ids = [str(x) for x in range(1000,1300)]
    ids.insert(217,"101")
    state,sess = fixture(ids)
    assert apply(sess,"remove")[0]
    assert state["calls"] == [("remove",217)]
    assert state["ids"] == [x for x in ids if x != "101"]

def test_changed_etag_aborts_before_mutation():
    state,sess = fixture(["101"])
    count = 0
    def changed():
        nonlocal count
        count += 1
        if count == 2:
            state["revision"] += 1
    with pytest.raises(ValueError,match="changed"):
        apply(sess,"remove",changed)
    assert state["calls"] == []

def test_incomplete_page_aborts():
    state,sess = fixture(["101"])
    playlist = Editable(state)
    playlist.num_tracks = 2
    sess.playlist = lambda _: playlist
    with pytest.raises(ValueError,match="incomplete"):
        apply(sess,"remove")
    assert state["calls"] == []

def test_account_change_before_mutation_aborts():
    state,sess = fixture(["101"])
    count = 0
    def check():
        nonlocal count
        count += 1
        if count == 3:
            raise RuntimeError("Account changed")
    with pytest.raises(RuntimeError,match="Account changed"):
        apply(sess,"remove",check)
    assert state["calls"] == []

def test_unknown_result_not_retried():
    state,sess = fixture(["101"])
    playlist = Editable(state)
    def uncertain(ids, allow_duplicates):
        state["calls"].append(("uncertain",ids))
        raise TimeoutError("uncertain")
    playlist.add = uncertain
    sess.playlist = lambda _: playlist
    with pytest.raises(TimeoutError):
        apply(sess,"add")
    assert state["calls"] == [("uncertain",["202"])]
