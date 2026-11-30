#!/usr/bin/env python3
"""Preserve punctuation in artist filename tokens, not folder components."""
import ast
from pathlib import Path
import sys
root = Path(sys.argv[1])

def edit(path, old, new, n=1):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == n, (path, old[:100], s.count(old))
    s = s.replace(old, new)
    ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")

p = "waves/helper/path.py"
edit(p, "    legacy_filename_artist: bool = False,\n) -> str:",
        "    legacy_filename_artist: bool = False,\n    legacy_filename_dots: bool = False,\n) -> str:")
edit(p, '''        # Self-dressing tokens carry their own separator space''',
'''        # A credited artist's final dot is INTERNAL punctuation once the
        # track name/extension follows it. Keep universal folder sanitation
        # and final path_file_sanitize unchanged; never restore dot-only
        # segments or any rejected separator. An explicit legacy mode is
        # used only to discover positively identified files from old builds.
        if (in_filename and not legacy_filename_dots
                and placeholder in ("artist_name", "artist_name_primary", "album_artist", "album_artists")
                and value.strip(" .")):
            raw = result_fmt.rstrip()
            dots = len(raw) - len(raw.rstrip("."))
            kept = len(value) - len(value.rstrip("."))
            if dots > kept:
                value += "." * (dots - kept)
        # Self-dressing tokens carry their own separator space''')

p = "waves/download.py"
edit(p, '''    def _existing_same_item_at(self, path_media_dst: pathlib.Path, media: Track | Video) -> pathlib.Path | None:''',
'''    @staticmethod
    def _has_dotted_artist(media: Track | Video) -> bool:
        album = getattr(media, "album", None)
        credits = (list(getattr(media, "artists", None) or [])
                   + list(getattr(album, "artists", None) or [])
                   + [getattr(media, "artist", None), getattr(album, "artist", None)])
        return any(str(getattr(a, "name", "") or "").rstrip().endswith(".") for a in credits)

    def _keep_dotted_artist_legacy_file_name(
        self, chosen: pathlib.Path, media: Track | Video, *legacy: pathlib.Path
    ) -> pathlib.Path:
        # Keep existing files untouched. Do not equate an undotted name with
        # a dotted artist without a matching on-disk TIDAL identity.
        if check_file_exists(chosen, extension_ignore=False):
            return chosen
        ids = _waves_owned_ids(media)
        if not ids:
            return chosen
        for name in dict.fromkeys(path.name for path in legacy):
            if name == chosen.name:
                continue
            candidate = chosen.parent / name
            if check_file_exists(candidate, extension_ignore=False):
                found = self._existing_same_item_at(candidate, media)
                if found is not None and read_item_id(found) in ids:
                    return found
        return chosen

    def _existing_same_item_at(self, path_media_dst: pathlib.Path, media: Track | Video) -> pathlib.Path | None:''')
edit(p, '''            tidy: bool, replacement: str = "", mapping: dict[str, str] | None = None, legacy_artist: bool = False
        ) -> pathlib.Path:''',
'''            tidy: bool, replacement: str = "", mapping: dict[str, str] | None = None, legacy_artist: bool = False,
            legacy_dots: bool = False
        ) -> pathlib.Path:''')
edit(p, '''                legacy_filename_artist=legacy_artist,
            )''',
'''                legacy_filename_artist=legacy_artist,
                legacy_filename_dots=legacy_dots,
            )''', n=2)
edit(p, '''        return path_media_dst, file_extension_dummy

    def _prepare_file_paths_and_skip_logic''',
'''        if self._has_dotted_artist(media):
            path_media_dst = self._keep_dotted_artist_legacy_file_name(
                path_media_dst, media, *(build(*spelling, legacy_dots=True) for spelling in spellings)
            )
        return path_media_dst, file_extension_dummy

    def _prepare_file_paths_and_skip_logic''')
edit(p, '''        def build(pad: int, legacy_artist: bool = False) -> pathlib.Path:''',
'''        def build(pad: int, legacy_artist: bool = False, legacy_dots: bool = False) -> pathlib.Path:''')
edit(p, '''            return self._keep_album_artist_file_name(padded, media, build(pad_min, True), build(0, True))
        return padded''',
'''            padded = self._keep_album_artist_file_name(padded, media, build(pad_min, True), build(0, True))
        if self._has_dotted_artist(media):
            return self._keep_dotted_artist_legacy_file_name(
                padded, media, build(self.settings.data.album_track_num_pad_min, legacy_dots=True),
                build(0, legacy_dots=True)
            )
        return padded''')
