#!/usr/bin/env python3
"""Independent B17 local-import preferences; never write DL-GUI or TIDAL configuration."""
import ast
import sys
from pathlib import Path
root = Path(sys.argv[1])
p = root / "waves/waves_ui/qobuz_local.py"
s = p.read_text(encoding="utf-8")
def edit(old,new):
    global s
    assert s.count(old) == 1, (old[:120],s.count(old))
    s = s.replace(old,new,1)
edit("from threading import Event\n", "from threading import Event\nfrom concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED\n")
edit("Qt, QProcess\n", "Qt, QProcess, QSettings\n")
edit("class _ImportWorker(QRunnable):", '''def run_configured_import(paths, base, playlist, tool, cancel, progress, *, reverify=False, workers=1, delay=0):
    """Bounded local copying only. No account, catalogue or media requests."""
    workers = min(4, max(1, int(workers)))
    delay = min(60, max(0, int(delay)))
    if workers == 1 and not delay:
        return run_import(paths, base, playlist, tool, cancel, progress, reverify=reverify)
    totals = {"exported": 0, "skipped": 0, "verified-existing": 0, "failed": 0, "cancelled": 0}
    def one(path):
        try:
            # If two local files resolve to the same name, re-evaluate the
            # no-clobber destination after the first atomic publish.
            try:
                result = export_file(path, base, playlist, flac_tool=tool, redownload=reverify)
            except FileExistsError:
                result = export_file(path, base, playlist, flac_tool=tool, redownload=reverify)
            status = result["status"]
            return status if status in ("exported", "skipped", "verified-existing") else "failed"
        except Exception:
            return "failed"
    done = 0
    i = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {}
        while i < len(paths) or pending:
            while i < len(paths) and len(pending) < workers and not cancel.is_set():
                if i and delay and cancel.wait(delay):
                    break
                path = paths[i]
                pending[pool.submit(one, path)] = path
                i += 1
            if not pending:
                break
            finished, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in finished:
                path = pending.pop(future)
                status = future.result()
                totals[status] += 1
                done += 1
                progress(done, len(paths), path.name, status)
    totals["cancelled"] = len(paths) - i
    return totals


class _ImportWorker(QRunnable):''')
edit("        self._destination = destination\n", '''        # Separate namespace: never read or write TIDAL's destination or
        # the installed companion's configuration/credentials.
        self._prefs = QSettings("Waves", "QobuzLocalPreview")
        self._directory = str(self._prefs.value("directory", "") or "")
        try:
            self._workers = min(4, max(1, int(self._prefs.value("workers", 1))))
            self._delay = min(60, max(0, int(self._prefs.value("delay", 0))))
        except (TypeError, ValueError):
            self._workers, self._delay = 1, 0
''')
edit("    @Property(bool, notify=changed)\n    def busy", '''    @Property(str, notify=changed)
    def directory(self):
        return self._directory

    @Property(int, notify=changed)
    def workers(self):
        return self._workers

    @Property(int, notify=changed)
    def delay(self):
        return self._delay

    @Slot(str, int, int, result=bool)
    def savePreferences(self, directory, workers, delay):
        if self._closed or self._busy:
            return False
        path = str(directory or "").strip()
        if not path or not Path(path).is_absolute() or not (1 <= workers <= 4 and 0 <= delay <= 60):
            self._status = "Choose an absolute local destination; workers 1–4, delay 0–60 seconds."
            self.changed.emit()
            return False
        self._directory, self._workers, self._delay = path, workers, delay
        self._prefs.setValue("directory", path)
        self._prefs.setValue("workers", workers)
        self._prefs.setValue("delay", delay)
        self._prefs.sync()
        self._status = "Local Qobuz preferences saved."
        self.changed.emit()
        return True

    @Property(bool, notify=changed)
    def busy''')
