"""Offline test suite for the real patched collection engine.
No TIDAL account, network, audio downloads, or user files.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from waves.download import Download
from waves.progress import Progress
from waves import download as engine


def make_engine(total, workers=6):
    d = Download.__new__(Download)
    d.settings = SimpleNamespace(data=SimpleNamespace(
        downloads_concurrent_max=3, downloads_finishing_max=3))
    d._item_workers = lambda: workers
    d.event_abort = Event()
    d.progress_gui = None
    d.fn_logger = MagicMock()
    d._note_item_crashed = MagicMock()
    progress = Progress()
    task = progress.add_task("collection", total=total)
    return d, progress, task


def run(d, p, task, items, stop=None):
    return d._execute_collection_downloads(
        items, "{artist_name}/{track_title}", None, None, True, False,
        len(items), p, task, True, event_stop=stop,
    )


@pytest.mark.parametrize("playlists,total", [(1,100),(5,1000),(15,3000),(30,10000),(50,20000),(1,20000),(1,25000),(1,50000)])
def test_large_collection_schedule(monkeypatch, playlists, total):
    peak = 0
    batch = 0
    scheduled = 0
    lock = Lock()
    # Track the actual number submitted between collector calls, not only
    # the number of actively executing threads. Use real Python worker threads.
    class CountedPool(ThreadPoolExecutor):
        def submit(self, *args, **kwargs):
            nonlocal peak, batch, scheduled
            batch += 1
            scheduled += 1
            peak = max(peak, batch)
            return super().submit(*args, **kwargs)

    monkeypatch.setattr(engine.futures, "ThreadPoolExecutor", CountedPool)
    all_positions = []
    for i in range(playlists):
        n = total // playlists + (i < total % playlists)
        d, p, task = make_engine(n)
        attempted = []
        old_collect = d._process_download_futures
        def collect(fs, *args):
            nonlocal batch
            try:
                return old_collect(fs, *args)
            finally:
                batch = 0
        d._process_download_futures = collect
        def fake_item(**kw):
            assert kw["list_total"] == n
            assert kw["download_delay"] is True
            pos = kw["list_position"]
            assert kw["media"] == pos
            with lock:
                attempted.append(pos)
            return True, Path(f"/fake/{pos}.flac")
        d.item = fake_item
        result = run(d,p,task,list(range(1,n+1)))
        assert sorted(attempted) == list(range(1,n+1))
        assert result == [Path(f"/fake/{j}.flac") for j in range(1,n+1)]
        assert p.tasks[task].finished
        all_positions.extend(attempted)
    assert scheduled == len(all_positions) == total
    assert peak <= 24
    print(f"{playlists} lists / {total} items: {scheduled} submissions, peak batch {peak}")


def test_failed_item_does_not_retry_whole_collection():
    n = 100
    d,p,task = make_engine(n)
    calls=[]
    def fake_item(**kw):
        i=kw["list_position"]
        calls.append(i)
        if i == 25: raise RuntimeError("simulated offline failure")
        if i == 51: return False, Path("/fake/failed.flac")
        return True, Path(f"/fake/{i}.flac")
    d.item=fake_item
    paths=run(d,p,task,list(range(n)))
    assert sorted(calls)==list(range(1,n+1))
    assert paths==[Path(f"/fake/{i}.flac") for i in range(1,n+1) if i not in (25,51)]
    d._note_item_crashed.assert_called_once()
    assert p.tasks[task].finished


@pytest.mark.parametrize("global_abort", [True, False])
def test_stop_prevents_next_batch(global_abort):
    d,p,task=make_engine(3000)
    stop=Event()
    calls=[]
    def fake_item(**kw):
        calls.append(kw["list_position"])
        (d.event_abort if global_abort else stop).set()
        return False, ""
    d.item=fake_item
    assert run(d,p,task,list(range(3000)),stop)==[]
    assert 0 < len(calls) <= 24


def test_already_stopped_does_not_submit():
    d,p,task=make_engine(100)
    d.event_abort.set()
    d.item=MagicMock(side_effect=AssertionError("unexpected execution"))
    assert run(d,p,task,list(range(100)))==[]
    d.item.assert_not_called()


def test_no_upstream_auto_update():
    from waves.waves_ui import updater
    assert updater.REPO == ""
