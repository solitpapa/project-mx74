#!/usr/bin/env python3
"""Native Qobuz portal entry. No account credentials or service API."""
from pathlib import Path
import sys

path = Path(sys.argv[1]) / "waves/waves_ui/qml/Main.qml"
original = path.read_text(encoding="utf-8")
anchor = '''                NavTab {
                    label: "Settings"
                    active: root.settingsOpen'''
addition = '''                // Qobuz portal only; no implicit account or streaming API access.
                NavTab {
                    objectName: "qobuzPortalTab"
                    label: "Qobuz (web)"
                    active: false
                    onClicked: Qt.openUrlExternally("https://play.qobuz.com/")
                }
'''
assert original.count(anchor) == 1, "Qobuz navigation anchor changed"
assert "qobuzPortalTab" not in original, "Qobuz portal already installed"
updated = original.replace(anchor, addition + anchor, 1)
assert updated.replace(addition, "", 1) == original
assert updated.count('Qt.openUrlExternally("https://play.qobuz.com/")') == 1
path.write_text(updated, encoding="utf-8")
print("PASS: Qobuz portal inserted; TIDAL QML unchanged outside added tab")
