import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from mutagen.flac import FLAC
from authorized_flac_export import export_file, component, digest

class LocalExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.dest = self.root / "library"
        self.dest.mkdir()
        self.flac = shutil.which("flac")
        self.ffmpeg = shutil.which("ffmpeg")
        self.assertTrue(self.flac and self.ffmpeg)
        self.source = self.fixture("a.flac", "440")

    def tearDown(self):
        self.temp.cleanup()

    def fixture(self, name, frequency):
        path = self.root / name
        subprocess.run([self.ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi",
                        "-i", "sine=frequency="+frequency+":sample_rate=96000",
                        "-t", "0.1", "-sample_fmt", "s32", str(path)], check=True)
        a = FLAC(path)
        a["artist"] = ["Various Artists", "Artist A", "Artist B"]
        a["title"] = ["Track/Title"]
        a["albumartist"] = ["Compilation"]
        a["lyrics"] = ["Synthetic test lyrics"]
        a["album"] = ["Test"]
        a.save()
        return path

    def export(self, source=None, playlist="Playlist", **kw):
        return export_file(source or self.source, self.dest, playlist, flac_tool=self.flac, **kw)

    def test_exact_bytes_tags_quality_flat_path(self):
        out = self.export()
        p = Path(out["path"])
        self.assertEqual(p.parent, (self.dest / "Playlist").resolve(strict=True))
        self.assertTrue(p.parent.samefile(self.dest / "Playlist"))
        self.assertEqual(p.name, "Artist A, Artist B - TrackTitle.flac")
        self.assertEqual(digest(p), digest(self.source))
        a = FLAC(p)
        self.assertEqual(a.info.sample_rate, 96000)
        self.assertEqual(a.info.bits_per_sample, 24)
        self.assertEqual(a["lyrics"], ["Synthetic test lyrics"])

    def test_repeat_skip_and_no_mtime_change(self):
        p = Path(self.export()["path"])
        before = p.stat().st_mtime_ns
        self.assertEqual(self.export()["status"], "skipped")
        self.assertEqual(p.stat().st_mtime_ns, before)

    def test_different_file_same_title_is_preserved(self):
        first = Path(self.export()["path"])
        second = Path(self.export(self.fixture("b.flac", "550"))["path"])
        self.assertNotEqual(first, second)
        self.assertNotEqual(digest(first), digest(second))

    def test_different_playlist_is_independent(self):
        self.export()
        self.assertEqual(self.export(playlist="Other")["status"], "exported")

    def test_explicit_redownload_does_not_overwrite_unrelated_file(self):
        first = Path(self.export()["path"])
        original = digest(first)
        self.export(self.fixture("b.flac", "550"), redownload=True)
        self.assertEqual(digest(first), original)

    def test_invalid_file_rejected(self):
        bad = self.root / "bad.flac"
        bad.write_bytes(b"not audio")
        with self.assertRaises(Exception):
            self.export(bad)
        self.assertFalse(list(self.dest.rglob("*.flac")))

    def test_symlink_folder_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.dest / "Playlist").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(list(outside.iterdir()))

    def test_unsafe_components(self):
        for bad in (".", "..", "/", "\\"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                component(bad)

    def test_no_temp_files_after_success(self):
        self.export()
        self.assertFalse(list(self.dest.rglob(".waves-*")))

if __name__ == "__main__":
    unittest.main(verbosity=2)