# The pre-existing album-artist compatibility path accepts untagged files.
# For dotted credits it must use the stricter identity rule as well.
edit("waves/download.py", """            path_media_dst = self._keep_album_artist_file_name(
                path_media_dst, media, *(build(*spelling, legacy_artist=True) for spelling in spellings)
            )""", """            keep_legacy = (self._keep_dotted_artist_legacy_file_name
                           if self._has_dotted_artist(media) else self._keep_album_artist_file_name)
            path_media_dst = keep_legacy(
                path_media_dst, media, *(build(*spelling, legacy_artist=True) for spelling in spellings)
            )""")
edit("waves/download.py", """            padded = self._keep_album_artist_file_name(padded, media, build(pad_min, True), build(0, True))""",
"""            keep_legacy = (self._keep_dotted_artist_legacy_file_name
                           if self._has_dotted_artist(media) else self._keep_album_artist_file_name)
            padded = keep_legacy(padded, media, build(pad_min, True), build(0, True))""")
p = root / "tests/test_primary_album_artist_folders_only.py"
s = p.read_text(encoding="utf-8") + '''

@pytest.mark.parametrize("credits,expected", [
    (["W.E.N.A."], "W.E.N.A. - Ramen"),
    (["Artist", "W.E.N.A."], "Artist, W.E.N.A. - Ramen"),
    (["W.E.N.A.", "Artist"], "W.E.N.A., Artist - Ramen"),
    (["AC/DC."], "ACDC. - Ramen"),
    (["Artist..."], "Artist... - Ramen"),
])
def test_b20_dotted_artist_preserved_in_filename(credits, expected, tmp_path):
    track = _track(credits, credits, title="Ramen")
    assert format_path_media(_FLAT, track) == expected
    dest, ext = _make_download(tmp_path)._destination_path(track, _FLAT, None)
    assert dest.name == expected + ext
    assert dest.parent == tmp_path

def test_b20_dotted_artist_folder_keeps_existing_sanitation():
    track = _track(["W.E.N.A."], ["W.E.N.A."], title="Ramen")
    assert format_path_media("{artist_name}/{artist_name} - {track_title}", track) == "W.E.N.A/W.E.N.A. - Ramen"
    assert format_path_media(_FLAT, track, legacy_filename_dots=True) == "W.E.N.A - Ramen"

@pytest.mark.parametrize("old_id,expected", [
    ("7", "W.E.N.A - Ramen"),
    ("999", "W.E.N.A. - Ramen"),
    ("", "W.E.N.A. - Ramen"),
])
def test_b20_dotted_artist_old_file_identity(tmp_path, monkeypatch, old_id, expected):
    track = _track(["W.E.N.A."], ["W.E.N.A."], title="Ramen")
    dl = _make_download(tmp_path)
    _, ext = dl._destination_path(track, _FLAT, None)
    old = tmp_path / ("W.E.N.A - Ramen" + ext)
    old.write_bytes(b"untouched" * 8)
    monkeypatch.setattr(download_module, "read_item_id", lambda p: old_id if pathlib.Path(p) == old else "")
    assert dl._destination_path(track, _FLAT, None)[0].name == expected + ext
    assert dl._track_dir_path(track, ext).name == expected + ext
    assert old.read_bytes() == b"untouched" * 8

def test_b20_dotted_artist_prefers_existing_correct_name(tmp_path, monkeypatch):
    track = _track(["W.E.N.A."], ["W.E.N.A."], title="Ramen")
    dl = _make_download(tmp_path)
    _, ext = dl._destination_path(track, _FLAT, None)
    old = tmp_path / ("W.E.N.A - Ramen" + ext)
    new = tmp_path / ("W.E.N.A. - Ramen" + ext)
    for f in (old, new):
        f.write_bytes(b"x" * 64)
    monkeypatch.setattr(download_module, "read_item_id", lambda p: "7")
    assert dl._destination_path(track, _FLAT, None)[0] == new
    assert dl._track_dir_path(track, ext) == new
'''
ast.parse(s, filename=str(p))
p.write_text(s, encoding="utf-8")
print("PASS: preserved artist dots in file names; safe folder rules and verified historical file identity; 10 new test cases")
