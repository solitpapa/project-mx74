"""Build 5: break the ledger animation binding cycle and bound GUI notifications.
Pinned to Waves 0.2.9; fails closed on every unexpected source anchor.
"""
import ast
from pathlib import Path
import sys

root = Path(sys.argv[1])
assert 'version = "0.2.9"' in (root / "pyproject.toml").read_text()
CHANGES = [
  [
    "waves/waves_ui/qml/Main.qml",
    "                    readonly property bool ledgerHolding: qexp || peeking || !!(qBody.item && qBody.item.ledgerAnimating)",
    "                    // Keep the closing content for the 220 ms height animation,\n                    // but never derive this state from that animation's running\n                    // flag: its target height itself depends on ledgerHolding.\n                    readonly property bool ledgerRequested: qexp || peeking\n                    property bool ledgerHolding: false\n                    function syncLedgerHolding() {\n                        if (!ledgerHoldTimer) return\n                        if (ledgerRequested) {\n                            ledgerHoldTimer.stop()\n                            ledgerHolding = true\n                        } else if (ledgerHolding) {\n                            ledgerHoldTimer.restart()\n                        }\n                    }\n                    onLedgerRequestedChanged: syncLedgerHolding()\n                    Component.onCompleted: syncLedgerHolding()\n                    Timer {\n                        id: ledgerHoldTimer\n                        interval: 240\n                        repeat: false\n                        onTriggered: if (!qrow.ledgerRequested) qrow.ledgerHolding = false\n                    }"
  ],
  [
    "waves/waves_ui/backend.py",
    "    _OWN_CACHE_MAX = 4000",
    "    # A 25k-50k collection cannot settle if its first answers are evicted\n    # before the last answers arrive. Still bounded; no persistent DB changes.\n    _OWN_CACHE_MAX = 65536"
  ],
  [
    "waves/waves_ui/backend.py",
    "        \"\"\"GUI thread: emit everything announced since the last flush as one\n        batch. armed is cleared under the same lock the list is taken under,\n        so an answer landing right after re-arms rather than being lost.\"\"\"\n        with self._own_lock:\n            ids = self._own_announce\n            self._own_announce = []\n            self._own_announce_armed = False\n        if ids:\n            self.ownershipChangedBatch.emit(\",\" + \",\".join(ids) + \",\")",
    "        \"\"\"GUI thread: bound each QML notification and yield between batches.\n        Keep the armed flag while a backlog remains; the same lock makes a\n        producer racing with the last batch re-arm without losing an ID.\"\"\"\n        with self._own_lock:\n            ids = self._own_announce[:512]\n            del self._own_announce[:len(ids)]\n            more = bool(self._own_announce)\n            self._own_announce_armed = more\n        try:\n            if ids:\n                self.ownershipChangedBatch.emit(\",\" + \",\".join(ids) + \",\")\n        finally:\n            if more:\n                self._own_announce_timer.start()"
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
print("PASS: independent closing latch, bounded ownership notifications, collection-sized bounded cache")
