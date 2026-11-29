#!/usr/bin/env python3
"""Add the offline Qobuz workspace AFTER the verified TIDAL migration.

Separate patch so the published TIDAL-only build remains reproducible.
No network client, account access, token exchange or streamed file retrieval.
"""
import ast
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
here = Path(__file__).resolve().parent

def edit(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path, old[:100])
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")

exporter = (here / "authorized_flac_export.py").read_text(encoding="utf-8")
old = "check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)"
assert exporter.count(old) == 1
exporter = exporter.replace(old, "check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)")
for target, source in (
    ("waves/custom_local_flac.py", exporter),
    ("waves/waves_ui/qobuz_local.py", (here / "qobuz_local_controller.py").read_text(encoding="utf-8")),
):
    p = root / target
    assert not p.exists(), target
    ast.parse(source, filename=target)
    p.write_text(source, encoding="utf-8")

backend = "waves/waves_ui/backend.py"
edit(backend, "from .bridge_flac import REPORTS_DIR, FlacCheckMixin\n",
     "from .bridge_flac import REPORTS_DIR, FlacCheckMixin\nfrom .qobuz_local import LocalQobuzImport\n")
edit(backend, "        self.settings = Settings()\n",
     "        self.settings = Settings()\n"
     "        self._qobuz_local = LocalQobuzImport(self, lambda: self.settings.data.download_base_path)\n")
edit(backend, "    loggedInChanged = Signal()\n",
     """    @Property(QObject, constant=True)
    def qobuzLocal(self):
        return self._qobuz_local

    loggedInChanged = Signal()
""")
edit(backend, "        # A running FLAC check unwinds after the file it is on (a header write\n",
     "        with contextlib.suppress(Exception):\n"
     "            self._qobuz_local.shutdown()\n"
     "        # A running FLAC check unwinds after the file it is on (a header write\n")

qml = "waves/waves_ui/qml/Main.qml"
edit(qml, "import QtQuick.Layouts\n", "import QtQuick.Layouts\nimport QtQuick.Dialogs\n")
anchor = '''                NavTab {
                    label: "Settings"
                    active: root.settingsOpen'''
edit(qml, anchor, '''                NavTab {
                    objectName: "qobuzLocalTab"
                    label: "Qobuz"
                    active: qobuzLocalPopup.opened
                    onClicked: qobuzLocalPopup.open()
                }
''' + anchor)
edit(qml, "ApplicationWindow {\n    id: root\n", '''ApplicationWindow {
    id: root

    // Local, explicitly selected FLAC files only. The official web player
    // remains external; opening it does not imply an in-app sign-in.
    FileDialog {
        id: qobuzPickFiles
        objectName: "qobuzPickFiles"
        title: "Select purchased or otherwise authorized FLAC files"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["FLAC audio (*.flac *.FLAC)"]
        onAccepted: {
            var picked = []
            for (var i = 0; i < selectedFiles.length; ++i) picked.push(String(selectedFiles[i]))
            qobuzLocalPopup.files = picked
        }
    }
    Popup {
        id: qobuzLocalPopup
        objectName: "qobuzLocalPopup"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(root.width - 60, 680)
        modal: true
        closePolicy: Popup.NoAutoClose
        padding: 20
        property var files: []
        property int processed: 0
        property int totalFiles: 0
        property string lastItem: ""
        background: Rectangle { color: root.surface; radius: 12; border.color: root.border1 }
        contentItem: ColumnLayout {
            spacing: 12
            Label {
                text: "Qobuz · Local FLAC import"
                font.pixelSize: 20; font.bold: true; color: root.textHi
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                textFormat: Text.PlainText
                color: root.textLo
                text: "Online playlist access is not enabled. Import purchased or otherwise authorized local FLAC files into the download folder configured in Waves. Original audio and tags are preserved."
            }
            RowLayout {
                Button {
                    text: "Open official Qobuz website"
                    onClicked: Qt.openUrlExternally("https://play.qobuz.com/")
                }
                Button {
                    text: "Choose FLAC files"
                    enabled: !waves.qobuzLocal.busy
                    onClicked: qobuzPickFiles.open()
                }
                Label {
                    text: qobuzLocalPopup.files.length + " selected"
                    color: root.textLo
                }
            }
            TextField {
                id: qobuzPlaylistName
                objectName: "qobuzLocalPlaylist"
                Layout.fillWidth: true
                enabled: !waves.qobuzLocal.busy
                placeholderText: "Destination playlist folder name"
            }
            CheckBox {
                id: qobuzReverify
                text: "Re-verify identical existing files (never overwrite)"
                enabled: !waves.qobuzLocal.busy
            }
            ProgressBar {
                Layout.fillWidth: true
                from: 0
                to: Math.max(1, qobuzLocalPopup.totalFiles)
                value: qobuzLocalPopup.processed
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                textFormat: Text.PlainText
                color: root.textHi
                text: waves.qobuzLocal.status
            }
            Label {
                Layout.fillWidth: true
                elide: Text.ElideRight
                textFormat: Text.PlainText
                color: root.textLo
                text: qobuzLocalPopup.lastItem
            }
            RowLayout {
                Button {
                    objectName: "qobuzLocalStart"
                    text: "Import missing"
                    enabled: !waves.qobuzLocal.busy && qobuzLocalPopup.files.length > 0 && qobuzPlaylistName.text.trim() !== ""
                    onClicked: {
                        qobuzLocalPopup.processed = 0
                        qobuzLocalPopup.totalFiles = qobuzLocalPopup.files.length
                        qobuzLocalPopup.lastItem = ""
                        waves.qobuzLocal.startImport(qobuzLocalPopup.files, qobuzPlaylistName.text, qobuzReverify.checked)
                    }
                }
                Button {
                    text: "Cancel import"
                    enabled: waves.qobuzLocal.busy
                    onClicked: waves.qobuzLocal.cancel()
                }
                Item { Layout.fillWidth: true }
                Button {
                    text: "Close"
                    enabled: !waves.qobuzLocal.busy
                    onClicked: qobuzLocalPopup.close()
                }
            }
        }
        Connections {
            target: waves.qobuzLocal
            function onProgress(done, total, name, result) {
                qobuzLocalPopup.processed = done
                qobuzLocalPopup.totalFiles = total
                qobuzLocalPopup.lastItem = name + " · " + result
            }
        }
    }

''')
print("PASS: native local Qobuz workspace patched, no TIDAL transfer code changed")
