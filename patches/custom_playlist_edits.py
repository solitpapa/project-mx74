"""Explicit, single-item playlist edits and lossless catalogue metadata.
No media acquisition, no credential changes and no automatic playlist edits.
"""
import re
import unicodedata

def norm(s):
    return " ".join(unicodedata.normalize("NFKC", str(s or "")).casefold().split())

def full_title(title, version):
    title, version = str(title or "").strip(), str(version or "").strip()
    if not version or not title:
        return title
    if norm(title) == norm(version) or any(norm(title).endswith(norm(x)) for x in
            ("(" + version + ")", "[" + version + "]", " - " + version, " – " + version, " — " + version)):
        return title
    return title + " (" + version + ")"

def metadata(media):
    title = str(getattr(media, "full_name", "") or getattr(media, "title", "") or getattr(media, "name", "") or "")
    version = getattr(media, "version", "")
    version = version.strip() if isinstance(version, str) else ""
    if not version:
        suffix = re.search(r"\(([^()]*)\)$|\[([^\[\]]*)\]$|\s+[-–—]\s+(.+)$", title)
        if suffix:
            v = next(x for x in suffix.groups() if x is not None)
            if re.search(r"\b(mix|remix|edit|version|live|acoustic|instrumental|remaster(?:ed)?|dub|radio|extended|vocal)\b", v, re.I):
                version = v
    return {"title": full_title(title, version), "version": version}

def merge_metadata(old, fresh):
    """Do not erase a known version on a later sparse catalogue response."""
    version = str(fresh.get("version") or old.get("version") or "")
    title = str(fresh.get("title") or old.get("title") or "")
    if old.get("version") and not fresh.get("version") and old.get("title"):
        title = old["title"]
    return {"title": full_title(title, version), "version": version}

def snapshot(playlist, check, *, limit=25000):
    """Keep actual item positions, including videos; reject incomplete scans.
    The API updates its ETag on every items() call. A changed ETag aborts.
    """
    initial = getattr(playlist, "_etag", None)
    if not initial:
        raise ValueError("Playlist revision is unavailable")
    total = int(playlist.num_tracks) + int(playlist.num_videos)
    if total < 0 or total > limit:
        raise ValueError("Playlist size cannot be safely verified")
    ids = []
    for offset in range(0, total, 100):
        check()
        page = playlist.items(offset=offset, limit=min(100, total-offset))
        if getattr(playlist, "_etag", None) != initial or len(page) != min(100, total-offset):
            raise ValueError("Playlist changed or returned an incomplete page")
        ids.extend(str(getattr(x, "id", "") or "") for x in page)
    if any(not x.isdigit() for x in ids):
        raise ValueError("Playlist contains an unidentified entry")
    return ids

def edit_playlist(session, account, playlist_id, source_id, candidate_id, action, check, editable_type):
    """One explicit action. Verify owner, complete membership, revision and outcome.
    No retry of a write on timeout; no deletion by ID (which could delete duplicates).
    """
    check()
    playlist = session.playlist(playlist_id)
    if (not isinstance(playlist, editable_type) or
            str(getattr(getattr(playlist, "creator", None), "id", "")) != str(account) or
            str(playlist.id) != str(playlist_id)):
        return False, "Playlist is not owned by the signed-in account."
    before = snapshot(playlist, check)
    if action == "add":
        if candidate_id in before:
            return True, "Already in playlist."
        if source_id not in before:
            return False, "Original no longer present; refresh the playlist."
        check()
        playlist.add([candidate_id], allow_duplicates=False)
    elif action == "remove":
        if source_id not in before:
            return True, "Original already absent."
        if before.count(source_id) != 1:
            return False, "Duplicate original occurrences; remove the desired occurrence in TIDAL."
        index = before.index(source_id)
        check()
        if not playlist.remove_by_index(index):
            return False, "TIDAL did not confirm removal; refresh before retrying."
    else:
        return False, "Unknown action."
    check()
    fresh = session.playlist(playlist_id)
    after = snapshot(fresh, check)
    if action == "add":
        if after.count(candidate_id) == 1 and after.count(source_id) == before.count(source_id):
            return True, "Added to playlist (verified)."
    elif after.count(source_id) == 0:
        return True, "Removed from playlist (verified)."
    return False, "Playlist changed; result not verified. Refresh before retrying."
