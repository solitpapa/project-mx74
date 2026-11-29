#!/usr/bin/env python3
"""Minimal dependency-free tests of patched real path formatter AST."""
from __future__ import annotations
import ast
from dataclasses import dataclass
from pathlib import Path
import re
import sys

src=(Path(sys.argv[1])/"waves/helper/path.py").read_text()
astmod=ast.parse(src)
fns=[n for n in astmod.body if isinstance(n,ast.FunctionDef) and n.name in ("_format_artist_names","format_path_media")]
assert len(fns)==2, "Expected formatter functions missing"

@dataclass
class Artist:
    name: str
@dataclass
class AlbumInfo:
    name: str
    artists: list[Artist]
@dataclass
class Track:
    name: str
    artists: list[Artist]
    album: AlbumInfo | None = None
    artist: Artist | None = None
class Video(Track): pass
class Album: pass
class Playlist: pass
class UserPlaylist: pass
class Mix: pass

env={"Track":Track,"Video":Video,"Album":Album,"Playlist":Playlist,
     "UserPlaylist":UserPlaylist,"Mix":Mix,"re":re,
     "name_builder_artist":lambda media,delimiter=", ":delimiter.join(a.name for a in media.artists),
     "name_builder_album_artist":lambda *_a,**_kw:"Various Artists",
     "FORMAT_TEMPLATE_EXPLICIT":"__EXPLICIT__",
     "_SELF_DRESSING_TOKENS":set(),
     "sanitize_name_component":lambda value,*_a,**_kw:value,
     "_neutralize_tokens":lambda value:value,
     "_drop_empty_segments":lambda value:value}
exec(compile(ast.Module(body=fns,type_ignores=[]),"real-waves-formatter","exec"),env)
def token(name,media,*_args,**kw):
    value=env["_format_artist_names"](
      name,media,delimiter_artist=kw.get("delimiter_artist",", "),
      delimiter_album_artist=kw.get("delimiter_album_artist",", "),
      use_primary_album_artist=kw.get("use_primary_album_artist",False))
    if value is not None: return value
    if name=="track_title":return media.name
    if name=="album_title":return media.album.name
    return name
env["format_str_media"]=token
fmt=env["format_path_media"]
sg=Track("Fixture Five",[Artist("Artist Eta"),Artist("Artist Theta")],
    AlbumInfo("Album D",[Artist("Artist Eta")]))
sub=Track("Fixture Six (Artist Iota & Artist Kappa)",
    [Artist("Artist Iota"),Artist("Artist Kappa")],
    AlbumInfo("Compilation",[Artist("Various Artists")]))
mixed=Track("Track",[Artist("Various Artists"),Artist("DJ Example")],
    AlbumInfo("Compilation",[Artist("Various Artists")]))
only=Track("Track",[Artist("Various Artists")],
    AlbumInfo("Compilation",[Artist("Various Artists")]))
cases=[
 ("single track, setting ON",fmt("{artist_name} - {track_title}",sg,use_primary_album_artist=True),
  "Artist Eta, Artist Theta - Fixture Five"),
 ("single track, setting OFF",fmt("{artist_name} - {track_title}",sg,use_primary_album_artist=False),
  "Artist Eta, Artist Theta - Fixture Five"),
 ("album folder distinct from filename",fmt("{artist_name}/{album_title}/{artist_name} - {track_title}",sub,use_primary_album_artist=True),
  "Various Artists/Compilation/Artist Iota, Artist Kappa - Fixture Six (Artist Iota & Artist Kappa)"),
 ("playlist path",fmt("Playlists/My List/{artist_name} - {track_title}",sub,use_primary_album_artist=True),
  "Playlists/My List/Artist Iota, Artist Kappa - Fixture Six (Artist Iota & Artist Kappa)"),
 ("real track artist takes precedence over generic",fmt("{artist_name} - {track_title}",mixed,use_primary_album_artist=True),
  "DJ Example - Track"),
 ("generic if only generic exists",fmt("{artist_name} - {track_title}",only,use_primary_album_artist=True),
  "Various Artists - Track"),
 ("user delimiter",fmt("{artist_name} - {track_title}",sg,delimiter_artist=" & ",use_primary_album_artist=True),
  "Artist Eta & Artist Theta - Fixture Five")]
for label,actual,expected in cases:
    assert actual==expected,(label,actual,expected)
    print("PASS:",label)
print("PASS: 7 naming cases")
