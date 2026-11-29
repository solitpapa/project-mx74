"""Local, account-bound checkpoint for ordinary interrupted playlist jobs.

No tokens, audio, URLs, network calls, or automatic retries. The bridge
restores stopped rows and uses the upstream retry flow on explicit request.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile

MAX_ROWS = 2000
MAX_BYTES = 8 * 1024 * 1024
_FIELDS = ("media_id", "name", "template", "artist", "tracks", "quality",
           "askQuality", "askAtmos", "askLibrarySkip", "askSkipExisting")
_TEXT_FIELDS = ("media_id", "name", "template", "artist", "quality", "askQuality")


def account_key(user):
    return hashlib.sha256(str(user).encode("utf-8")).hexdigest() if user else ""


def path_key(path):
    return os.path.normpath(os.path.expanduser(os.fspath(path))) if path else ""


def eligible(row, recovered=False, forced=()):
    return (row.get("type") == "playlist" and row.get("collection") is True
            and row.get("askSkipExisting") is True and row.get("media_id")
            and row.get("media_id") not in forced
            and (row.get("status") in ("queued", "running")
                 or (recovered and row.get("status") == "cancelled")))


def clean(row):
    if not isinstance(row, dict):
        raise ValueError("invalid row")
    result = {k: row.get(k) for k in _FIELDS}
    for k in _TEXT_FIELDS:
        if not isinstance(result[k], str) or len(result[k]) > 8192:
            raise ValueError("invalid field")
    if not result["media_id"] or not result["template"] or not result["askQuality"]:
        raise ValueError("missing identity")
    if result["askSkipExisting"] is not True or type(result["askLibrarySkip"]) is not bool:
        raise ValueError("skip not enabled")
    if result["askAtmos"] is not None and type(result["askAtmos"]) is not bool:
        raise ValueError("invalid atmosphere flag")
    if type(result["tracks"]) is not int or not 0 <= result["tracks"] <= 1000000:
        raise ValueError("invalid track count")
    return result


def snapshot(user, base, rows, recovered=(), forced=()):
    owner, folder = account_key(user), path_key(base)
    if not owner or not folder:
        return None
    result, seen = [], set()
    for row in rows:
        if not eligible(row, row.get("qid") in recovered, forced):
            continue
        entry = clean(row)
        key = (entry["media_id"], entry["template"], entry["askQuality"], entry["askAtmos"])
        if key not in seen:
            seen.add(key)
            result.append(entry)
    if len(result) > MAX_ROWS:
        raise ValueError("too many recovery rows")
    return {"version": 1, "owner": owner, "folder": folder, "rows": result}


def write(path, data):
    path = Path(path)
    if data is None:
        return
    if not data["rows"]:
        path.unlink(missing_ok=True)
        return
    raw = json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("recovery checkpoint too large")
    fd, tmp = tempfile.mkstemp(prefix=".custom-recovery-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def read(path, user, base):
    path = Path(path)
    if not path.is_file():
        return []
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("recovery checkpoint too large")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("unknown checkpoint format")
    if not user or data.get("owner") != account_key(user) or data.get("folder") != path_key(base):
        return []
    rows = data.get("rows")
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("invalid recovery rows")
    return [clean(row) for row in rows]


def restored_row(entry, qid):
    row = clean(entry)
    row.update(qid=qid, type="playlist", collection=True, status="cancelled",
               reason="Recovered interrupted playlist. Retry to resume.",
               progress=0.0, art="", expected="", landed="", mix=[], mixJson="[]")
    return row
