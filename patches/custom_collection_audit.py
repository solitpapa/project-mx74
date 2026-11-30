"""Per-position local playlist reconciliation; no catalogue or download calls."""
from collections import Counter, defaultdict
from pathlib import Path
import csv
import os
import stat
import tempfile

from waves.custom_playlist_edits import metadata

def reconcile(items, results, aliases, read_id, *, catalogue_total=None):
    """Keep ordered positions rather than collapsing a playlist to unique IDs.
    A result is (ok, path), independently of the progress bar and ID registry.
    Stat and identify each distinct returned path once, on a worker.
    """
    inspected = {}
    groups = defaultdict(list)
    rows = []
    ids = []
    for i, media in enumerate(items, 1):
        sid = str(getattr(media, "id", "") or "")
        if sid:
            ids.append(sid)
        artist = ", ".join(dict.fromkeys(str(a.name) for a in
            (getattr(media, "artists", None) or []) if getattr(a, "name", None)))
        if not artist:
            artist = str(getattr(getattr(media, "artist", None), "name", "") or "")
        ok, raw = results.get(i, (False, ""))
        path = str(Path(raw).absolute()) if ok and raw else ""
        expected_alias = str(aliases.get(sid, {}).get("candidate", {}).get("id", "") or "")
        row = dict(position=i, id=sid, artist=artist, **metadata(media),
                   album=str(getattr(getattr(media, "album", None), "name", "") or ""),
                   path=path, file_id="", replacement_id=expected_alias,
                   status="NO_FILE", note="")
        if path:
            if path not in inspected:
                try:
                    info = os.stat(path)
                    present = stat.S_ISREG(info.st_mode) and info.st_size > 0
                    try:
                        actual = str(read_id(Path(path)) or "") if present else ""
                    except Exception:
                        actual = ""
                    inspected[path] = (present, actual)
                except OSError:
                    inspected[path] = (False, "")
            present, actual = inspected[path]
            row["file_id"] = actual
            if not present:
                row["status"] = "MISSING_ON_DISK"
            else:
                groups[path].append(row)
                if actual and actual == sid:
                    row["status"] = "VERIFIED"
                elif actual and expected_alias and actual == expected_alias:
                    row["status"] = "VERIFIED_REPLACEMENT"
                elif not actual:
                    row["status"] = "IDENTITY_UNVERIFIED"
                else:
                    row["status"] = "WRONG_FILE_ID"
        rows.append(row)
    for group in groups.values():
        if len(group) < 2:
            continue
        label = ("SAME_ID_REPEATED" if len({r["id"] for r in group}) == 1
                 else "DIFFERENT_IDS_SHARE_FILE")
        for r in group:
            r["note"] = label
    counts = Counter(r["status"] for r in rows)
    unique_ids = len(set(ids))
    total = max(0, int(catalogue_total)) if catalogue_total is not None else len(rows)
    summary = {
        "catalogue_positions": total,
        "enumerated_positions": len(rows),
        "processed_positions": len(results),
        "unique_ids": unique_ids,
        "duplicate_id_positions": len(ids)-unique_ids,
        "files": len(groups),
        "covered_positions": counts["VERIFIED"] + counts["VERIFIED_REPLACEMENT"],
        "missing_positions": counts["NO_FILE"] + counts["MISSING_ON_DISK"] + counts["WRONG_FILE_ID"],
        "unverified_positions": counts["IDENTITY_UNVERIFIED"],
        "shared_path_positions": sum(len(g)-1 for g in groups.values()),
        "shared_different_id_positions": sum(len(g)-1 for g in groups.values() if len({r["id"] for r in g}) > 1),
        "catalogue_difference": total-len(rows),
    }
    return summary, rows

def summary_text(s):
    return (f'{s["processed_positions"]}/{s["catalogue_positions"]} positions processed'
            f' · {s["files"]} files on disk'
            f' · {s["missing_positions"]} missing'
            f' · {s["unverified_positions"]} unverified'
            + (f' · {s["duplicate_id_positions"]} repeated IDs' if s["duplicate_id_positions"] else "")
            + (f' · {s["shared_different_id_positions"]} shared-file positions' if s["shared_different_id_positions"] else "")
            + (f' · catalogue/list difference {s["catalogue_difference"]:+d}' if s["catalogue_difference"] else ""))

def write_report(folder, summary, rows):
    """One local CSV per completed audit, protected against formula injection."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(prefix="playlist-verification-", suffix=".csv", dir=folder)
    columns = ("position", "id", "artist", "title", "version", "album", "status",
               "path", "file_id", "replacement_id", "note")
    def cell(x):
        s = str(x or "")
        return "'" + s if s.startswith(("=", "+", "-", "@", "\t", "\r")) else s
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(columns)
            writer.writerows([cell(row.get(k)) for k in columns] for row in rows)
            writer.writerow([])
            writer.writerow(["SUMMARY", "VALUE"])
            writer.writerows((key, value) for key, value in summary.items())
        return filename
    except Exception:
        Path(filename).unlink(missing_ok=True)
        raise
