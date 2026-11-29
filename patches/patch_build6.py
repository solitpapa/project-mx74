"""Build 6: cumulative stability and integrity hardening."""
import ast
from pathlib import Path
import sys

root = Path(sys.argv[1])
assert 'version = "0.2.9"' in (root / "pyproject.toml").read_text()
CHANGES = [
  [
    "waves/ownership.py",
    "        self._shared_reads = False",
    "        # Custom: use the existing locked shared connection, avoiding\n        # per-QThread SQLite connection creation and cross-thread close.\n        self._shared_reads = True"
  ],
  [
    "waves/waves_ui/backend.py",
    "        self._own_pending: set[str] = set()\n        self._own_lock = Lock()",
    "        self._own_pending: set[str] = set()\n        self._own_lock = Lock()\n        self._custom_own_backlog = deque()\n        self._custom_own_draining = False"
  ],
  [
    "waves/waves_ui/backend.py",
    "    _OWN_TTL_BUSY = 45.0",
    "    _OWN_TTL_BUSY = 180.0  # avoid repeated stat calls on busy volume"
  ],
  [
    "waves/waves_ui/backend.py",
    "    def _own_refresh_many(self, tids: list[str]) -> None:",
    "    def _custom_queue_own_refresh(self, tids: list[str]) -> None:\n        \"\"\"Coalesce claimed IDs into one drain job, not one QRunnable per track.\"\"\"\n        with self._own_lock:\n            if not hasattr(self, \"_custom_own_backlog\"):\n                self._custom_own_backlog = deque()\n                self._custom_own_draining = False\n            self._custom_own_backlog.extend(tids)\n            if self._custom_own_draining:\n                return\n            self._custom_own_draining = True\n        try:\n            self._own_pool.start(Worker(self._custom_drain_own_refresh))\n        except Exception:\n            with self._own_lock:\n                self._own_pending.difference_update(self._custom_own_backlog)\n                self._custom_own_backlog.clear()\n                self._custom_own_draining = False\n            raise\n\n    def _custom_drain_own_refresh(self) -> None:\n        \"\"\"Bound store queries and cache publications to 128 IDs per pass.\"\"\"\n        while True:\n            with self._own_lock:\n                if not self._custom_own_backlog:\n                    self._custom_own_draining = False\n                    return\n                batch = [self._custom_own_backlog.popleft()\n                         for _ in range(min(128, len(self._custom_own_backlog)))]\n            try:\n                self._own_refresh_many(batch)\n            except Exception:\n                with self._own_lock:\n                    self._own_pending.difference_update(batch)\n                logger.exception(\"Custom ownership refresh batch failed\")\n\n    def _own_refresh_many(self, tids: list[str]) -> None:"
  ],
  [
    "waves/waves_ui/backend.py",
    "        if need:\n            self._own_pool.start(Worker(lambda: self._own_refresh(tid)))",
    "        if need:\n            enqueue = getattr(self, \"_custom_queue_own_refresh\", None)\n            if enqueue is not None:\n                enqueue([tid])\n            else:\n                self._own_pool.start(Worker(lambda: self._own_refresh(tid)))"
  ],
  [
    "waves/waves_ui/backend.py",
    "            if cold:\n                self._own_pool.start(Worker(lambda: self._own_refresh_many(cold)))",
    "            if cold:\n                enqueue = getattr(self, \"_custom_queue_own_refresh\", None)\n                if enqueue is not None:\n                    enqueue(cold)\n                else:\n                    self._own_pool.start(Worker(lambda: self._own_refresh_many(cold)))"
  ],
  [
    "waves/waves_ui/backend.py",
    "        try:\n            return self._item_tracked(*args, media=media, event_stop=event_stop, **kwargs)\n        finally:",
    "        try:\n            return self._item_tracked(*args, media=media, event_stop=event_stop, **kwargs)\n        except Exception:\n            # Do not log raw URLs, tokens, or exception text here.\n            if not ((getattr(self, \"event_abort\", None) is not None and self.event_abort.is_set())\n                    or (event_stop is not None and event_stop.is_set())):\n                logger.warning(\"Tracked item raised at collection position %s\", kwargs.get(\"list_position\", 0))\n            raise\n        finally:"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "        id: browseItemFreshTimer\n        interval: 5 * 60 * 1000",
    "        id: browseItemFreshTimer\n        // Passive refresh only; explicit navigation/downloads are unchanged.\n        interval: (root.downloadingCount > 0 ? 30 : 5) * 60 * 1000"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "        id: libraryFreshTimer\n        interval: 5 * 60 * 1000",
    "        id: libraryFreshTimer\n        // Passive refresh only; explicit navigation/downloads are unchanged.\n        interval: (root.downloadingCount > 0 ? 30 : 5) * 60 * 1000"
  ],
  [
    "waves/download.py",
    "class Download:",
    "class CustomFlacMismatch(ValueError):\n    \"\"\"A copied FLAC failed its delivered nonzero audio MD5 signature.\"\"\"\n\n\nclass Download:"
  ],
  [
    "waves/download.py",
    "                tmp_path_file = self._extract_flac(tmp_path_file, event_stop)",
    "                try:\n                    tmp_path_file = self._extract_flac(tmp_path_file, event_stop)\n                except CustomFlacMismatch:\n                    self.fn_logger.error(\"FLAC MD5 mismatch: track not published; use the normal Retry action.\")\n                    return False, path_media_dst"
  ],
  [
    "waves/download.py",
    "            self._flac_seal_streaminfo(path_media_out, event_stop)",
    "            if self._flac_seal_streaminfo(path_media_out, event_stop) is False:\n                raise CustomFlacMismatch(\"Extracted FLAC failed its delivered MD5\")"
  ],
  [
    "waves/download.py",
    "    def _flac_seal_streaminfo(self, path_file: pathlib.Path, event_stop: Event | None = None) -> None:",
    "    def _flac_seal_streaminfo(self, path_file: pathlib.Path, event_stop: Event | None = None) -> bool | None:"
  ],
  [
    "waves/download.py",
    "        paper over it. A failure of this step only logs: the file is still\n        the same playable file it was.",
    "        paper over it. Custom refuses to publish an explicit MD5 mismatch;\n        other inconclusive verification failures retain the upstream behavior."
  ],
  [
    "waves/download.py",
    "                f\"FLAC audio does not match its MD5 signature; header kept as delivered: {log_content(path_file)}\"\n            )",
    "                f\"FLAC audio does not match its MD5 signature; header kept as delivered: {log_content(path_file)}\"\n            )\n            return False"
  ]
]
for name, old, new in CHANGES:
    target = root / name
    source = target.read_text(encoding="utf-8")
    assert source.count(old) == 1, f"Unexpected source anchor in {name}: {old[:100]}"
    updated = source.replace(old, new, 1)
    if target.suffix == ".py":
        ast.parse(updated, filename=str(target))
    target.write_text(updated, encoding="utf-8")
print("PASS: bounded ownership refresh, shared SQLite, passive refresh backoff, explicit FLAC MD5 rejection")
