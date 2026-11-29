"""Build 5 regressions. Real offscreen Main.qml; no live TIDAL access."""
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock
from types import SimpleNamespace

import pytest
from waves.waves_ui.backend import WavesBridge

class Signal:
    def __init__(self, callback=None):
        self.emits = []
        self.callback = callback
    def emit(self, *args):
        self.emits.append(args)
        if self.callback:
            self.callback()

class Timer:
    def __init__(self):
        self.starts = 0
    def start(self):
        self.starts += 1

def test_ownership_notification_backlog_is_bounded_and_lossless():
    stub = SimpleNamespace(
        _own_lock=Lock(), _own_announce=[], _own_announce_armed=False,
        _own_announce_timer=Timer(), _ownAnnounceArm=Signal(),
        ownershipChangedBatch=Signal(),
    )
    for n in range(50_000):
        WavesBridge._announce_ownership(stub, str(n))
    assert len(stub._ownAnnounceArm.emits) == 1
    # Simulate an answer arriving during the final flush's signal delivery.
    def race():
        if not stub._own_announce_armed and not stub._own_announce:
            stub.ownershipChangedBatch.callback = None
            WavesBridge._announce_ownership(stub, "late")
    stub.ownershipChangedBatch.callback = race
    while stub._own_announce:
        WavesBridge._own_announce_flush(stub)
    batches = [args[0].strip(",").split(",") for args in stub.ownershipChangedBatch.emits]
    assert all(0 < len(batch) <= 512 for batch in batches)
    assert [tid for batch in batches for tid in batch] == [str(n) for n in range(50_000)] + ["late"]
    assert len(stub._ownAnnounceArm.emits) == 2
    assert stub._own_announce_timer.starts == (50_000 - 1) // 512
    assert not stub._own_announce_armed

def test_ownership_cache_fits_a_large_playlist_and_is_still_bounded():
    stub = SimpleNamespace(_own_cache={}, _OWN_CACHE_MAX=WavesBridge._OWN_CACHE_MAX)
    assert 50_000 <= stub._OWN_CACHE_MAX <= 65_536
    stub._own_cache.update((str(n), (0.0, None)) for n in range(50_000))
    WavesBridge._evict_own_cache_locked(stub)
    assert len(stub._own_cache) == 50_000
    stub._own_cache.update((str(n), (0.0, None)) for n in range(50_000, 70_000))
    WavesBridge._evict_own_cache_locked(stub)
    assert len(stub._own_cache) == stub._OWN_CACHE_MAX

@pytest.mark.parametrize("count", [25_000, 50_000])
def test_real_qml_large_ledger(count, tmp_path):
    # Reuse the upstream real-QML scenario, including final-track reachability,
    # live arrival, missing filter, closing animation and ordinary album.
    # Run as a new isolated process; Qt/precondition skips are failures here.
    script = Path(__file__).with_name("test_queue_ledger_scroll.py")
    code = (
        "import runpy,sys; ns=runpy.run_path(sys.argv[1]); "
        "fn=ns['_run_scenario']; fn.__globals__['BIG']=int(sys.argv[2]); "
        "raise SystemExit(fn())"
    )
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path))
    proc = subprocess.run([sys.executable, "-c", code, str(script), str(count)],
                          env=env, capture_output=True, text=True, timeout=300)
    output = proc.stdout + proc.stderr
    assert proc.returncode == 0, output[-12000:]
    assert not any("Binding loop detected" in line and "ledgerHolding" in line
                   for line in output.splitlines()), output[-12000:]
