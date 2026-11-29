#!/usr/bin/env python3
"""Fail closed when macOS cannot authenticate a downloaded FFmpeg binary."""
from pathlib import Path
import ast
import sys

p = Path(sys.argv[1]) / "waves/waves_ui/ffmpeg_manager.py"
s = p.read_text()
a = "    def _macos_verify(self, path: Path) -> None:"
b = "\n\ndef _safe_target()"
assert s.count(a) == s.count(b) == 1
start = s.index(a)
end = s.index(b, start)
replacement = '''    def _macos_verify(self, path: Path) -> None:
        """Require both signature integrity and Gatekeeper assessment."""
        p = str(path)
        for command in (
            ["/usr/bin/codesign", "--verify", "--deep", "--strict", p],
            ["/usr/sbin/spctl", "--assess", "--type", "execute", p],
        ):
            result = subprocess.run(command, capture_output=True, check=False, timeout=30)
            if result.returncode != 0:
                raise ValueError("FFmpeg installation refused: platform signature assessment failed")
'''
updated = s[:start] + replacement + s[end:]
ast.parse(updated)
p.write_text(updated)
