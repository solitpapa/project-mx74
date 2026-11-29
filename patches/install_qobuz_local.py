#!/usr/bin/env python3
"""Install the local-only Qobuz workspace after the verified B14 migration."""
from pathlib import Path
import ast
import shutil
import sys

root = Path(sys.argv[1])
patches = Path(__file__).resolve().parent
qml = root / "waves/waves_ui/qml/Main.qml"
backend = root / "waves/waves_ui/backend.py"

def edit(path, old, new):
    s = path.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path, old[:100])
    s = s.replace(old, new, 1)
    if path.suffix == ".py":
        ast.parse(s, filename=str(path))
    path.write_text(s, encoding="utf-8")

for src, dst in [
    ("authorized_flac_export.py", "waves/custom_local_flac.py"),
    ("qobuz_local_controller.py", "waves/waves_ui/qobuz_local.py"),
    ("QobuzLocalPopup.qml", "waves/waves_ui/qml/QobuzLocalPopup.qml"),
]:
    target = root / dst
    assert not target.exists(), target
    shutil.copyfile(patches / src, target)

edit(backend, "from waves.worker import Worker\n",
     "from waves.worker import Worker\nfrom .qobuz_local import LocalQobuzImport\n")
edit(backend, "        self.settings = Settings()\n",
     """        self.settings = Settings()
        self._qobuz_local = LocalQobuzImport(
            self, lambda: self.settings.data.download_base_path)
""")
edit(backend, "    def _set_status(self, message: str) -> None:\n",
     """    @QtCore.Property(QtCore.QObject, constant=True)
    def qobuzLocal(self):
        return self._qobuz_local

    def _set_status(self, message: str) -> None:
""")
edit(backend, "        # Before any of that: the freeze watchdog.",
     """        if getattr(self, "_qobuz_local", None) is not None:
            self._qobuz_local.shutdown()
        # Before any of that: the freeze watchdog.""")
edit(qml, "    id: root\n", """    id: root
    Loader {
        id: qobuzWorkspaceLoader
        active: false
        source: "QobuzLocalPopup.qml"
        onLoaded: item.open()
    }
""")
edit(qml, '''                NavTab {
                    label: "Settings"
                    active: root.settingsOpen''', '''                NavTab {
                    objectName: "qobuzLocalTab"
                    label: "Qobuz"
                    active: qobuzWorkspaceLoader.item !== null && qobuzWorkspaceLoader.item.visible
                    onClicked: {
                        if (qobuzWorkspaceLoader.item) qobuzWorkspaceLoader.item.open()
                        else qobuzWorkspaceLoader.active = true
                    }
                }
                NavTab {
                    label: "Settings"
                    active: root.settingsOpen''')
print("PASS: native local-only Qobuz module installed; no provider API or TIDAL transport edits")
