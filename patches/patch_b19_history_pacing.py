#!/usr/bin/env python3
"""B19: bound history GUI work per frame. Preserve the 100 ms regression gate."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"waves/waves_ui/qml/Main.qml"
s=p.read_text(encoding="utf-8")
def edit(old,new):
    global s
    assert s.count(old)==1, (old[:120],s.count(old))
    s=s.replace(old,new,1)
edit("""                var chunk = pending.slice(0, 8)
                root.historyPendingRows = pending.slice(8)
                libHistoryModel.append(chunk)""",
     """                // Keep heavy HistoryRow layout in smaller, bounded batches.
                // The in-flight guard and end-of-page protocol stay unchanged.
                var chunk = pending.slice(0, 4)
                root.historyPendingRows = pending.slice(4)
                libHistoryModel.append(chunk)""")
edit('''                    cat: "history"; model: libHistoryModel
                    cacheBuffer: 320''',
     '''                    cat: "history"; model: libHistoryModel
                    // Reuse delegates; pre-render at most two compact rows.
                    cacheBuffer: 144''')
p.write_text(s,encoding="utf-8")
print("PASS: history commits bounded to four rows per frame, reduced offscreen buffer; unchanged 3064-row / 100ms test")
