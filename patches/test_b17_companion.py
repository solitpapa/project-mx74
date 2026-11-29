"""Offline test of the B17 companion launch boundary; never actually launch."""
from types import SimpleNamespace
import pytest
from waves.waves_ui import qobuz_local as q

@pytest.mark.parametrize("closed,busy", [(True,False),(False,True)])
def test_launcher_busy_or_closed_no_action(monkeypatch, closed, busy):
    bridge = SimpleNamespace(_closed=closed, _busy=busy,
                             _status="", changed=SimpleNamespace(emit=lambda: pytest.fail("unexpected change")))
    q.LocalQobuzImport.openCompanion(bridge)
    assert bridge._status == ""

def test_launcher_only_darwin(monkeypatch):
    monkeypatch.setattr(q, "sys", SimpleNamespace(platform="linux"))
    events = []
    bridge = SimpleNamespace(_closed=False, _busy=False, _status="", changed=SimpleNamespace(emit=lambda: events.append(1)))
    q.LocalQobuzImport.openCompanion(bridge)
    assert "macOS only" in bridge._status and events == [1]

def test_launcher_exact_app_no_shell_no_ipc(monkeypatch):
    from pathlib import Path
    monkeypatch.setattr(q, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(Path, "is_dir", lambda p: str(p) == "/Applications/Qobuz-DL-GUI.app")
    events, calls = [], []
    monkeypatch.setattr(q, "QProcess", SimpleNamespace(startDetached=lambda program, args: (calls.append((program,args)) or True, 123)))
    bridge = SimpleNamespace(_closed=False, _busy=False, _status="", changed=SimpleNamespace(emit=lambda: events.append(1)))
    q.LocalQobuzImport.openCompanion(bridge)
    assert calls == [("/usr/bin/open", ["-a", "/Applications/Qobuz-DL-GUI.app"])]
    assert "Requested opening" in bridge._status and events == [1]

def test_launcher_missing_app_never_downloads_or_launches(monkeypatch):
    from pathlib import Path
    monkeypatch.setattr(q, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(Path, "is_dir", lambda p: False)
    monkeypatch.setattr(q, "QProcess", SimpleNamespace(startDetached=lambda *args: pytest.fail("unexpected process")))
    events = []
    bridge = SimpleNamespace(_closed=False, _busy=False, _status="", changed=SimpleNamespace(emit=lambda: events.append(1)))
    q.LocalQobuzImport.openCompanion(bridge)
    assert "not installed" in bridge._status and events == [1]


def test_separate_preferences_persist_without_touching_tidal(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings
    path = tmp_path / "qobuz.ini"
    monkeypatch.setattr(q, "QSettings", lambda *args: QSettings(str(path), QSettings.Format.IniFormat))
    tidal = tmp_path / "tidal"
    destination = tmp_path / "qobuz"
    first = q.LocalQobuzImport(None, lambda: str(tidal))
    assert first.directory == "" and first.workers == 1 and first.delay == 0
    assert not first.savePreferences("relative", 1, 0)
    assert not first.savePreferences(str(destination), 0, 0)
    assert not first.savePreferences(str(destination), 1, -1)
    assert first.savePreferences(str(destination), 3, 5)
    second = q.LocalQobuzImport(None, lambda: str(tidal))
    assert (second.directory, second.workers, second.delay) == (str(destination), 3, 5)
    assert not tidal.exists()
    first.shutdown()
    second.shutdown()

def test_configured_import_parallel_counts_and_local_paths(tmp_path, monkeypatch):
    from pathlib import Path
    from threading import Event
    paths = [tmp_path / f"{i}.flac" for i in range(13)]
    calls = []
    def fake_export(path, base, playlist, **kwargs):
        calls.append((path, base, playlist))
        return {"status": "exported"}
    monkeypatch.setattr(q, "export_file", fake_export)
    progress = []
    outcome = q.run_configured_import(paths, tmp_path, "Qobuz", "flac", Event(),
                                      lambda *args: progress.append(args), workers=3)
    assert outcome == {"exported": 13, "skipped": 0, "verified-existing": 0, "failed": 0, "cancelled": 0}
    assert sorted(x[0] for x in calls) == sorted(paths)
    assert all(x[1:] == (tmp_path, "Qobuz") for x in calls)
    assert [x[0] for x in progress] == list(range(1,14))

def test_configured_delay_is_interruptible(tmp_path, monkeypatch):
    from threading import Event
    event = Event()
    calls = []
    def fake_export(path, base, playlist, **kwargs):
        calls.append(path)
        event.set()
        return {"status": "exported"}
    monkeypatch.setattr(q, "export_file", fake_export)
    paths = [tmp_path / f"{i}.flac" for i in range(4)]
    outcome = q.run_configured_import(paths, tmp_path, "Qobuz", "flac", event,
                                      lambda *args: None, workers=1, delay=60)
    assert outcome["exported"] == 1 and outcome["cancelled"] == 3
    assert calls == paths[:1]
