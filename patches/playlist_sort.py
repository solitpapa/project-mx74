"""Preserve playlist collection dates and explicit server-order fallback.

The v2 wrapper and its data object are distinct. A playlist's creation date,
last update, or last track added date is not its collection-added date.
"""
from datetime import datetime, timezone

def date_key(value):
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except (ValueError, OverflowError):
            return ""
    else:
        return ""
    try:
        # The API's timezone-less ISO strings are treated as UTC, consistently
        # with its UTC timestamps. Normalize offsets before lexical comparison.
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError):
        return ""

def added_date(row):
    for value in (getattr(row, "_waves_collection_added", None),
                  getattr(row, "user_date_added", None),
                  getattr(row, "date_added", None)):
        key = date_key(value)
        if key:
            return key
    return ""

def capture(row, item, rank):
    """Retain explicitly named collection dates lost by the upstream parser.
    A DATE/DESC rank is evidence of server ordering, never a made-up date.
    """
    nested = item.get("data") if isinstance(item, dict) else None
    explicit = ""
    for obj in (item, nested):
        if not isinstance(obj, dict):
            continue
        for field in ("dateAdded", "addedAt"):
            explicit = date_key(obj.get(field))
            if explicit:
                break
        if explicit:
            break
    row._waves_collection_added = explicit or added_date(row)
    row._waves_collection_rank = rank

def merge_date(original, recovered):
    """A name-pass fill may supply a missing date, but not a date-pass rank."""
    if not added_date(original):
        value = added_date(recovered)
        if value:
            original._waves_collection_added = value

def sort_playlists(items, spec):
    """Sort a copy; folders are handled by the caller.

    Known collection dates first; undated DATE-pass rows follow the server's
    relative date order (reversed for ASC). Rows rescued by a NAME-only pass
    without a date or rank stay last in both directions. Do not silently sort
    them by playlist creation date.
    """
    order, direction = spec or ("date", "desc")
    reverse = direction == "desc"
    if order == "name":
        return sorted(items, key=lambda row: str(getattr(row, "name", "") or
                      getattr(row, "title", "") or "").casefold(), reverse=reverse)
    if order != "date":
        return list(items)
    known, ranked, unknown = [], [], []
    for index, row in enumerate(items):
        date = added_date(row)
        rank = getattr(row, "_waves_collection_rank", None)
        if not isinstance(rank, int):
            rank = None
        if date:
            known.append((date, -(rank if rank is not None else index), row))
        elif rank is not None:
            ranked.append((rank, row))
        else:
            unknown.append(row)
    known.sort(key=lambda x: (x[0], x[1]), reverse=reverse)
    ranked.sort(key=lambda x: x[0], reverse=not reverse)
    return [x[2] for x in known] + [x[1] for x in ranked] + unknown
