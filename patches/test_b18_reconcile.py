"""B18 local verification and approval-lifecycle regression (synthetic files)."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from waves import custom_collection_audit as audit
from waves import custom_replacements as repl

def media(i):
    return SimpleNamespace(id=str(i), title="Track " + str(i), version="Extended Mix",
                           artists=[SimpleNamespace(name="A"), SimpleNamespace(name="B")])
def files(tmp, count):
    paths = {}
    for i in range(1, count+1):
        p = tmp / f"{i}.flac"
        p.write_bytes(b"synthetic fixture")
        paths[i] = p
    return paths
def identify(p):
    return p.stem

def test_128_positions_126_files_from_duplicate_ids(tmp_path):
    paths = files(tmp_path, 126)
    ids = list(range(1,127))+[12,75]
    items = [media(i) for i in ids]
    results = {pos:(True,paths[i]) for pos,i in enumerate(ids,1)}
    calls = []
    summary, rows = audit.reconcile(items,results,{},lambda p: calls.append(p) or identify(p))
    assert summary["catalogue_positions"] == summary["covered_positions"] == 128
    assert summary["files"] == 126 and summary["duplicate_id_positions"] == 2
    assert summary["missing_positions"] == 0 and summary["unverified_positions"] == 0
    assert summary["shared_different_id_positions"] == 0
    assert rows[-1]["note"] == "SAME_ID_REPEATED"
    assert len(calls) == 126
    assert "126 files on disk" in audit.summary_text(summary)

def test_128_unique_ids_126_paths_is_not_two_duplicate_tracks(tmp_path):
    paths = files(tmp_path,126)
    items = [media(i) for i in range(1,129)]
    results = {i:(True,paths[i]) for i in paths}
    results[127]=(True,paths[3])
    results[128]=(True,paths[7])
    summary, rows = audit.reconcile(items,results,{},identify)
    assert summary["files"] == 126 and summary["duplicate_id_positions"] == 0
    assert summary["missing_positions"] == 2
    assert summary["shared_different_id_positions"] == 2
    assert rows[-1]["status"] == "WRONG_FILE_ID"
    assert rows[-1]["note"] == "DIFFERENT_IDS_SHARE_FILE"

def test_physical_deletion_and_zero_length_not_counted(tmp_path):
    paths=files(tmp_path,3)
    paths[2].unlink()
    paths[3].write_bytes(b"")
    summary,rows=audit.reconcile([media(i) for i in range(1,5)],
        {i:(True,paths[i]) for i in paths}, {}, identify)
    assert summary["files"] == 1 and summary["missing_positions"] == 3
    assert [r["status"] for r in rows] == ["VERIFIED","MISSING_ON_DISK","MISSING_ON_DISK","NO_FILE"]

def test_unknown_tag_never_asserts_correct_identity(tmp_path):
    paths=files(tmp_path,1)
    summary,rows=audit.reconcile([media(1)],{1:(True,paths[1])},{},lambda _: "")
    assert summary["files"]==1 and summary["covered_positions"]==0
    assert summary["unverified_positions"]==1
    assert rows[0]["status"]=="IDENTITY_UNVERIFIED"

def test_valid_historical_alias_counts_without_claiming_same_id(tmp_path):
    paths=files(tmp_path,2)
    summary,rows=audit.reconcile([media(1),media(2)],{1:(True,paths[2]),2:(True,paths[2])},
        {"1":{"candidate":{"id":"2"}}},identify)
    assert summary["covered_positions"]==2 and summary["files"]==1
    assert summary["shared_different_id_positions"]==1
    assert rows[0]["status"]=="VERIFIED_REPLACEMENT"

def test_catalogue_short_read_explicit(tmp_path):
    paths=files(tmp_path,1)
    s,rows=audit.reconcile([media(1)],{1:(True,paths[1])},{},identify,catalogue_total=128)
    assert s["catalogue_difference"]==127 and s["enumerated_positions"]==1
    assert "catalogue/list difference +127" in audit.summary_text(s)

def test_report_preserves_full_title_and_formula_safety(tmp_path):
    import csv
    paths=files(tmp_path,1)
    tr=media(1); tr.title="=Track"
    s,rows=audit.reconcile([tr],{1:(True,paths[1])},{},identify)
    report=audit.write_report(tmp_path,s,rows)
    with open(report,encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f); row=next(reader)
    assert row["artist"]=="A, B"
    assert row["title"]=="'=Track (Extended Mix)"
    assert row["version"]=="Extended Mix"
    assert row["status"]=="VERIFIED"

def test_pending_consumed_exact_scope_and_history_retained(tmp_path):
    p=tmp_path/repl.NAME
    src={"id":"101","title":"Song","artist":"Artist","duration":300,"isrc":"AAABC260001","album":"A"}
    dst=dict(src,id="201")
    assert repl.save(p,"account","playlist",src,dst)
    assert set(repl.pending(p,"account","playlist"))=={"101"}
    assert repl.consume_pending(p,"other","playlist",{"101"})=={}
    assert repl.consume_pending(p,"account","playlist",{"999"})=={}
    assert repl.consume_pending(p,"account","playlist",{"101"})["101"]["candidate"]==dst
    assert repl.pending(p,"account","playlist")=={}
    assert repl.get(p,"account","playlist")["101"]["candidate"]==dst
    assert repl.consume_pending(p,"account","playlist",{"101"})=={}
    assert repl.save(p,"account","playlist",src,dst)
    assert set(repl.pending(p,"account","playlist"))=={"101"}

def test_legacy_approval_is_history_not_pending(tmp_path):
    import json
    p=tmp_path/repl.NAME
    src={"id":"101","title":"Song","artist":"Artist","duration":300,"isrc":"AAABC260001","album":"A"}
    dst=dict(src,id="201")
    p.write_text(json.dumps({"a:p":{"101":{"source":src,"candidate":dst}}}))
    assert repl.get(p,"a","p")["101"]["candidate"]==dst
    assert repl.pending(p,"a","p")=={}
    assert repl.consume_pending(p,"a","p",{"101"})=={}

def test_normal_retry_does_not_resolve_deleted_replacement(tmp_path,monkeypatch):
    from test_custom_build9 import make_dl
    from waves import download as engine
    td, old, new, calls=make_dl(tmp_path,monkeypatch)
    td._custom_active_replacements={}
    path=tmp_path/"playlist"/"Fixture One.flac"
    path.parent.mkdir()
    path.write_bytes(b"incorrect choice")
    path.unlink()
    seen=[]
    def fake_item(self,*args,media=None,**kwargs):
        seen.append(media.id)
        return False,""
    monkeypatch.setattr(engine.Download,"item",fake_item)
    # No media request: all I/O here is synthetic.
    monkeypatch.setattr(td,"_take_unavailable",lambda: False)
    assert td.item("playlist",media=old,list_position=55)==(False,"")
    assert calls==[] and seen==[old.id]

def test_normal_retry_keeps_existing_replacement_without_catalogue(tmp_path,monkeypatch):
    from test_custom_build9 import make_dl
    from waves import download as engine
    td,old,new,calls=make_dl(tmp_path,monkeypatch)
    td._custom_active_replacements={}
    path=tmp_path/"playlist"/"Fixture One.flac"
    path.parent.mkdir()
    path.write_bytes(b"fixture")
    monkeypatch.setattr(engine,"read_item_id",lambda _:new.id)
    monkeypatch.setattr(engine.Download,"item",lambda *a,**k:pytest.fail("Unexpected fetch"))
    assert td.item("playlist",media=old,list_position=55)==(True,path)
    assert calls==[]
