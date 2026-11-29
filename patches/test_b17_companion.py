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
