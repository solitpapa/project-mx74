#!/usr/bin/env python3
"""Conservative responsiveness patch for My Tidal DOWNLOAD ALL in v0.2.9.

Does not touch download concurrency, FLAC decoding, TIDAL API, persistence,
or the previously reported native Segmentation fault.
"""
from __future__ import annotations
import ast
from pathlib import Path
import sys

BEFORE = '''    def _enqueue_collections(self, gen: int, kind: str, keys) -> None:
        """Queue the playlists or mixes a My Tidal DOWNLOAD ALL gathered, as
        one queue update. GUI thread (via ``_collectionsQueued``), like a
        click on each row's own button. A batch STOP overtook queues nothing;
        stopAll already handed the header button back."""
        if gen != self._scan_gen:
            return
        start = self.downloadPlaylist if kind == "playlist" else self.downloadMix
        with self._queue_batch():
            for key in keys:
                start(str(key))
'''

AFTER = '''    def _enqueue_collections(self, gen: int, kind: str, keys) -> None:
        """Queue collections in small Qt event-loop batches.

        Keeps UI responsive during My Tidal DOWNLOAD ALL while preserving
        queue order, cancellation and original download processing.
        """
        if gen != self._scan_gen:
            return
        items = tuple(str(key) for key in keys)
        if not items:
            return
        start = self.downloadPlaylist if kind == "playlist" else self.downloadMix
        batch_size = 4

        def enqueue_part(offset: int) -> None:
            if gen != self._scan_gen:
                return
            with self._queue_batch():
                for key in items[offset : offset + batch_size]:
                    if gen != self._scan_gen:
                        return
                    start(key)
            next_offset = offset + batch_size
            if next_offset < len(items) and gen == self._scan_gen:
                QtCore.QTimer.singleShot(0, lambda: enqueue_part(next_offset))

        enqueue_part(0)
'''

def main():
    root=Path(sys.argv[1])
    target=root/"waves/waves_ui/backend.py"
    manifest=root/"pyproject.toml"
    if not target.is_file() or 'version = "0.2.9"' not in manifest.read_text():
        raise SystemExit("ABORT: unexpected source version.")
    source=target.read_text(encoding="utf-8")
    count=source.count(BEFORE)
    if count != 1:
        raise SystemExit(f"ABORT: queue method source mismatch ({count} occurrences); no changes made")
    revised=source.replace(BEFORE, AFTER, 1)
    ast.parse(revised, filename=str(target))
    target.write_text(revised, encoding="utf-8")
    print("PASS: My Tidal DOWNLOAD ALL yields to Qt after four collections.")

if __name__=="__main__":
    main()