edit('            base = str(self._destination() or "").strip()', '            base = self._directory\n            workers, delay = self._workers, self._delay')
edit('                    result = run_import(paths, base, name, tool, self._cancel, self.progress.emit, reverify=reverify)', '                    result = run_configured_import(paths, base, name, tool, self._cancel, self.progress.emit, reverify=reverify, workers=workers, delay=delay)')
ast.parse(s, filename=str(p))
p.write_text(s,encoding="utf-8")
p = root / "waves/waves_ui/qml/Main.qml"
s = p.read_text(encoding="utf-8")
edit('''    Popup {
        id: qobuzLocalPopup''', '''    FolderDialog {
        id: qobuzChooseDestination
        title: "Choose independent Qobuz local library folder"
        onAccepted: qobuzSettingsPath.text = selectedFolder.toString().startsWith("file://") ? decodeURIComponent(selectedFolder.toString().slice(7)) : ""
    }
    Dialog {
        id: qobuzSettingsDialog
        objectName: "qobuzSettingsDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(root.width - 60, 620)
        modal: true
        closePolicy: Popup.NoAutoClose
        title: "Qobuz Settings — local import"
        onOpened: {
            qobuzSettingsPath.text = waves.qobuzLocal.directory
            qobuzWorkers.value = waves.qobuzLocal.workers
            qobuzDelay.value = waves.qobuzLocal.delay
        }
        contentItem: ColumnLayout {
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                textFormat: Text.PlainText
                text: "Independent local import settings. Online download parameters remain in the standalone Qobuz-DL-GUI. Default local workers: 1; delay: 0 s."
            }
            RowLayout {
                Layout.fillWidth: true
                TextField { id: qobuzSettingsPath; objectName: "qobuzSettingsPath"; Layout.fillWidth: true; placeholderText: "Separate Qobuz destination" }
                Button { text: "Browse"; onClicked: qobuzChooseDestination.open() }
            }
            RowLayout {
                Label { text: "Local parallel files" }
                SpinBox { id: qobuzWorkers; objectName: "qobuzWorkers"; from: 1; to: 4; value: 1 }
                Label { text: "Local start interval (s)" }
                SpinBox { id: qobuzDelay; objectName: "qobuzDelay"; from: 0; to: 60; value: 0 }
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                textFormat: Text.PlainText
                text: "Folder: playlist name. Filename: all credited artists - full title.flac. Original FLAC, tags, lyrics and artwork preserved. Existing different files are never overwritten."
            }
            RowLayout {
                Button {
                    objectName: "qobuzSaveSettings"
                    text: "Save"
                    onClicked: {
                        if (waves.qobuzLocal.savePreferences(qobuzSettingsPath.text, qobuzWorkers.value, qobuzDelay.value))
                            qobuzSettingsDialog.close()
                    }
                }
                Button { text: "Cancel"; onClicked: qobuzSettingsDialog.close() }
            }
        }
    }
    Popup {
        id: qobuzLocalPopup''')
edit('''            TextField {
                id: qobuzPlaylistName''', '''            RowLayout {
                Layout.fillWidth: true
                Label {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    text: waves.qobuzLocal.directory || "Set independent Qobuz destination"
                }
                Button {
                    objectName: "qobuzSettingsButton"
                    text: "Qobuz Settings"
                    enabled: !waves.qobuzLocal.busy
                    onClicked: qobuzSettingsDialog.open()
                }
            }
            TextField {
                id: qobuzPlaylistName''')
edit('enabled: !waves.qobuzLocal.busy && qobuzLocalPopup.files.length > 0 && qobuzPlaylistName.text.trim() !== ""', 'enabled: !waves.qobuzLocal.busy && !!waves.qobuzLocal.directory && qobuzLocalPopup.files.length > 0 && qobuzPlaylistName.text.trim() !== ""')
p.write_text(s,encoding="utf-8")
# Update the real local UI fixture to explicitly choose its own destination.
p = root / "tests/test_qobuz_local_workspace.py"
s = p.read_text(encoding="utf-8")
edit("    bridge.settings.data.download_base_path = base\n", '''    bridge.settings.data.download_base_path = str(Path(base).parent / "unrelated-tidal")
    assert bridge.qobuzLocal.savePreferences(base, 1, 0)
    assert bridge.qobuzLocal.directory == base
    assert bridge.settings.data.download_base_path != base
''')
p.write_text(s,encoding="utf-8")
print("B17 independent local settings and local copy controls; companion online settings untouched")
