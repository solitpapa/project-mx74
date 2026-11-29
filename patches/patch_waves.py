#!/usr/bin/env python3
"""Fail-closed, minimal naming correction for the immutable Waves v0.2.9 tag.

Only waves/helper/path.py is modified. Neither metadata, TIDAL IDs,
download history, nor download/FLAC processing is touched.
"""
from __future__ import annotations

import ast
from pathlib import Path
import sys

VERSION = 'version = "0.2.9"'


def replace_one(text: str, old: str, new: str, label: str) -> str:
    matches = text.count(old)
    if matches != 1:
        raise RuntimeError(f"ABORT {label}: expected exactly 1 match, got {matches}")
    return text.replace(old, new, 1)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python patch_waves.py /path/to/upstream-waves")
    root = Path(sys.argv[1])
    manifest = root / "pyproject.toml"
    target = root / "waves/helper/path.py"
    if not manifest.exists() or not target.exists() or VERSION not in manifest.read_text():
        raise SystemExit("ABORT: expected unmodified Waves v0.2.9 source.")
    original = target.read_text(encoding="utf-8")

    # Patch the path formatter only inside its own function.
    start = original.index("def format_path_media(")
    end = original.index("\ndef _drop_empty_segments(", start)
    formatter = original[start:end]

    formatter = replace_one(
        formatter,
        '    result = fmt_template\n',
        '''    result = fmt_template

    # The album-artist preference is for DIRECTORY components only.
    # Repeated {artist_name} placeholders may need different artist sources.
    last_directory_separator = max(fmt_template.rfind("/"), fmt_template.rfind(chr(92)))
''',
        "directory/filename boundary",
    )
    formatter = replace_one(
        formatter,
        '        template_str = match.group()\n',
        '''        template_str = match.group()
        filename_artist = (
            match.group(1) == "artist_name"
            and isinstance(media, Track | Video)
            and match.start() > last_directory_separator
        )
''',
        "token-specific artist selection",
    )
    formatter = replace_one(
        formatter,
        '            use_primary_album_artist=use_primary_album_artist,\n',
        '            use_primary_album_artist=use_primary_album_artist and not filename_artist,\n',
        "filename context flag",
    )
    formatter = replace_one(
        formatter,
        '            result = result.replace(template_str, value)\n',
        '            result = result.replace(template_str, value, 1)\n',
        "one-token substitution",
    )

    updated = original[:start] + formatter + original[end:]

    # Retain a non-generic artist if TIDAL credits it alongside Various Artists.
    start = updated.index("def _format_artist_names(")
    end = updated.index("\ndef _format_titles(", start)
    names = updated[start:end]
    names = replace_one(
        names,
        '''        # Otherwise use track artists as before
        if hasattr(media, "artists"):
            return name_builder_artist(media, delimiter=delimiter_artist)
        elif hasattr(media, "artist"):
            return media.artist.name
''',
        '''        # Use the credited track artists in filenames, preserving order.
        # Ignore generic compilation credit only if genuine credits exist.
        artists = getattr(media, "artists", None) or []
        actual = [a for a in artists
                  if getattr(a, "name", "").strip().casefold() != "various artists"]
        if actual:
            return delimiter_artist.join(a.name for a in actual)
        if artists:
            return name_builder_artist(media, delimiter=delimiter_artist)
        primary = getattr(media, "artist", None)
        if primary is not None:
            return getattr(primary, "name", "") or ""
''',
        "actual track artists / Various Artists fallback",
    )
    updated = updated[:start] + names + updated[end:]

    ast.parse(updated, filename=str(target))
    target.write_text(updated, encoding="utf-8")
    print("PASS: naming is contextual; original tag/ID/download code unchanged.")


if __name__ == "__main__":
    main()
