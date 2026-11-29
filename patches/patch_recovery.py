"""Integrate conservative local recovery without changing original QML."""
from pathlib import Path
import ast
import sys

METHODS = "    @Slot()\n    def _custom_recovery_on_login(self) -> None:\n        # Explicit sign-out disables this session's journal; queue rows left\n        # in memory by upstream logout must never be written as another user.\n        if (not self._logged_in or self._custom_recovery_context is not None\n                or self._custom_recovery_frozen):\n            return\n        try:\n            user = self._cache_user_id()\n            base = _custom_recovery.path_key(self.settings.data.download_base_path)\n            if not user or not base:\n                return\n            entries = _custom_recovery.read(self._custom_recovery_path, user, base)\n            if self._queue or (entries and not self.settings.data.skip_existing):\n                return\n            self._custom_recovery_context = (user, base)\n            with self._queue_lock:\n                for entry in entries:\n                    self._queue_seq += 1\n                    qid = self._queue_seq\n                    row = _custom_recovery.restored_row(entry, qid)\n                    self._queue.append(row)\n                    self._queue_index[qid] = row\n                    self._qdirty_added.append(qid)\n                    self._custom_recovered_qids.add(qid)\n            if entries:\n                self._emit_queue()\n        except Exception:\n            logger.warning(\"Custom playlist recovery could not be loaded\", exc_info=True)\n\n    def _custom_recovery_checkpoint(self) -> None:\n        if (not getattr(self, \"_custom_recovery_context\", None)\n                or self._custom_recovery_frozen or not self._logged_in\n                or getattr(self, \"_factory_reset\", False)):\n            return\n        try:\n            user, base = self._custom_recovery_context\n            if (user != self._cache_user_id()\n                    or base != _custom_recovery.path_key(self.settings.data.download_base_path)):\n                return\n            forced = set(self._redownload_overrides) | set(self._library_claim_overrides)\n            with self._queue_lock:\n                data = _custom_recovery.snapshot(user, base, self._queue,\n                                                  self._custom_recovered_qids, forced)\n                self._custom_recovered_qids.intersection_update(self._queue_index)\n            # Progress ticks are not checkpointed; only a changed job list\n            # writes a small atomic file. No network or library scan here.\n            if data != self._custom_recovery_last:\n                _custom_recovery.write(self._custom_recovery_path, data)\n                self._custom_recovery_last = data\n        except Exception:\n            logger.warning(\"Custom playlist checkpoint could not be saved\", exc_info=True)\n\n    def _custom_recovery_disable(self) -> None:\n        if not hasattr(self, \"_custom_recovery_path\"):\n            return\n        self._custom_recovery_frozen = True\n        with contextlib.suppress(OSError):\n            pathlib.Path(self._custom_recovery_path).unlink(missing_ok=True)\n\n    def _custom_recovery_can_retry(self, item) -> bool:\n        if item.get(\"qid\") not in getattr(self, \"_custom_recovered_qids\", ()):\n            return True\n        context = self._custom_recovery_context\n        if (not self._custom_recovery_frozen and self._logged_in and context\n                and context == (self._cache_user_id(),\n                                _custom_recovery.path_key(self.settings.data.download_base_path))\n                and self.settings.data.skip_existing\n                and item.get(\"media_id\") not in self._redownload_overrides\n                and item.get(\"media_id\") not in self._library_claim_overrides):\n            return True\n        self._set_status(\"Recovered playlist: sign in to the same account, select the original folder and enable Skip existing.\")\n        return False\n\n"

root = Path(sys.argv[1])
assert 'version = "0.2.9"' in (root / "pyproject.toml").read_text()
p = root / "waves/waves_ui/backend.py"
s = p.read_text(encoding="utf-8")


def replace(old, new):
    global s
    assert s.count(old) == 1, f"Unexpected upstream anchor: {old[:100]}"
    s = s.replace(old, new, 1)


replace("from PySide6 import QtCore, QtGui\n",
        "from PySide6 import QtCore, QtGui\nfrom waves import custom_recovery as _custom_recovery\n")
replace('    "settings.json",\n', '    "settings.json",\n    "custom_playlist_recovery.json",\n')
anchor = "        self._queueFlushRequested.connect(self._flush_queue_changes, QtCore.Qt.ConnectionType.QueuedConnection)\n"
replace(anchor, anchor + '''        self._custom_recovery_path = os.path.join(os.path.dirname(self.settings.file_path), "custom_playlist_recovery.json")
        self._custom_recovery_context = None
        self._custom_recovery_last = None
        self._custom_recovery_frozen = False
        self._custom_recovered_qids = set()
        self.loggedInChanged.connect(self._custom_recovery_on_login, QtCore.Qt.ConnectionType.QueuedConnection)
''')
replace("    def _enqueue_albums(self, gen: int, keys) -> None:\n",
        METHODS + "    def _enqueue_albums(self, gen: int, keys) -> None:\n")
replace("        if removed:\n            self._prune_job_tracks(removed)  # registries follow their queue rows out\n",
        '''        if full or added or changed or removed:
            checkpoint = getattr(self, "_custom_recovery_checkpoint", None)
            if checkpoint is not None:
                checkpoint()
        if removed:
            self._prune_job_tracks(removed)  # registries follow their queue rows out
''')
replace("    def logout(self) -> None:\n",
        '''    def logout(self) -> None:
        WavesBridge._custom_recovery_disable(self)
''')
replace("        self._factory_reset = True\n", '''        self._factory_reset = True
        WavesBridge._custom_recovery_disable(self)
''')
replace("        # Before any of that: the freeze watchdog.",
        '''        checkpoint = getattr(self, "_custom_recovery_checkpoint", None)
        if checkpoint is not None:
            checkpoint()
            self._custom_recovery_frozen = True
        # Before any of that: the freeze watchdog.''')
replace('        if item is None or item["status"] not in _RETRYABLE:\n            return\n',
        '''        if item is None or item["status"] not in _RETRYABLE:
            return
        if not WavesBridge._custom_recovery_can_retry(self, item):
            return
''')
replace("        for item in items:\n            try:\n                obj = self._row_object(item)\n",
        '''        for item in items:
            if not WavesBridge._custom_recovery_can_retry(self, item):
                skipped += 1
                continue
            try:
                obj = self._row_object(item)
''')
ast.parse(s)
module = root / "waves/custom_recovery.py"
assert not module.exists()
source = (Path(__file__).parent / "custom_recovery.py").read_text(encoding="utf-8")
ast.parse(source)
module.write_text(source, encoding="utf-8")
p.write_text(s, encoding="utf-8")
print("PASS: local stopped playlist recovery, no automatic requests")
