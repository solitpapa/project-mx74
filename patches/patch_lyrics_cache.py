"""Apply an isolated positive-result lyrics cache to pinned Waves."""
import ast
from pathlib import Path
import sys

root = Path(sys.argv[1])
assert 'version = "0.2.9"' in (root / "pyproject.toml").read_text()
lyrics = root / "waves/lyrics.py"
download = root / "waves/download.py"
s = lyrics.read_text(encoding="utf-8")
assert s.count("def fetch_lrclib_lyrics(") == 1
assert "def fetch_lrclib_lyrics_cached(" not in s
s += "\n# Custom: short-lived, bounded cache of successful synced public LRCLIB hits.\n# No account/token data, no persistent store, no speculative network traffic.\n# Plain-only and failed lookups are never cached: keep the original fallback.\nfrom collections import OrderedDict as _CustomOrderedDict\nfrom threading import Lock as _CustomLock\nfrom time import monotonic as _custom_clock\n\n_CUSTOM_CACHE_MAX = 256\n_CUSTOM_CACHE_TTL = 3600.0\n_CUSTOM_CACHE_MAX_CHARS = 32768\n_custom_cache = _CustomOrderedDict()\n_custom_cache_lock = _CustomLock()\n\n\ndef fetch_lrclib_lyrics_cached(session, artist, title, album, duration, title_bare=None):\n    key = (artist, title, album, duration, title_bare)\n    with _custom_cache_lock:\n        entry = _custom_cache.get(key)\n        if entry is not None:\n            expires, value = entry\n            if expires > _custom_clock():\n                _custom_cache.move_to_end(key)\n                return value\n            del _custom_cache[key]\n\n    # Do not hold the cache lock over network calls. A concurrent first miss\n    # can still perform the original request, but this adds no new requests.\n    synced, plain = fetch_lrclib_lyrics(session, artist, title, album, duration, title_bare)\n    if (isinstance(synced, str) and synced and isinstance(plain, str)\n            and sum(len(x) for x in (artist, title, album, title_bare or \"\", synced, plain))\n            <= _CUSTOM_CACHE_MAX_CHARS):\n        with _custom_cache_lock:\n            _custom_cache[key] = (_custom_clock() + _CUSTOM_CACHE_TTL, (synced, plain))\n            _custom_cache.move_to_end(key)\n            while len(_custom_cache) > _CUSTOM_CACHE_MAX:\n                _custom_cache.popitem(last=False)\n    return synced, plain\n"
d = download.read_text(encoding="utf-8")
old = "from waves.lyrics import fetch_lrclib_lyrics, lyrics_file_choice"
assert d.count(old) == 1
d = d.replace(old, "from waves.lyrics import fetch_lrclib_lyrics_cached as fetch_lrclib_lyrics, lyrics_file_choice", 1)
ast.parse(s)
ast.parse(d)
lyrics.write_text(s, encoding="utf-8")
download.write_text(d, encoding="utf-8")
print("PASS: bounded, positive-only lyrics cache; fallback and embedding unchanged")
