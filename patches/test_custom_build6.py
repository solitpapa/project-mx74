"""Build 6 offline regression tests."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from types import SimpleNamespace
from unittest.mock import Mock
import importlib

import pytest
from waves import flac_verify
from waves.ownership import OwnershipStore
from waves.waves_ui.backend import WavesBridge
engine = importlib.import_module("waves.download")

def test_ownership_backlog_50000_in_one_job_and_no_loss():
    jobs, batches = [], []
    stub = SimpleNamespace(_own_lock=Lock(), _custom_own_backlog=deque(),
        _custom_own_draining=False, _own_pending=set(map(str, range(50000))),
        _own_pool=SimpleNamespace(start=jobs.append))
    def refresh(ids):
        batches.append(ids)
        with stub._own_lock:
            stub._own_pending.difference_update(ids)
    stub._own_refresh_many = refresh
    stub._custom_drain_own_refresh = lambda: WavesBridge._custom_drain_own_refresh(stub)
    for n in range(50000):
        WavesBridge._custom_queue_own_refresh(stub, [str(n)])
    assert len(jobs) == 1
    jobs.pop().run()
    assert all(0 < len(batch) <= 128 for batch in batches)
    assert [tid for batch in batches for tid in batch] == list(map(str, range(50000)))
    assert not stub._own_pending and not stub._custom_own_draining
    WavesBridge._custom_queue_own_refresh(stub, ["late"])
    assert len(jobs) == 1
    jobs.pop().run()
    assert batches[-1] == ["late"]

def test_ownership_concurrent_reads_use_no_thread_readers(tmp_path, monkeypatch):
    store = OwnershipStore(str(tmp_path / "own.sqlite3"))
    f = tmp_path / "song.flac"
    f.write_bytes(b"fixture")
    store.record("42", str(f), "LOSSLESS")
    def forbidden():
        raise AssertionError("must not open per-thread SQLite readers")
    monkeypatch.setattr(store._readers, "conn", forbidden)
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows = list(pool.map(lambda _: store.ownership_of_many(["42", "missing"]), range(500)))
        assert all(row["42"]["path"] == str(f) and row["missing"] is None for row in rows)
    finally:
        store.close()

def test_flac_mismatch_never_passes_extract(monkeypatch, tmp_path):
    stub = SimpleNamespace(settings=SimpleNamespace(data=SimpleNamespace(path_binary_ffmpeg="fake")),
                           fn_logger=Mock(), _downsample_will_reencode=lambda p: False)
    monkeypatch.setattr(engine, "seal_file", lambda *a, **k: SimpleNamespace(status=flac_verify.MISMATCH))
    stub._flac_seal_streaminfo = lambda *a: engine.Download._flac_seal_streaminfo(stub, *a)
    ff = Mock()
    ff.option.return_value = ff.input.return_value = ff.output.return_value = ff
    monkeypatch.setattr(engine, "FFmpeg", lambda **k: ff)
    with pytest.raises(engine.CustomFlacMismatch):
        engine.Download._extract_flac(stub, tmp_path / "copy")
    stub.fn_logger.warning.assert_called_once()
    monkeypatch.setattr(engine, "seal_file", lambda *a, **k: SimpleNamespace(status=flac_verify.OK))
    assert engine.Download._extract_flac(stub, tmp_path / "copy") == tmp_path / "copy.flac"

def test_passive_timer_backoff_has_idle_and_busy_intervals():
    qml = (Path(__file__).resolve().parents[1] / "waves/waves_ui/qml/Main.qml").read_text()
    for name in ("browseItemFreshTimer", "libraryFreshTimer"):
        part = qml.split("id: " + name, 1)[1].split("repeat:", 1)[0]
        assert "(root.downloadingCount > 0 ? 30 : 5) * 60 * 1000" in part
