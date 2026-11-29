"""Native offline import controller for user-selected, authorized local FLACs.

No service session, credentials, network requests, or TIDAL state. One worker
per import; only the UI thread changes QObject properties. Never overwrite.
"""
from pathlib import Path
import shutil
from threading import Event

from PySide6.QtCore import QObject, Property, QRunnable, QThreadPool, QUrl, Signal, Slot, Qt

from waves.custom_local_flac import component, export_file


def local_paths(values):
    """Only explicit local file URLs or absolute paths; no remote URL fetch."""
    if hasattr(values, "toVariant"):
        values = values.toVariant()
    out = []
    seen = set()
    for value in values or []:
        url = value if isinstance(value, QUrl) else QUrl(str(value))
        if url.isLocalFile() and url.host() in ("", "localhost"):
            raw = url.toLocalFile()
        elif url.scheme() == "" and Path(str(value)).is_absolute():
            raw = str(value)
        else:
            raise ValueError("Select local FLAC files only.")
        path = Path(raw)
        if path.suffix.casefold() != ".flac":
            raise ValueError("Select local FLAC files only.")
        # No blocking filesystem access in the GUI thread.
        if path not in seen:
            seen.add(path)
            out.append(path)
    return out


def run_import(paths, base, playlist, tool, cancel, progress, *, reverify=False):
    """Sequential, bounded work; continue after an individual file failure."""
    totals = {"exported": 0, "skipped": 0, "verified-existing": 0, "failed": 0, "cancelled": 0}
    for index, path in enumerate(paths):
        if cancel.is_set():
            totals["cancelled"] = len(paths) - index
            break
        try:
            outcome = export_file(path, base, playlist, flac_tool=tool, redownload=reverify)
            status = outcome["status"]
            if status not in ("exported", "skipped", "verified-existing"):
                raise ValueError("Unexpected local result")
        except Exception:
            # Don't disclose filesystem paths or arbitrary decoder stderr to logs.
            status = "failed"
        totals[status] += 1
        progress(index + 1, len(paths), path.name, status)
    return totals


class _ImportWorker(QRunnable):
    def __init__(self, work):
        super().__init__()
        self.work = work

    def run(self):
        self.work()


class LocalQobuzImport(QObject):
    changed = Signal()
    progress = Signal(int, int, str, str)
    finished = Signal("QVariant")
    _done = Signal("QVariant")

    def __init__(self, parent, destination):
        super().__init__(parent)
        self._destination = destination
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._cancel = Event()
        self._busy = False
        self._closed = False
        self._status = ""
        self._done.connect(self._finish, Qt.ConnectionType.QueuedConnection)

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Property(str, notify=changed)
    def status(self):
        return self._status

    @Slot("QVariant", str, bool)
    def startImport(self, values, playlist, reverify):
        if self._closed or self._busy:
            return
        try:
            paths = local_paths(values)
            name = component(playlist)
            base = str(self._destination() or "").strip()
            if not paths or not base or not Path(base).is_absolute():
                raise ValueError("Choose FLAC files and set the download folder in Settings.")
        except (TypeError, ValueError):
            self._status = "Choose local FLAC files, a playlist name and a valid download folder."
            self.changed.emit()
            return
        self._cancel.clear()
        self._busy = True
        self._status = "Importing local FLAC files..."
        self.changed.emit()

        def work():
            try:
                tool = shutil.which("flac") or shutil.which("flac", path="/opt/homebrew/bin:/usr/local/bin:/usr/bin")
                if not tool:
                    result = {"error": "FLAC integrity decoder not found. Install the trusted flac command-line tool."}
                elif not Path(base).is_dir():
                    result = {"error": "The configured download folder is unavailable."}
                else:
                    result = run_import(paths, base, name, tool, self._cancel, self.progress.emit, reverify=reverify)
            except Exception:
                result = {"error": "Local import could not start."}
            self._done.emit(result)

        self._pool.start(_ImportWorker(work))

    @Slot()
    def cancel(self):
        if self._busy:
            self._cancel.set()
            self._status = "Stopping after the current file..."
            self.changed.emit()

    @Slot("QVariant")
    def _finish(self, result):
        self._busy = False
        self._status = str(result.get("error") or (
            "Saved: {exported}; already present: {skipped}; verified: {verified-existing}; "
            "failed: {failed}; cancelled: {cancelled}.".format(**result)))
        self.changed.emit()
        self.finished.emit(result)

    def shutdown(self):
        self._closed = True
        self._cancel.set()
        # The worker may finish one local, atomically written file; no queued
        # operations survive quit. Bounded decoder timeout lives in exporter.
        self._pool.clear()
        self._pool.waitForDone(1000)
