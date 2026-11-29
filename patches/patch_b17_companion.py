#!/usr/bin/env python3
"""B17 companion preview: local library import and launch of an installed app.
Does not vendor qobuz-dl-gui, call its network routes, handle credentials,
fetch streaming files, or alter the verified B16 TIDAL backend.
"""
import ast
import sys
from pathlib import Path
root = Path(sys.argv[1])
qml = root / "waves/waves_ui/qml/Main.qml"
controller = root / "waves/waves_ui/qobuz_local.py"
def edit(path, old, new):
    s = path.read_text(encoding="utf-8")
    assert s.count(old) == 1, (str(path), old[:100], s.count(old))
    s = s.replace(old, new, 1)
    if path.suffix == ".py":
        ast.parse(s, filename=str(path))
    path.write_text(s, encoding="utf-8")
edit(qml, 'title: "Waves Custom · Build 16"', 'title: "Waves Custom · Build 17 Preview"')
edit(qml, '" CUSTOM · BUILD 16"', '" CUSTOM · BUILD 17 PREVIEW"')
edit(qml, 'text: "Qobuz · Local FLAC import"', 'text: "Qobuz · Companion / Local FLAC"')
edit(qml, '''text: "Online playlist access is not enabled. Import purchased or otherwise authorized local FLAC files into the download folder configured in Waves. Original audio and tags are preserved."''', '''text: "Open an already installed Qobuz-DL-GUI as a separate application. Waves does not share accounts or invoke its download engine. Import authorized local FLACs into the selected playlist folder without changing audio or tags."''')
edit(qml, '''                Button {
                    text: "Choose FLAC files"''', '''                Button {
                    objectName: "qobuzOpenCompanion"
                    text: "Open Qobuz-DL-GUI"
                    enabled: !waves.qobuzLocal.busy
                    onClicked: waves.qobuzLocal.openCompanion()
                }
                Button {
                    text: "Choose FLAC files"''')
edit(controller, 'from pathlib import Path\n', 'from pathlib import Path\nimport sys\n')
edit(controller, 'QThreadPool, QUrl, Signal, Slot, Qt', 'QThreadPool, QUrl, Signal, Slot, Qt, QProcess')
edit(controller, '    @Slot("QVariant", str, bool)\n    def startImport', '''    @Slot()
    def openCompanion(self):
        """Open an already installed app via macOS Launch Services.
        No shell, URLs, credentials, subprocess commands from users or IPC.
        """
        if self._closed or self._busy:
            return
        if sys.platform != "darwin":
            self._status = "Companion launcher is available on macOS only."
        else:
            candidates = [Path("/Applications/Qobuz-DL-GUI.app"),
                          Path.home() / "Applications" / "Qobuz-DL-GUI.app"]
            installed = next((p for p in candidates if p.is_dir()), None)
            if installed is None:
                self._status = "Qobuz-DL-GUI is not installed in Applications."
            else:
                try:
                    started, _ = QProcess.startDetached("/usr/bin/open", ["-a", str(installed)])
                    self._status = ("Requested opening the installed companion." if started
                                    else "macOS could not start the companion launcher.")
                except (OSError, RuntimeError):
                    self._status = "macOS could not start the companion launcher."
        self.changed.emit()

    @Slot("QVariant", str, bool)
    def startImport''')
# Keep all B16 assertions, changing only the expected version label.
p = root / "tests/test_custom_build10.py"
edit(p, 'assert root.property("title") == "Waves Custom · Build 16"', 'assert root.property("title") == "Waves Custom · Build 17 Preview"')
edit(p, 'assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 16"', 'assert mark.property("text") == "v0.2.11 CUSTOM · BUILD 17 PREVIEW"')
print("B17 companion preview: local import plus explicit launch of installed standalone application; no online integration.")
