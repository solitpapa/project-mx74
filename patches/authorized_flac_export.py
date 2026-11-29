"""Local export of authorized FLAC files. No provider API or credentials."""
from pathlib import Path
import hashlib
import os
import re
import shutil
import tempfile
import unicodedata
import subprocess

from mutagen.flac import FLAC


def component(value):
    text = unicodedata.normalize("NFC", str(value))
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "", text)
    text = text.strip().rstrip(". ")
    if not text or text in (".", ".."):
        raise ValueError("Empty or unsafe path component")
    # Keep macOS byte limits, including a reserve for collision suffixes.
    while len(text.encode("utf-8")) > 180:
        text = text[:-1]
    return text.rstrip(". ")


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verified(path, flac_tool):
    audio = FLAC(path)
    if not audio.info.total_samples or not audio.info.sample_rate:
        raise ValueError("FLAC lacks valid audio information")
    subprocess.run([str(flac_tool), "--test", "--silent", "--", str(Path(path).absolute())],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=300)
    return audio


def filename(audio):
    artists = [x.strip() for x in audio.get("artist", []) if x.strip()]
    # Keep all credited performers. Do not infer guest credits from album artist.
    actual = [x for x in artists if x.casefold() != "various artists"]
    artists = actual or artists
    title = next(iter(audio.get("title", [])), "").strip()
    if not artists or not title:
        raise ValueError("FLAC needs artist and title tags")
    return component(", ".join(artists) + " - " + title) + ".flac"


def export_file(source, base, playlist, *, flac_tool, redownload=False):
    """Copy original bytes, retaining all metadata, cover and audio resolution.

    Existing identical files are skipped unless explicit replacement requested.
    A different file is never overwritten, even in redownload mode.
    Publish using a no-clobber hard link in the destination directory.
    Only regular local files are supported; no network access is performed.
    """
    source = Path(source).resolve(strict=True)
    if not source.is_file() or source.suffix.lower() != ".flac":
        raise ValueError("Expected a local FLAC file")
    base = Path(base).resolve(strict=True)
    if not base.is_dir():
        raise ValueError("Expected a local destination directory")
    folder = base / component(playlist)
    folder.mkdir(exist_ok=True)
    if folder.is_symlink() or folder.resolve() != folder:
        raise ValueError("Unsafe destination folder")
    audio = verified(source, flac_tool)
    initial = digest(source)
    target = folder / filename(audio)
    # Hash-based suffix differentiates collisions without provider ID ambiguity.
    if target.is_symlink():
        raise ValueError("Unsafe destination file")
    if target.exists() and (not target.is_file() or digest(target) != initial):
        target = target.with_name(target.stem + " [" + initial[:16] + "].flac")
    if target.is_symlink():
        raise ValueError("Unsafe collision file")
    if target.exists():
        if not target.is_file() or digest(target) != initial:
            raise FileExistsError("Collision at alternate destination")
        if not redownload:
            return {"status": "skipped", "path": str(target), "sha256": initial}
        # Never replace an existing file in-place: explicit redownload can
        # validate the original but must not overwrite an unrelated file.
        verified(target, flac_tool)
        return {"status": "verified-existing", "path": str(target), "sha256": initial}
    fd, tmp_name = tempfile.mkstemp(prefix=".waves-", suffix=".flac", dir=folder)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        shutil.copyfile(source, tmp)
        verified(tmp, flac_tool)
        if digest(tmp) != initial:
            raise ValueError("Source changed during copy")
        os.link(tmp, target)
        return {"status": "exported", "path": str(target), "sha256": initial}
    finally:
        tmp.unlink(missing_ok=True)
