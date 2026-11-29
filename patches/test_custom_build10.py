"""Build 10: exercise replacement dialog runtime, not just QML loading. All catalogue interactions are synthetic."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

_EXIT_OK = 0
_EXIT_BROKEN = 1
_EXIT_NO_QT = 77

QML_DIR = Path(__file__).resolve().parent.parent / "waves" / "waves_ui" / "qml"


def test_replacement_dialog_runtime_without_errors_or_warnings():
    """Runs in a SUBPROCESS like the other Main.qml scenarios: building the
    bridge installs process-global handlers that must not leak into the suite."""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="waves-qml-load-test-")
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--run-scenario"],
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    report = (proc.stdout + proc.stderr).strip()
    if proc.returncode == _EXIT_NO_QT:
        pytest.skip("PySide6 / offscreen Qt unavailable")
    assert proc.returncode == _EXIT_OK, (
        "the QML did not load cleanly. Every scenario test SKIPS on this, so "
        "nothing else in the suite will tell you:\n" + report
    )


def _run_scenario() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from PySide6.QtCore import QUrl, QObject, Slot, QMetaObject, Qt, QPoint
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression
        from PySide6.QtTest import QTest
        from PySide6.QtQuick import QQuickItem
    except Exception as exc:
        print(f"Qt unavailable: {exc}", file=sys.stderr)
        return _EXIT_NO_QT

    from _qml_offline import patch_offline

    patch_offline()

    app = QGuiApplication.instance() or QGuiApplication([])
    if sys.platform != "darwin":
        # Main.qml's Settings blocks need the names app.py sets, or Linux's
        # QSettings refuses to start and warns. Here it writes under the
        # sandboxed XDG_CONFIG_HOME; on macOS it would reach the real
        # Preferences folder, and there the bundle id already serves.
        app.setApplicationName("Waves")
        app.setOrganizationName("Waves")
    try:
        from waves.waves_ui.backend import WavesBridge
    except Exception as exc:
        print(f"Qt platform/backend unavailable: {exc}", file=sys.stderr)
        return _EXIT_NO_QT

    warnings: list[str] = []
    engine = QQmlApplicationEngine()
    # The bridge must be held in a local: let it be collected and every `waves`
    # read in the QML resolves against null, which reports as a wall of
    # warnings that look like a regression and are not.
    source = {"id": "100000106", "title": "Fixture Four",
              "artist": "Artist Zeta", "duration": 300, "isrc": "", "album": ""}
    candidate = dict(source, id="100000107", album="Synthetic release")

    class OfflineBridge(WavesBridge):
        def __init__(self):
            super().__init__(tidal=None)
            self.approved = {}
            self.searches = []
            self.downloads = []

        @Slot(int, int)
        def findReplacements(self, qid, offset):
            self.searches.append((qid, offset))
            if offset == 0:
                rows = []
                for i in range(20):
                    src = source if i == 10 else dict(source, id=str(1000 + i))
                    dst = candidate if i == 10 else dict(candidate, id=str(2000 + i))
                    rows.append({"source": src, "candidate": dst,
                                 "approved": self.approved.get(src["id"]) == dst["id"],
                                 "note": "Synthetic match"})
            else:
                rows = [{"source": dict(source, id="999"), "candidate": {},
                         "note": "No sufficiently close catalogue match"}]
            self.replacementResults.emit(qid, rows, "Catalogue matches", offset, 26)

        @Slot(int, result=bool)
        def hasApprovedReplacements(self, qid):
            return qid == 42 and bool(self.approved)

        @Slot(int, str, str, bool, result=bool)
        def approveReplacement(self, qid, sid, cid, approve):
            assert (qid, sid, cid) == (42, source["id"], candidate["id"])
            if approve:
                self.approved[sid] = cid
            else:
                self.approved.pop(sid, None)
            return True

        @Slot(int, result=bool)
        def downloadApprovedReplacements(self, qid):
            assert self.approved
            self.downloads.append(qid)
            return True

    bridge = OfflineBridge()
    engine.rootContext().setContextProperty("waves", bridge)
    engine.rootContext().setContextProperty("monoFont", "JetBrains Mono")
    engine.rootContext().setContextProperty("uiFontFamily", app.font().family())
    # engine.warnings, NOT qInstallMessageHandler: the message handler misses
    # what the engine reports through this signal, and a gate that collects
    # nothing reports zero warnings forever.
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))

    if not engine.rootObjects():
        print("Main.qml FAILED to load", file=sys.stderr)
        for w in warnings:
            print(f"  {w}", file=sys.stderr)
        return _EXIT_BROKEN
    root = engine.rootObjects()[0]
    for expr, expected in (
        ('queueLedgerLabel("Artist Beta, Artist Gamma", "Fixture Two")', "Artist Beta, Artist Gamma - Fixture Two"),
        ('queueLedgerLabel("", "Fixture Two")', "Fixture Two"),
        ('queueLedgerLabel("Artist", "")', "Artist"),
    ):
        ex = QQmlExpression(engine.rootContext(), root, expr)
        value = ex.evaluate()
        assert not ex.hasError(), ex.error().toString()
        assert (value[0] if isinstance(value, tuple) else value) == expected
    assert root.property("supportNoteEnabled") is False
    assert root.property("title") == "Waves Custom · Build 14"
    mark = root.findChild(QObject, "customBuildVersion")
    assert mark is not None
    assert mark.property("text") == "v0.2.10 CUSTOM · BUILD 14"
    assert not mark.childItems(), "Version label must not have a clickable updater child"
    dialog = root.findChild(QObject, "customReplacementDialog")
    assert dialog is not None
    def evaluate(expression):
        ex = QQmlExpression(engine.rootContext(), dialog, expression)
        value = ex.evaluate()
        assert not ex.hasError(), ex.error().toString()
        return value[0] if isinstance(value, tuple) else value

    def control(name):
        obj = root.findChild(QObject, name)
        assert obj is not None, name
        return obj

    def click(obj):
        assert obj.property("enabled"), obj.objectName()
        assert QMetaObject.invokeMethod(obj, "clicked", Qt.ConnectionType.DirectConnection)
        QTest.qWait(120)

    evaluate("showFor(42)")
    QTest.qWait(200)
    assert bridge.searches == [(42, 0)]
    assert dialog.property("visible")
    # Click the backdrop, then press Escape: neither may close the popup.
    QTest.mouseClick(root, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(5, 5))
    QTest.qWait(200)
    assert dialog.property("visible"), "Backdrop click closed replacement review"
    QTest.keyClick(root, Qt.Key.Key_Escape)
    QTest.qWait(200)
    assert dialog.property("visible"), "Escape closed explicit-close replacement review"
    assert dialog.property("searchBusy") is False
    assert dialog.property("reviewMessage") == "Catalogue matches"
    assert evaluate("reviewRows.length") == 20
    assert not control("customDownloadApproved").property("enabled")
    click(control("customNextReplacement"))
    assert bridge.searches[-1] == (42, 20)
    assert evaluate("reviewRows[0].note") == "No sufficiently close catalogue match"
    assert not control("customDownloadApproved").property("enabled")
    click(control("customPreviousReplacement"))
    assert bridge.searches[-1] == (42, 0)
    # Exercise the exact delegate click handler using the visible delegate.
    # QML's ListView delegates are visual children and not always QObject children.
    listing = control("customReplacementList")
    # Access the actual ListView instance, not a private QML id from an external expression.
    origin = listing.property("originY")
    assert listing.setProperty("contentY", float(origin) + 10 * 110 - 120)

    QTest.qWait(200)
    initial_y = listing.property("contentY")
    assert initial_y > 300, "Test must scroll away from the top"
    candidates = []
    def visit(item):
        if (item.objectName() == "customApproveCandidate" and item.property("visible")
                and item.property("sourceId") == source["id"]):
            candidates.append(item)
        for child in item.childItems():
            visit(child)
    content = dialog.property("contentItem")
    assert isinstance(content, QQuickItem), "Dialog content item did not resolve"
    visit(content)
    assert len(candidates) == 1
    click(candidates[0])
    assert bridge.approved
    assert dialog.property("reviewHasApproved")
    assert control("customDownloadApproved").property("enabled")
    assert evaluate('isCandidateApproved("100000106", "100000107")') is True
    assert abs(listing.property("contentY") - initial_y) <= 1, "Approval scrolled the list"
    assert candidates[0].property("label") == "REVOKE"
    assert candidates[0].property("danger") is True
    assert dialog.property("reviewMessage") == "Approved locally. Download with the button below."
    candidates.clear()
    visit(content)
    assert len(candidates) == 1
    assert candidates[0].property("label") == "REVOKE"
    click(candidates[0])
    assert not bridge.approved
    assert not control("customDownloadApproved").property("enabled")
    assert abs(listing.property("contentY") - initial_y) <= 1, "Revocation scrolled the list"
    candidates.clear()
    visit(content)
    assert len(candidates) == 1
    click(candidates[0])
    assert bridge.approved
    assert abs(listing.property("contentY") - initial_y) <= 1, "Second approval scrolled the list"
    assert control("customDownloadApproved").property("primary") is True
    assert control("customCloseReplacement").property("icon") == "close"
    # Closing and reopening must not leak old dialog rows or clear persisted approvals.
    click(control("customCloseReplacement"))
    QTest.qWait(300)
    assert dialog.property("qid") == -1
    evaluate("showFor(42)")
    QTest.qWait(200)
    assert control("customDownloadApproved").property("enabled")
    click(control("customDownloadApproved"))
    QTest.qWait(300)
    assert bridge.downloads == [42]
    assert dialog.property("qid") == -1
    if warnings:
        print(f"Main.qml loaded with {len(warnings)} engine warning(s):", file=sys.stderr)
        for w in warnings:
            print(f"  {w}", file=sys.stderr)
        return _EXIT_BROKEN
    print("Main.qml loaded, 0 warnings", flush=True)
    return _EXIT_OK


if __name__ == "__main__":
    raise SystemExit(_run_scenario())


def test_watchdog_never_arms_or_cancels_native_dump(monkeypatch):
    """Regression for the macOS sample: no native timed dump may block GUI."""
    import faulthandler
    from unittest.mock import Mock
    from PySide6 import QtCore
    from waves.waves_ui import diagnostics

    def forbidden(*args, **kwargs):
        pytest.fail("Heartbeat called the blocking native traceback timer")

    monkeypatch.setattr(faulthandler, "dump_traceback_later", forbidden)
    monkeypatch.setattr(faulthandler, "cancel_dump_traceback_later", forbidden)
    warning = Mock()
    monkeypatch.setattr(diagnostics.logger, "warning", warning)

    class FakeTimer:
        def __init__(self):
            self.timeout = Mock()
            self.running = False

        def setInterval(self, value):
            self.interval = value

        def start(self):
            self.running = True

        def stop(self):
            self.running = False

    monkeypatch.setattr(QtCore, "QTimer", FakeTimer)
    watchdog = diagnostics._Watchdog()
    for _ in range(20):
        watchdog.start(None)
        timer = watchdog._timer
        assert timer.running
        watchdog.start(None)
        assert watchdog._timer is timer
        watchdog._last_tick = diagnostics.time.monotonic() - 30.0
        watchdog._tick()
        watchdog.stop()
        watchdog.stop()
        assert not timer.running
        assert watchdog._timer is None
    assert warning.call_count >= 20
    assert all(call.args[0] == "[freeze] event loop blocked ~%.1fs (recovered)"
               for call in warning.call_args_list)
