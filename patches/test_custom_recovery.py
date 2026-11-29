"""Offline checkpoint and bridge tests; no account, no external I/O."""
import json
from pathlib import Path
from threading import Lock
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from waves import custom_recovery as recovery
from waves.waves_ui.backend import WavesBridge


def row(qid=1, **kw):
    r = dict(qid=qid, type="playlist", collection=True, status="running",
             media_id=f"playlist-{qid}", name="Playlist", template="Playlists/{playlist_name}/{artist_name} - {track_title}",
             artist="", tracks=200, quality="LOSSLESS", askQuality="LOSSLESS",
             askAtmos=False, askLibrarySkip=False, askSkipExisting=True)
    r.update(kw)
    return r


def test_round_trip_same_account_and_folder(tmp_path):
    path = tmp_path / "queue.json"
    base = str(tmp_path / "music")
    rows = [row(), row(2,status="queued"), row(3,status="done"),
            row(4,status="cancelled"), row(5,askSkipExisting=False),
            row(6,type="album"),row(7),row(8,status="cancelled")]
    rows[0]["token"] = "secret-not-to-save"
    data = recovery.snapshot("user-1", base, rows, recovered={8}, forced={"playlist-7"})
    recovery.write(path,data)
    raw=path.read_text()
    assert "secret-not-to-save" not in raw and "user-1" not in raw
    assert path.stat().st_mode & 0o777 == 0o600
    entries=recovery.read(path,"user-1",base)
    assert [x["media_id"] for x in entries] == ["playlist-1","playlist-2","playlist-8"]
    assert recovery.read(path,"user-2",base)==[]
    assert recovery.read(path,"user-1",base+"2")==[]
    restored=recovery.restored_row(entries[0],999)
    assert restored["status"]=="cancelled" and restored["qid"]==999
    assert restored["askSkipExisting"] is True and restored["progress"]==0
    recovery.write(path,recovery.snapshot("user-1",base,[]))
    assert not path.exists()


def test_corruption_does_not_produce_queue_rows(tmp_path):
    path=tmp_path/"queue.json"
    path.write_text("{not json")
    with pytest.raises(ValueError):
        recovery.read(path,"user","/music")
    data=recovery.snapshot("user","/music",[row()])
    data["rows"][0]["askSkipExisting"]=False
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        recovery.read(path,"user","/music")


def test_atomic_failure_keeps_old_snapshot(tmp_path,monkeypatch):
    path=tmp_path/"queue.json"
    first=recovery.snapshot("user","/music",[row()])
    recovery.write(path,first)
    def fail(*args): raise OSError("simulated disk problem")
    monkeypatch.setattr(recovery.os,"replace",fail)
    with pytest.raises(OSError):
        recovery.write(path,recovery.snapshot("user","/music",[row(2)]))
    assert json.loads(path.read_text())==first
    assert list(tmp_path.iterdir())==[path]


def test_bounded_dedup_and_status(tmp_path):
    rows=[row(i) for i in range(1,51)]
    data=recovery.snapshot("user","/music",rows+[dict(rows[0],qid=999)])
    assert len(data["rows"])==50
    assert recovery.snapshot("","/music",rows) is None
    assert recovery.snapshot("user","",rows) is None


class Bridge:
    _custom_recovery_on_login=WavesBridge._custom_recovery_on_login
    _custom_recovery_checkpoint=WavesBridge._custom_recovery_checkpoint
    _custom_recovery_disable=WavesBridge._custom_recovery_disable
    _custom_recovery_can_retry=WavesBridge._custom_recovery_can_retry

    def __init__(self,tmp_path):
        self._custom_recovery_path=tmp_path/"queue.json"
        self._custom_recovery_context=None
        self._custom_recovery_last=None
        self._custom_recovery_frozen=False
        self._custom_recovered_qids=set()
        self._logged_in=True
        self._factory_reset=False
        self._queue=[]
        self._queue_index={}
        self._queue_seq=0
        self._queue_lock=Lock()
        self._qdirty_added=[]
        self._library_claim_overrides=set()
        self._redownload_overrides=set()
        self.settings=SimpleNamespace(data=SimpleNamespace(download_base_path="/music",skip_existing=True))
        self._cache_user_id=MagicMock(return_value="user")
        self._emit_queue=MagicMock()
        self._set_status=MagicMock()
        self._download=MagicMock(side_effect=AssertionError("must not start automatically"))
        self._retry_queue_refetch=MagicMock(side_effect=AssertionError("must not contact TIDAL"))

def test_bridge_restores_only_stopped_no_network_and_guards_retry(tmp_path):
    b=Bridge(tmp_path)
    recovery.write(b._custom_recovery_path,recovery.snapshot("user","/music",[row(1),row(2)]))
    b._custom_recovery_on_login()
    assert len(b._queue)==2
    assert all(r["status"]=="cancelled" for r in b._queue)
    assert b._custom_recovery_can_retry(b._queue[0])
    b.settings.data.skip_existing=False
    assert not b._custom_recovery_can_retry(b._queue[0])
    b.settings.data.skip_existing=True
    b.settings.data.download_base_path="/other"
    assert not b._custom_recovery_can_retry(b._queue[0])
    b.settings.data.download_base_path="/music"
    b._cache_user_id.return_value="other"
    assert not b._custom_recovery_can_retry(b._queue[0])
    b._cache_user_id.return_value="user"
    b._custom_recovery_checkpoint()
    assert len(recovery.read(b._custom_recovery_path,"user","/music"))==2
    b._queue.pop()
    b._queue_index.pop(2)
    b._custom_recovery_checkpoint()
    assert len(recovery.read(b._custom_recovery_path,"user","/music"))==1
    b._custom_recovery_disable()
    assert not b._custom_recovery_path.exists()
    assert not b._custom_recovery_can_retry(b._queue[0])
    b._download.assert_not_called()
    b._retry_queue_refetch.assert_not_called()


def test_bridge_skips_unchanged_writes(tmp_path,monkeypatch):
    b=Bridge(tmp_path)
    b._custom_recovery_on_login()
    b._queue=[row()]
    b._queue_index={1:b._queue[0]}
    writes=MagicMock(wraps=recovery.write)
    monkeypatch.setattr(recovery,"write",writes)
    b._custom_recovery_checkpoint()
    b._queue[0]["progress"]=75
    b._custom_recovery_checkpoint()
    assert writes.call_count==1
    b._queue[0]["status"]="done"
    b._custom_recovery_checkpoint()
    assert writes.call_count==2
    assert not b._custom_recovery_path.exists()
