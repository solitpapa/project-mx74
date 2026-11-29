"""Build 8: destination-only skip policy and file-backed completion."""
import ast
from pathlib import Path
import sys
root=Path(sys.argv[1])
assert 'version = "0.2.9"' in (root / "pyproject.toml").read_text()
CHANGES=[
  [
    "waves/waves_ui/backend.py",
    "    def _claim_verdict(self, media, file_template: str | None = None) -> str | None:",
    "    @staticmethod\n    def _custom_file_present(path) -> bool:\n        try:\n            p = pathlib.Path(path)\n            return p.is_file() and p.stat().st_size > 0\n        except (OSError, TypeError, ValueError):\n            return False\n\n    def _custom_destination_claim(self, media, file_template, placement=None):\n        \"\"\"A download may be skipped only at the engine-resolved destination.\n        No global ownership or tag-based library match can authorize a skip.\n        Reuse the engine's collision/identity checks and preserve the actual\n        file path for playlist export. No network access in this preflight.\"\"\"\n        if media is None or not file_template:\n            return None, {}\n        placement = placement or {}\n        try:\n            dest, _ = self._destination_path(\n                media, file_template, placement.get(\"quality_audio\"),\n                int(placement.get(\"list_position\") or 0),\n                int(placement.get(\"list_total\") or 0))\n            if not self._custom_file_present(dest):\n                return None, {}\n            found = self._existing_same_item_at(dest, media)\n            if (not found or pathlib.Path(found).parent != dest.parent\n                    or not self._custom_file_present(found)):\n                return None, {}\n        except Exception:\n            # Let the engine resolve incomplete catalog objects normally.\n            return None, {}\n        detail = {\"kind\": \"destination\", \"path\": str(found),\n                  \"pos\": int(placement.get(\"list_position\") or 0)}\n        # Ownership is advisory only, for the quality label of THIS file.\n        try:\n            lookup = getattr(self, \"_ownership_of\", None)\n            rec = lookup(str(getattr(media, \"waves_identity_id\", None) or media.id)) if lookup else None\n            if rec and os.path.abspath(str(rec.get(\"path\") or \"\")) == os.path.abspath(str(found)):\n                detail[\"tier\"] = _delivered_word(rec.get(\"quality_tier\"), rec.get(\"audio_mode\"))\n        except Exception:\n            pass\n        return \"skip\", detail\n\n    _custom_destination_only = True\n\n    def _claim_verdict(self, media, file_template: str | None = None) -> str | None:"
  ],
  [
    "waves/waves_ui/backend.py",
    "        if self._force_redownload:\n            return \"force\", {}\n        if not self._skip_existing_base:\n            return None, {}\n        verdict, rec = self._ownership_decision(media, file_template, placement)",
    "        # Explicit redownload is pinned to this job; normal and missing-only\n        # jobs can skip only a physical file at the configured destination.\n        if file_template:\n            if self._force_redownload:\n                return \"force\", {}\n            if not self._skip_existing_base:\n                return None, {}\n            return self._custom_destination_claim(media, file_template, placement)\n        # Compatibility for callers inspecting the legacy advisory verdict\n        # without a concrete destination (not a valid Download.item request).\n        if self._force_redownload:\n            return \"force\", {}\n        if not self._skip_existing_base:\n            return None, {}\n        verdict, rec = self._ownership_decision(media, file_template, placement)"
  ],
  [
    "waves/waves_ui/backend.py",
    "                event[\"owned\"] = str(detail.get(\"kind\") or \"own\")\n                if detail.get(\"tier\"):",
    "                event[\"owned\"] = str(detail.get(\"kind\") or \"own\")\n                if detail.get(\"pos\"):\n                    event[\"pos\"] = detail[\"pos\"]\n                if detail.get(\"tier\"):"
  ],
  [
    "waves/waves_ui/backend.py",
    "        return True, \"\"\n\n    def _note_list_size",
    "        return True, pathlib.Path(detail[\"path\"]) if detail and detail.get(\"path\") else \"\"\n\n    def _note_list_size"
  ],
  [
    "waves/waves_ui/backend.py",
    "        verdict, detail = self._claim_decision(media, kwargs.get(\"file_template\"), placement)\n        if verdict == \"skip\":",
    "        file_template = kwargs.get(\"file_template\") or (args[0] if args else None)\n        verdict, detail = self._claim_decision(media, file_template, placement)\n        if verdict == \"skip\":"
  ],
  [
    "waves/waves_ui/backend.py",
    "                ok, path = super().item(*args, media=media, event_stop=event_stop, **kwargs)\n            # The refusal mark",
    "                ok, path = super().item(*args, media=media, event_stop=event_stop, **kwargs)\n            if file_template and ok and not self._custom_file_present(path):\n                logger.warning(\"Destination file missing or empty after item completion\")\n                ok = False\n            # The refusal mark"
  ],
  [
    "waves/waves_ui/backend.py",
    "                ok, path = super().item(*args, media=media, event_stop=event_stop, **kwargs)\n        except Exception:",
    "                ok, path = super().item(*args, media=media, event_stop=event_stop, **kwargs)\n            if file_template and ok and not self._custom_file_present(path):\n                logger.warning(\"Destination file missing or empty after item completion\")\n                ok = False\n        except Exception:"
  ],
  [
    "waves/waves_ui/backend.py",
    "        marks: dict[str, dict] = {}\n        media_id = str(item.get(\"media_id\", \"\") or \"\")\n        if media_id in self._redownload_overrides or media_id in self._merge_plans:",
    "        marks: dict[str, dict] = {}\n        # Queue preview cannot prove the actual destination (including final\n        # codec, position and resolved naming). Do not predict a global skip.\n        if item.get(\"template\"):\n            return marks\n        media_id = str(item.get(\"media_id\", \"\") or \"\")\n        if media_id in self._redownload_overrides or media_id in self._merge_plans:"
  ],
  [
    "waves/download.py",
    "            if self.settings.data.symlink_to_track and not isinstance(media, Video):\n                path_media_track_dir: pathlib.Path",
    "            if (self.settings.data.symlink_to_track and not isinstance(media, Video)\n                    and not getattr(self, \"_custom_destination_only\", False)):\n                path_media_track_dir: pathlib.Path"
  ],
  [
    "waves/download.py",
    "        if self.settings.data.symlink_to_track and not isinstance(media, Video):\n            # Determine file extension for symlink",
    "        if (self.settings.data.symlink_to_track and not isinstance(media, Video)\n                and not (getattr(self, \"_custom_destination_only\", False) and self.skip_existing)):\n            # Determine file extension for symlink"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "                waves.registerRedownload(aid)\n                if (libraryClaimGate.card)",
    "                if (mode === \"redownload\") waves.registerRedownload(aid)\n                else waves.registerDownloadMissing(aid)\n                if (libraryClaimGate.card)"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "                           + (libraryClaimGate.isTrack\n                                ? \" Redownloading fetches it fresh and replaces the copy Waves wrote,\"\n                                : \" Redownloading fetches every track fresh and replaces the copies Waves wrote,\")\n                           + \" including a same-named file it cannot tell apart from its own.\"\n                           + \" A Dolby Atmos file is never replaced by a stereo download; that lands beside it.\")",
    "                           + \" DOWNLOAD MISSING keeps existing destination files and fetches only missing ones. REDOWNLOAD fetches every track again and may replace existing files.\"\n                           + \" A Dolby Atmos file is never replaced by a stereo download; that lands beside it.\")"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "SpecBtn { label: libraryClaimGate.isOwned ? \"REDOWNLOAD\" : \"DOWNLOAD ANYWAY\"; onClicked: libraryClaimGate.proceed() }",
    "SpecBtn { label: libraryClaimGate.isOwned ? \"DOWNLOAD MISSING\" : \"DOWNLOAD ANYWAY\"; onClicked: libraryClaimGate.proceed(\"missing\") }\n                    SpecBtn { visible: libraryClaimGate.isOwned; label: libraryClaimGate.confirmRedownload ? \"CONFIRM REDOWNLOAD\" : \"REDOWNLOAD\"; onClicked: {\n                        if (libraryClaimGate.confirmRedownload) libraryClaimGate.proceed(\"redownload\")\n                        else libraryClaimGate.confirmRedownload = true\n                    } }"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    ": (td.status === \"skipped\" || td.status === \"owned\") ? \"IN LIBRARY\"",
    ": (td.status === \"skipped\" || td.status === \"owned\") ? (td.owned === \"destination\" ? \"ON DISK\" : \"IN LIBRARY\")"
  ],
  [
    "waves/waves_ui/qml/SettingsPage.qml",
    "help: \"Discographies, albums and playlists leave out the copies the scan matched.\"",
    "help: \"Custom downloads check the destination only; library matches are informational.\""
  ],
  [
    "waves/waves_ui/backend.py",
    "        self._redownload_overrides: set[str] = set()",
    "        self._redownload_overrides: set[str] = set()\n        self._custom_next_download_mode: dict[str, str] = {}"
  ],
  [
    "waves/waves_ui/backend.py",
    "        self._queue_seq += 1\n        qid = self._queue_seq\n        row = {",
    "        mode = getattr(self, \"_custom_next_download_mode\", {}).pop(str(media_id), \"\")\n        self._queue_seq += 1\n        qid = self._queue_seq\n        row = {"
  ],
  [
    "waves/waves_ui/backend.py",
    "            \"askSkipExisting\": self._skip_existing_on(),",
    "            \"askSkipExisting\": True if mode == \"missing\" else False if mode == \"redownload\" else self._skip_existing_on(),\n            \"askCustomMode\": mode,"
  ],
  [
    "waves/waves_ui/backend.py",
    "            force_redownload=media_id in self._redownload_overrides,",
    "            force_redownload=(self._queue_item(qid) or {}).get(\"askCustomMode\") == \"redownload\","
  ],
  [
    "waves/waves_ui/backend.py",
    "        mid = str(media_id)\n        self._redownload_overrides.add(mid)\n        self._library_claim_overrides.add(mid)",
    "        mid = str(media_id)\n        if not hasattr(self, \"_custom_next_download_mode\"):\n            self._custom_next_download_mode = {}\n        self._custom_next_download_mode[mid] = \"redownload\"\n\n    @Slot(str)\n    def registerDownloadMissing(self, media_id: str) -> None:\n        if not hasattr(self, \"_custom_next_download_mode\"):\n            self._custom_next_download_mode = {}\n        self._custom_next_download_mode[str(media_id)] = \"missing\""
  ],
  [
    "waves/waves_ui/backend.py",
    "            if dup:\n                # Acknowledge the click",
    "            if dup:\n                getattr(self, \"_custom_next_download_mode\", {}).pop(str(media_id), None)\n                # Acknowledge the click"
  ],
  [
    "waves/waves_ui/backend.py",
    "        plan = self._merge_plans.get(item[\"media_id\"]) if item[\"type\"] == \"album\" else None\n        self._download(",
    "        plan = self._merge_plans.get(item[\"media_id\"]) if item[\"type\"] == \"album\" else None\n        mode = item.get(\"askCustomMode\")\n        if mode == \"redownload\":\n            self.registerRedownload(item[\"media_id\"])\n        elif mode == \"missing\" or item.get(\"askSkipExisting\") is True:\n            self.registerDownloadMissing(item[\"media_id\"])\n        self._download("
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "        function proceed() {\n            var aid = libraryClaimGate.albumId",
    "        property bool confirmRedownload: false\n        onShownChanged: if (!shown) confirmRedownload = false\n        function proceed(mode) {\n            var aid = libraryClaimGate.albumId"
  ],
  [
    "waves/waves_ui/qml/Main.qml",
    "            anchors.centerIn: parent; width: 480\n            implicitHeight: lcgCol.implicitHeight + 40",
    "            anchors.centerIn: parent; width: libraryClaimGate.isOwned ? 640 : 480\n            implicitHeight: lcgCol.implicitHeight + 40"
  ]
]
for name, old, new in CHANGES:
    target=root/name
    source=target.read_text(encoding="utf-8")
    assert source.count(old)==1, f"Unexpected source anchor in {name}: {old[:100]}"
    updated=source.replace(old,new,1)
    if target.suffix==".py":
        ast.parse(updated,filename=str(target))
    target.write_text(updated,encoding="utf-8")
print("PASS: destination-only skips, physical file completion, truthful queue preview")
