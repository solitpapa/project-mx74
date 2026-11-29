"""Offline local Qobuz integration checks. Synthetic FLAC only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from threading import Event

import pytest
from mutagen.flac import FLAC
from PySide6.QtCore import QUrl

from waves.waves_ui.qobuz_local import local_paths, run_import
from waves.custom_local_flac import digest


@pytest.fixture
def local_fixture(tmp_path):
    base = tmp_path / "library"
    base.mkdir()
    source = tmp_path / "source.flac"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                    "-i", "sine=frequency=440:sample_rate=96000", "-t", "0.1",
                    "-sample_fmt", "s32", str(source)], check=True)
    audio = FLAC(source)
    audio["artist"] = ["Various Artists", "Artist A", "Artist B"]
    audio["title"] = ["Title"]
    audio["lyrics"] = ["Synthetic lyrics"]
    audio.save()
    tool = shutil.which("flac")
    assert tool
    return base, source, tool


def test_local_selection_preserves_order_and_deduplicates(tmp_path):
    a = tmp_path / "a.flac"
    b = tmp_path / "b.FLAC"
    assert local_paths([QUrl.fromLocalFile(str(a)), str(a), str(b)]) == [a, b]


@pytest.mark.parametrize("value", ["https://example.invalid/a.flac", "file://remote.invalid/a.flac",
                                  "relative.flac", "/tmp/file.mp3"])
def test_remote_and_nonflac_selection_rejected(value):
    with pytest.raises(ValueError):
        local_paths([value])


def test_batch_flat_destination_and_exact_bytes(local_fixture):
    base, source, tool = local_fixture
    events = []
    summary = run_import([source], base, "Playlist", tool, Event(), lambda *x: events.append(x))
    output = base / "Playlist" / "Artist A, Artist B - Title.flac"
    assert summary == {"exported": 1, "skipped": 0, "verified-existing": 0, "failed": 0, "cancelled": 0}
    assert digest(output) == digest(source)
    assert FLAC(output).info.bits_per_sample == 24
    assert FLAC(output).info.sample_rate == 96000
    assert FLAC(output)["lyrics"] == ["Synthetic lyrics"]
    assert events == [(1, 1, "source.flac", "exported")]
    mtime = output.stat().st_mtime_ns
    assert run_import([source], base, "Playlist", tool, Event(), lambda *x: None)["skipped"] == 1
    assert run_import([source], base, "Playlist", tool, Event(), lambda *x: None, reverify=True)["verified-existing"] == 1
    assert output.stat().st_mtime_ns == mtime


def test_cancel_after_current_file(local_fixture):
    base, source, tool = local_fixture
    cancel = Event()
    summary = run_import([source, source, source], base, "Playlist", tool, cancel,
                         lambda *x: cancel.set())
    assert summary["exported"] == 1
    assert summary["cancelled"] == 2


def test_corrupt_file_does_not_abort_remaining_batch(local_fixture, tmp_path):
    base, source, tool = local_fixture
    bad = tmp_path / "bad.flac"
    bad.write_bytes(b"not audio")
    events = []
    result = run_import([bad, source], base, "Playlist", tool, Event(), lambda *x: events.append(x))
    assert result["failed"] == result["exported"] == 1
    assert [event[3] for event in events] == ["failed", "exported"]
    assert len(list((base / "Playlist").glob("*.flac"))) == 1
    assert not list(base.rglob(".waves-*"))


def test_native_qml_import_scenario(local_fixture, tmp_path):
    base, source, _ = local_fixture
    home = tmp_path / "home"
    home.mkdir()
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=str(home), XDG_CONFIG_HOME=str(home),
               PYTHONPATH=str(Path(__file__).resolve().parents[1]))
    proc = subprocess.run([sys.executable, __file__, "--scenario", str(base), str(source)],
                          env=env, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def scenario(base, source):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _qml_offline import PARK_LOGIN_QML, patch_offline
    patch_offline()
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine, QQmlExpression
    from waves.waves_ui.app import _load_mono
    from waves.waves_ui.backend import WavesBridge
    app = QGuiApplication([])
    app.setApplicationName("Waves")
    app.setOrganizationName("Waves")
    bridge = WavesBridge(tidal=None)
    bridge.settings.data.download_base_path = base
    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    ctx.setContextProperty("waves", bridge)
    ctx.setContextProperty("monoFont", _load_mono())
    ctx.setContextProperty("uiFontFamily", app.font().family())
    warnings = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1] / "waves/waves_ui/qml/Main.qml")))
    assert engine.rootObjects(), warnings
    root = engine.rootObjects()[0]

    def q(expr):
        e = QQmlExpression(QQmlEngine.contextForObject(root), root, expr)
        r = e.evaluate()
        assert not e.hasError(), e.error().toString()
        r = r[0] if isinstance(r, tuple) else r
        return r.toVariant() if hasattr(r, "toVariant") else r

    def settle(ms=100):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    root.resize(1280, 820)
    root.setVisible(True)
    settle(300)
    q("bootOverlay.done = true")
    q("bootContentShown = 1")
    q(PARK_LOGIN_QML)
    q("termsGate.visible = false")
    q("ffmpegGate.visible = false")
    q("qobuzLocalPopup.open()")
    settle(300)
    assert q("qobuzLocalPopup.opened")
    q("qobuzLocalPopup.files = " + json.dumps([QUrl.fromLocalFile(source).toString()]))
    q('qobuzPlaylistName.text = "Native test"')
    q('waves.qobuzLocal.startImport(qobuzLocalPopup.files, qobuzPlaylistName.text, false)')
    deadline = time.monotonic() + 30
    while bridge.qobuzLocal.busy and time.monotonic() < deadline:
        settle(50)
    assert not bridge.qobuzLocal.busy
    assert q("qobuzLocalPopup.processed") == 1
    assert "Saved: 1" in bridge.qobuzLocal.status
    assert digest(Path(base) / "Native test" / "Artist A, Artist B - Title.flac") == digest(source)
    q("qobuzLocalPopup.close()")
    settle()
    assert not warnings, warnings
    bridge.shutdown()
    print("PASS: native popup and real local FLAC import; no Qobuz login or network")


if __name__ == "__main__":
    assert sys.argv[1] == "--scenario"
    scenario(*sys.argv[2:])
