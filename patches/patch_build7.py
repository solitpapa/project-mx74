"""Build 7: incremental queue aggregation and conservative DASH timeline normalization."""
import ast
from pathlib import Path
import sys
root = Path(sys.argv[1])
assert 'version = "0.2.9"' in (root / "pyproject.toml").read_text()
CHANGES = [
  [
    "waves/waves_ui/backend.py",
    "def _delivered_rollup(reg: dict) -> tuple[str, list[dict]]:",
    "class _CustomTrackRollup:\n    \"\"\"GUI-only incremental state, keyed by registry identity; no extra I/O.\"\"\"\n    def __init__(self, reg):\n        self.reg = reg\n        self.finish = 0.0\n        self.tiers = Counter()\n        self.running = set()\n        self.consumed = 0\n        for tid, row in reg.items():\n            self.apply(tid, None, row)\n\n    @staticmethod\n    def contribution(row):\n        if row is None:\n            return 0.0, \"\", False, False\n        status = row.get(\"status\")\n        running = status == \"running\"\n        finish = (max(0.0, min(100.0, float(row.get(\"fpct\") or 0.0))) / 100.0\n                  if running else float(status not in (\"pending\", \"queued\")))\n        return finish, str(row.get(\"quality\") or \"\"), running, status in (\n            \"done\", \"failed\", \"cancelled\", \"unavailable\", \"skipped\")\n\n    def apply(self, tid, old, new):\n        a, x, _, c = self.contribution(old)\n        b, y, running, d = self.contribution(new)\n        self.finish += b - a\n        self.consumed += int(d) - int(c)\n        if x != y:\n            if x:\n                self.tiers[x] -= 1\n                if not self.tiers[x]:\n                    del self.tiers[x]\n            if y:\n                self.tiers[y] += 1\n        if running:\n            self.running.add(tid)\n        else:\n            self.running.discard(tid)\n\n    def delivered(self):\n        if not self.tiers:\n            return \"\", []\n        if len(self.tiers) == 1:\n            return next(iter(self.tiers)), []\n        order = sorted(self.tiers, key=lambda t: (_TIER_RANK.get(t, 9), t))\n        return \"\", [{\"q\": t, \"n\": self.tiers[t]} for t in order]\n\n\ndef _custom_track_rollup(bridge, qid, reg):\n    states = getattr(bridge, \"_custom_track_rollups\", None)\n    if states is None:\n        return None  # partial bridges used in upstream tests\n    state = states.get(qid)\n    if state is None or state.reg is not reg:\n        state = states[qid] = _CustomTrackRollup(reg)\n    return state\n\n\ndef _delivered_rollup(reg: dict) -> tuple[str, list[dict]]:"
  ],
  [
    "waves/waves_ui/backend.py",
    "        self._job_tracks: dict[int, dict[str, dict]] = {}",
    "        self._job_tracks: dict[int, dict[str, dict]] = {}\n        self._custom_track_rollups = {}"
  ],
  [
    "waves/waves_ui/backend.py",
    "        total = 0.0\n        for row in reg.values():\n            status = row.get(\"status\")\n            if status == \"running\":\n                total += max(0.0, min(100.0, float(row.get(\"fpct\") or 0.0))) / 100.0\n            elif status not in (\"pending\", \"queued\"):\n                total += 1.0\n        frac = round(total / len(reg), 4)",
    "        state = _custom_track_rollup(self, qid, reg)\n        if state is None:\n            total = sum(_CustomTrackRollup.contribution(row)[0] for row in reg.values())\n        else:\n            total = state.finish\n        frac = round(max(0.0, min(1.0, total / len(reg))), 4)"
  ],
  [
    "waves/waves_ui/backend.py",
    "        row = reg.get(ev[\"id\"])\n        was_missing",
    "        row = reg.get(ev[\"id\"])\n        state = _custom_track_rollup(self, qid, reg)\n        previous = dict(row) if state is not None and row is not None else None\n        was_missing"
  ],
  [
    "waves/waves_ui/backend.py",
    "        if getattr(self, \"queueItemFinish\", None) is not None:\n            self._roll_up_finish(qid, reg)\n        # What the track was DELIVERED",
    "        # What the track was DELIVERED"
  ],
  [
    "waves/waves_ui/backend.py",
    "        elif delivered:\n            row[\"quality\"] = _tier_word(delivered)\n        # Roll the registry",
    "        elif delivered:\n            row[\"quality\"] = _tier_word(delivered)\n        if state is not None:\n            state.apply(ev[\"id\"], previous, row)\n        if getattr(self, \"queueItemFinish\", None) is not None:\n            self._roll_up_finish(qid, reg)\n        # Roll the registry"
  ],
  [
    "waves/waves_ui/backend.py",
    "            landed, mix = _delivered_rollup(reg)",
    "            landed, mix = state.delivered() if state is not None else _delivered_rollup(reg)"
  ],
  [
    "waves/waves_ui/backend.py",
    "            for tid, row in reg.items():\n                if row.get(\"status\") != \"running\":",
    "            state = _custom_track_rollup(self, qid, reg)\n            active = ((tid, reg[tid]) for tid in state.running) if state is not None else reg.items()\n            for tid, row in active:\n                if row.get(\"status\") != \"running\":"
  ],
  [
    "waves/waves_ui/backend.py",
    "        consumed = sum(\n            1 for r in reg.values() if r.get(\"status\") in (\"done\", \"failed\", \"cancelled\", \"unavailable\", \"skipped\")\n        )\n        running = sum(float(r.get(\"pct\", 0.0)) for r in reg.values() if r.get(\"status\") == \"running\")",
    "        state = _custom_track_rollup(self, qid, reg)\n        if state is None:\n            consumed = sum(\n                1 for r in reg.values() if r.get(\"status\") in (\"done\", \"failed\", \"cancelled\", \"unavailable\", \"skipped\")\n            )\n            running = sum(float(r.get(\"pct\", 0.0)) for r in reg.values() if r.get(\"status\") == \"running\")\n        else:\n            consumed = state.consumed\n            running = sum(float(reg[t].get(\"pct\", 0.0)) for t in state.running)"
  ],
  [
    "waves/waves_ui/backend.py",
    "            self._job_tracks.pop(qid, None)\n            self._job_owned.pop",
    "            self._job_tracks.pop(qid, None)\n            getattr(self, \"_custom_track_rollups\", {}).pop(qid, None)\n            self._job_owned.pop"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "                if (db.collectionCheck && cid === db.mediaId) db.refreshOwned()",
    "                if (db.collectionCheck && cid === db.mediaId && !dbMembershipRefresh.running) dbMembershipRefresh.start()"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "        readonly property real pct: root.dlPct(mediaId)\n        readonly property string liveSt: root.dlSt(mediaId)",
    "        Timer { id: dbMembershipRefresh; interval: 500; onTriggered: db.refreshOwned() }\n        readonly property real pct: root.dlPct(mediaId)\n        readonly property string liveSt: root.dlSt(mediaId)"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "function onCollectionMembershipChanged(cid) { if (cid === \"\" + (bc.card.id || \"\")) bc.refreshOwned(true) }",
    "function onCollectionMembershipChanged(cid) { if (cid === \"\" + (bc.card.id || \"\") && !bcOwnCoalesce.running) bcOwnCoalesce.start() }"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "function onCollectionMembershipChanged(cid) { if (cid === \"\" + (ac.card.id || \"\")) ac.refreshOwned(true) }",
    "function onCollectionMembershipChanged(cid) { if (cid === \"\" + (ac.card.id || \"\") && !acOwnCoalesce.running) acOwnCoalesce.start() }"
  ],
  [
    "waves/waves_ui/manifest.py",
    "def overgenerated_tail_urls(stream_manifest) -> int | None:",
    "def normalize_numbered_dash_urls(stream_manifest, urls):\n    \"\"\"Only normalize a single, explicit, absolute HTTPS Number template.\n\n    All existing media URLs must exactly match the manifest sequence. Never\n    infer a URL from a previous response, change hosts, invent a token, or\n    attempt a different representation. Unsupported/ambiguous shapes remain\n    untouched. No I/O, retry, authentication or rate-limit changes.\n    \"\"\"\n    try:\n        if \"dash+xml\" not in (getattr(stream_manifest, \"manifest_mime_type\", \"\") or \"\"):\n            return urls\n        root = ET.fromstring(base64.b64decode(stream_manifest.manifest))\n        templates = [el for el in root.iter() if el.tag.split(\"}\")[-1] == \"SegmentTemplate\"]\n        if len(templates) != 1 or len(urls) < 2:\n            return urls\n        template = templates[0]\n        media = template.get(\"media\", \"\")\n        init = template.get(\"initialization\", \"\")\n        if (not media.startswith(\"https://\") or not init.startswith(\"https://\")\n                or media.count(\"$Number$\") != 1 or \"$\" in media.replace(\"$Number$\", \"\")\n                or \"$\" in init or urls[0] != init):\n            return urls\n        timelines = [el for el in template if el.tag.split(\"}\")[-1] == \"SegmentTimeline\"]\n        if len(timelines) != 1:\n            return urls\n        segments = list(timelines[0])\n        if not segments or any(el.tag.split(\"}\")[-1] != \"S\" for el in segments):\n            return urls\n        repeats = [int(el.get(\"r\") or 0) for el in segments]\n        if any(r < 0 for r in repeats) or any(int(el.get(\"d\") or 0) <= 0 for el in segments):\n            return urls\n        count = sum(r + 1 for r in repeats)\n        start = int(template.get(\"startNumber\", \"1\"))\n        if start < 0 or not 1 <= count <= 10000 or abs(len(urls) - 1 - count) > len(segments):\n            return urls\n        expected = [init] + [media.replace(\"$Number$\", str(start + i)) for i in range(count)]\n        # Even the over-generated tail must be a continuation of the same template.\n        observed = [init] + [media.replace(\"$Number$\", str(start + i)) for i in range(len(urls) - 1)]\n        if list(urls) != observed:\n            return urls\n        if expected != list(urls):\n            logger.info(\"Normalized explicit DASH timeline: %d to %d media segments\", len(urls) - 1, count)\n        return expected\n    except (ValueError, TypeError, AttributeError, ET.ParseError, OverflowError):\n        return urls\n\n\ndef overgenerated_tail_urls(stream_manifest, urls=None) -> int | None:"
  ],
  [
    "waves/waves_ui/manifest.py",
    "        count_required = 1 + sum(int(s.get(\"r\") or 0) + 1 for s in s_elements)",
    "        repeats = [int(s.get(\"r\") or 0) for s in s_elements]\n        if any(r < 0 for r in repeats):\n            return None  # open-ended repeats need duration-aware DASH parsing\n        count_required = 1 + sum(r + 1 for r in repeats)"
  ],
  [
    "waves/waves_ui/manifest.py",
    "    overgenerated = len(stream_manifest.urls) - count_required",
    "    overgenerated = len(stream_manifest.urls if urls is None else urls) - count_required"
  ],
  [
    "waves/download.py",
    "from waves.waves_ui.manifest import overgenerated_tail_urls",
    "from waves.waves_ui.manifest import normalize_numbered_dash_urls, overgenerated_tail_urls"
  ],
  [
    "waves/download.py",
    "            urls: list[str] = self._get_media_urls(media, stream_manifest)",
    "            urls: list[str] = self._get_media_urls(media, stream_manifest)\n            if stream_manifest is not None:\n                urls = normalize_numbered_dash_urls(stream_manifest, urls)"
  ],
  [
    "waves/download.py",
    "            overgenerated_tail_urls(stream_manifest) if stream_manifest else (0 if isinstance(media, Video) else None)",
    "            overgenerated_tail_urls(stream_manifest, urls) if stream_manifest else (0 if isinstance(media, Video) else None)"
  ],
  [
    "waves/download.py",
    "        # Set the correct progress output channel.\n        if self.progress_gui is None:",
    "        # Do not knowingly fetch a truncated sequence when normalization was inconclusive.\n        if n_tail_spurious is not None and n_tail_spurious < 0:\n            self.fn_logger.error(\"Incomplete DASH segment list; track not downloaded.\")\n            return False, path_file\n\n        # Set the correct progress output channel.\n        if self.progress_gui is None:"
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
print("PASS: incremental queue rollups, coalesced membership UI, strict explicit DASH segment count")
