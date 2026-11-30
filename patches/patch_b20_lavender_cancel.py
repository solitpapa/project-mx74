#!/usr/bin/env python3
"""B20: synchronize Lavender's idle state after acknowledged cancellation."""
from pathlib import Path
import ast
import sys
root = Path(sys.argv[1])

def edit(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path, old[:100], s.count(old))
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")

edit("waves/waves_ui/qml/SettingsPage.qml",
'''                                            onWantChanged: {
                                                var wait = want === "downloading" ? 0 : 1200 - (Date.now() - page.lavGetAt)''',
'''                                            onWantChanged: {
                                                // Acknowledged cancel/idle is not a download result.
                                                // Never keep a stale progress bar or its click target
                                                // alive for the minimum display time after cancellation.
                                                // Stop both timers/animations before publishing the idle
                                                // face, including when a download fade is still pending.
                                                if (want === "") {
                                                    faceHold.stop()
                                                    faceSwap.stop()
                                                    faceNext = ""
                                                    face = ""
                                                    faceError = page.lavGetError
                                                    faceK = 1
                                                    return
                                                }
                                                // Keep the existing minimum display time for actual
                                                // success/refusal and the existing verification path.
                                                var wait = want === "downloading" ? 0 : 1200 - (Date.now() - page.lavGetAt)''')
edit("tests/test_settings_lavender_key.py",
'''    lget.fetch = fetch_refused
    q("settingsPage.getLavender()")''',
'''    # Also exercise a fast cancel DURING the 1200 ms minimum bar hold.
    # Do not let the test succeed merely because the original click happened
    # after that hold. Use the actual UI and real cancellation worker again.
    if not bridge._lavender_get_abort.is_set() or bridge._lavender_get_inflight:
        failures.append("first cancel did not actually stop the worker")
    lget.fetch = fetch_until_canceled
    q("settingsPage.getLavender()")
    settle(350)
    if not bar.isVisible() or get_btn.isVisible():
        failures.append("fast cancel setup did not show the actual progress bar")
    cancel = drawer_part("lavenderCancel")
    center = cancel.mapToScene(cancel.boundingRect().center())
    QTest.mouseClick(
        root, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(center.x()), int(center.y()))
    )
    settle(350)
    if (bar.isVisible() or not get_btn.isVisible() or q("settingsPage.lavGet") != ""
            or not bridge._lavender_get_abort.is_set() or bridge._lavender_get_inflight):
        failures.append("fast cancel did not restore the idle UI and stop its worker during the hold")
    lget.fetch = fetch_refused
    q("settingsPage.getLavender()")''')
print("PASS: Lavender acknowledged idle cancels pending face hold/animation; add real early-cancel check, preserve refusal hold and installer verification")
