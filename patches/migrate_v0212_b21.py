#!/usr/bin/env python3
"""Integrate the pinned complete upstream 0.2.12 delta into the verified B20 reconstruction.
Copy upstream-only files byte-for-byte; apply every changed hunk in shared files
without losing any B20 code. Fail closed on unexpected source or ambiguity."""
import ast
import os
import pathlib
import re
import subprocess
import sys
import tempfile

root=pathlib.Path(sys.argv[1]).resolve()
BASE="55211f0b277eb9bf82a163ff0d2f0a86a64f80d3"
TARGET="e6aba553fcacf06268c704ac0efe3dafaf3a67f0"
def git(*args):
    return subprocess.check_output(["git","-C",str(root),*args])
assert git("rev-parse","v0.2.11^{commit}").decode().strip()==BASE
assert git("rev-parse","v0.2.12^{commit}").decode().strip()==TARGET

def exact(s,old,new,path):
    assert s.count(old)==1,(str(path),old[:150],s.count(old))
    return s.replace(old,new,1)
def edit(path,old,new):
    p=root/path
    s=exact(p.read_text(encoding="utf-8"),old,new,path)
    if p.suffix==".py": ast.parse(s,filename=str(p))
    p.write_text(s,encoding="utf-8")

def hunks(path):
    patch=git("diff","--no-ext-diff","--no-color","--unified=3",BASE,TARGET,"--",path).decode()
    parts=re.split(r"(?m)^@@ [^\n]+@@[^\n]*\n",patch)[1:]
    assert parts,path
    return [[line for line in part.splitlines(keepends=True) if line[0:1] in (" ","+","-")] for part in parts]

def apply_shared(path):
    p=root/path
    s=p.read_text(encoding="utf-8")
    for h in hunks(path):
        old="".join(x[1:] for x in h if x[0]!="+" )
        new="".join(x[1:] for x in h if x[0]!="-" )
        if path.endswith("Main.qml"):
            # B20 already debounced membership-only events. Replace that
            # one timer with the author's single bounded coalescing path.
            old=exact(old,
              "                if (db.collectionCheck && cid === db.mediaId) db.refreshOwned()\n            }\n        }\n",
              "                if (db.collectionCheck && cid === db.mediaId && !dbMembershipRefresh.running) dbMembershipRefresh.start()\n            }\n        }\n        Timer { id: dbMembershipRefresh; interval: 500; onTriggered: db.refreshOwned() }\n",path)
            s=exact(s,old,new,path)
            continue
        if s.count(old)==1:
            s=s.replace(old,new,1)
            continue
        # A B20 change can touch the *context* around an upstream edit
        # (e.g. metadata merging after track lifecycle). Trim context
        # only; never trim an actual addition/deletion. Require a unique
        # maximal exact match, with at least two context lines retained.
        lead=next((i for i,x in enumerate(h) if x[0]!=" "),len(h))
        tail=next((i for i,x in enumerate(reversed(h)) if x[0]!=" "),len(h))
        candidates=[]
        for a in range(lead+1):
            for b in range(tail+1):
                sub=h[a:len(h)-b if b else len(h)]
                if sum(x[0]==" " for x in sub)<2: continue
                o="".join(x[1:] for x in sub if x[0]!="+")
                n="".join(x[1:] for x in sub if x[0]!="-")
                if o and s.count(o)==1: candidates.append((a+b,o,n))
        assert candidates,(path,old[:200])
        score=min(x[0] for x in candidates)
        best=[x for x in candidates if x[0]==score]
        # Distinct equally specific anchors must produce identical output.
        outputs={s.replace(o,n,1) for _,o,n in best}
        assert len(outputs)==1,(path,"ambiguous merge",old[:200])
        s=outputs.pop()
    if p.suffix==".py": ast.parse(s,filename=str(p))
    p.write_text(s,encoding="utf-8")
    print("Integrated every upstream hunk:",path)

# Preserve diagnostic-only snapshots outside the source tree on the runner.
# They are never packaged or used as a passing substitute for B21.
snapshot_dir = pathlib.Path(os.environ["RUNNER_TEMP"])/"waves-b21-qml-isolation" if os.environ.get("RUNNER_TEMP") else None
if snapshot_dir:
    snapshot_dir.mkdir(parents=True,exist_ok=True)
    (snapshot_dir/"b20-main.qml").write_bytes((root/"waves/waves_ui/qml/Main.qml").read_bytes())
    (snapshot_dir/"b20-diagnostics.py").write_bytes((root/"waves/waves_ui/diagnostics.py").read_bytes())
shared={"waves/waves_ui/backend.py","waves/waves_ui/diagnostics.py","waves/waves_ui/qml/Main.qml"}
changed=git("diff","--name-only",BASE,TARGET).decode().splitlines()
assert len(changed)==19 and shared.issubset(changed),changed
for path in changed:
    p=root/path
    if path in shared:
        apply_shared(path)
    elif path=="pyproject.toml":
        # Keep B20's audited dependency constraints, not upstream's older pins.
        edit(path,'version = "0.2.11"\n','version = "0.2.12"\n')
    else:
        assert p.read_bytes()==git("show",BASE+":"+path),(path,"not identical to pinned upstream base")
        p.write_bytes(git("show",TARGET+":"+path))
        print("Upstream unchanged locally; copied verified target blob:",path)

# Retain B20 65,536 soft cap and upstream's 60s grace. Add a hard ceiling
# (32,768 extra entries in production) so the cache cannot grow forever.
edit("waves/waves_ui/backend.py",
'''            if self._own_cache[oldest][0] > cutoff:
                break
            del self._own_cache[oldest]''',
'''            # Preserve the active working set below an absolute ceiling.
            # Stub tests may set a tiny soft cap, but production never
            # retains more than 98,304 ownership records.
            hard_cap = min(98304, max(65536, self._OWN_CACHE_MAX + 32768))
            if len(self._own_cache) <= hard_cap and self._own_cache[oldest][0] > cutoff:
                break
            del self._own_cache[oldest]''')

qml="waves/waves_ui/qml/Main.qml"
if snapshot_dir:
    (snapshot_dir/"upstream-only-main.qml").write_bytes((root/qml).read_bytes())
edit(qml,'title: "Waves Custom · Build 20"','title: "Waves Custom · Build 21"')
edit(qml,'" CUSTOM · BUILD 20"','" CUSTOM · BUILD 21"')
edit("tests/test_custom_build10.py",'Waves Custom · Build 20','Waves Custom · Build 21')
edit("tests/test_custom_build10.py",'v0.2.11 CUSTOM · BUILD 20','v0.2.12 CUSTOM · BUILD 21')
# Waves has a single search/link field, not the Qobuz multiline input.
# Download completion already leaves it intact. Also retain a TIDAL URL
# when the user explicitly reopens a blank Search view; ordinary text
# continues following upstream behavior.
edit(qml,'''        searchField.text = ""
        trackCache = ({}); resetExpandedAlbums({})''',
'''        if (searchDecoder.decoding) {
            searchDecoder.submitArmed = false
            searchDecoder.submitPending = false
            searchDecoder.finish()
        }
        if (!searchBox.isTidalUrl(searchField.text)) searchField.text = ""
        trackCache = ({}); resetExpandedAlbums({})''')
# Reuse the established history/settings confirmation-overlay pattern.
# A second eagerly constructed Qt Dialog with standardButtons was added
# in B21; remove it from startup. The independent startup tests will
# decide whether that was the cause, rather than assuming it.
edit(qml,'''    // CLEAR HISTORY on the Download history page: the list only, never a file.''',
'''    // Clear only the search link, with the same confirmation pattern
    // already used by the download-history and settings gates.
    Rectangle {
        id: customClearLinksGate
        objectName: "customClearLinksGate"
        anchors.fill: parent
        property bool pending: false
        property string linkAtOpen: ""
        visible: pending
        color: "#cc06070e"
        function ask() {
            if (searchDecoder.decoding || !searchBox.isTidalUrl(searchField.text)) return
            linkAtOpen = searchField.text
            pending = true
        }
        function dismiss() {
            pending = false
            linkAtOpen = ""
        }
        function clearConfirmed() {
            var link = linkAtOpen
            dismiss()
            // Never clear a different link that arrived while confirming.
            if (searchDecoder.decoding || searchField.text !== link || !searchBox.isTidalUrl(link)) return
            searchDecoder.submitPending = false
            searchDecoder.submitArmed = false
            searchField.clear()
        }
        MouseArea { anchors.fill: parent; onClicked: customClearLinksGate.dismiss() }
        Rectangle {
            anchors.centerIn: parent; width: 460
            implicitHeight: b21ClearLinkColumn.implicitHeight + 40
            radius: 14; color: root.surface2; border.color: root.outline
            MouseArea { anchors.fill: parent }
            ColumnLayout {
                id: b21ClearLinkColumn; anchors.centerIn: parent; width: parent.width - 40; spacing: 14
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; color: root.textHi; font.pixelSize: 18; font.bold: true; wrapMode: Text.WordWrap; text: "Clear the TIDAL link?" }
                Text {
                    textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.WordWrap
                    color: root.textLo; font.pixelSize: 13; lineHeight: 1.3
                    text: "Only the search field will be cleared. Downloads and files are not affected."
                }
                RowLayout {
                    Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 4; spacing: 12
                    SpecBtn {
                        id: customClearLinksConfirm
                        objectName: "customClearLinksConfirm"
                        primary: true; label: "CLEAR LINK"
                        onClicked: customClearLinksGate.clearConfirmed()
                    }
                    SpecBtn {
                        id: customClearLinksCancel
                        objectName: "customClearLinksCancel"
                        label: "CANCEL"
                        onClicked: customClearLinksGate.dismiss()
                    }
                }
            }
        }
    }

    // CLEAR HISTORY on the Download history page: the list only, never a file.''')
edit(qml,'''                                PasteGlyph {
                                    id: pasteGlyph''',
'''                                SpecBtn {
                                    id: customClearLinksButton
                                    objectName: "customClearLinksButton"
                                    label: "CLEAR LINKS"
                                    Layout.alignment: Qt.AlignVCenter
                                    compact: true
                                    visible: searchField && searchDecoder && !searchDecoder.decoding && searchField.text !== "" && searchBox.isTidalUrl(searchField.text)
                                    enabled: !searchDecoder.decoding
                                    onClicked: customClearLinksGate.ask()
                                }
                                PasteGlyph {
                                    id: pasteGlyph''')
# Check only newly introduced identifiers globally; existing inline QML
# components can legitimately reuse scoped identifiers. Never collide with
# a B20 root-scope id (clCol belongs to the existing close gate).
qml_text=(root/qml).read_text(encoding="utf-8")
for qid in ("customClearLinksGate","b21ClearLinkColumn","customClearLinksButton","customClearLinksConfirm","customClearLinksCancel"):
    assert len(re.findall(r"\bid\s*:\s*"+re.escape(qid)+r"\b",qml_text))==1, ("duplicate new QML id",qid)
print("PASS: new Clear links QML IDs unique")
# B21 intentionally adds exactly one modal scrim. Keep upstream's
# opacity/color checks untouched and extend the exact inventory by one.
edit("tests/test_qml_color_literals.py", "    assert len(scrims) == 20, f\"expected the 20 modal scrims, found {len(scrims)}\"", "    assert len(scrims) == 21, f\"expected the 21 modal scrims (including Clear links), found {len(scrims)}\"")
# B21: the six-row pacing met the event-loop budget but sometimes missed
# the 30s total. Keep B20's bounded eight-row batch, lower offscreen
# layout pressure, and avoid one animation tick of waiting per page.
# Preserve the 50-row page, filters, ordering and strict acceptance limits.
edit(qml, "        id: historyPageCommit\n        interval: 16\n        repeat: true\n        onTriggered: {", "        id: historyPageCommit\n        interval: 16\n        repeat: true\n        // The first bounded batch need not wait for another animation tick.\n        triggeredOnStart: true\n        onTriggered: {")
edit(qml, "                    cat: \"history\"; model: libHistoryModel\n                    // Reuse delegates; pre-render about one compact row.\n                    cacheBuffer: 72", "                    cat: \"history\"; model: libHistoryModel\n                    // Reuse delegates; keep the offscreen buffer below one row.\n                    cacheBuffer: 36")
print("PASS: eight-row history batches, immediate first tick, smaller delegate buffer; strict 3064-row / 30s / 100ms acceptance")
# B21: prevent virtualized-list pagination stalls without issuing remote
# requests, changing page size, weakening time limits or bypassing the GUI.
for old, replacement in [["        if (view.contentY - view.originY + view.height > view.contentHeight - view.height * 1.5) {\n            root.libLoadingMore = true\n            if (cat === \"history\") root.historyLoad(view.count)","        if ((cat === \"history\" && view.atYEnd) || view.contentY - view.originY + view.height > view.contentHeight - view.height * 1.5) {\n            root.libLoadingMore = true\n            if (cat === \"history\") root.historyLoad(view.count)"],["    readonly property bool historyShown: libraryOpen && libraryCategory === \"history\" && !artistOpen && !settingsOpen\n    property bool confirmHistoryClear: false","    readonly property bool historyShown: libraryOpen && libraryCategory === \"history\" && !artistOpen && !settingsOpen\n    // ListView estimates the height of virtualized rows. A jump to the end\n    // or a footer relayout may settle without another contentY signal.\n    // Recheck only the visible local history, never TIDAL; the existing\n    // near-end, in-flight and pending-commit guards keep requests single.\n    Timer {\n        id: b21HistoryTailCheck\n        interval: 100\n        repeat: true\n        running: root.historyShown\n        onTriggered: {\n            if (root.historyReady && root.libCatHasMore[\"history\"] && !root.libLoadingMore && !historyPageCommit.running && !root.historyPendingRows.length)\n                root.libMaybeLoadMore(libHistoryList, \"history\")\n        }\n    }\n    property bool confirmHistoryClear: false"],["                    id: libHistoryList\n                    objectName: \"libHistoryList\"\n                    cat: \"history\"; model: libHistoryModel","                    id: libHistoryList\n                    objectName: \"libHistoryList\"\n                    cat: \"history\"; model: libHistoryModel\n                    onAtYEndChanged: if (atYEnd && root.historyShown) root.libMaybeLoadMore(libHistoryList, \"history\")\n                    onMovementEnded: if (root.historyShown) root.libMaybeLoadMore(libHistoryList, \"history\")"]]:
    edit(qml,old,replacement)
print("PASS: visible-history tail recheck and end-of-list signals; existing in-flight guards retained")
# Preserve the original real-scroll scenario and every acceptance limit;
# print exact state if it stalls so a future failure is actionable.
edit("tests/test_download_history_scenario.py", "            check(False, f\"history pagination made no progress from {before} rows within 1.5s\")", "            print(\"history pagination diagnostic:\", \"count\", q(\"libHistoryList.count\"), \"atYEnd\", q(\"libHistoryList.atYEnd\"), \"contentY\", q(\"libHistoryList.contentY\"), \"originY\", q(\"libHistoryList.originY\"), \"contentHeight\", q(\"libHistoryList.contentHeight\"), \"height\", q(\"libHistoryList.height\"), \"loading\", q(\"libLoadingMore\"), \"commit\", q(\"historyPageCommit.running\"), \"pending\", q(\"historyPendingRows.length\"), flush=True)\n            check(False, f\"history pagination made no progress from {before} rows within 1.5s\")")
# Report actual total duration and pagination state in every targeted run.
# No behavioral assertion or time limit is changed.
for old, replacement in [["    deadline = time.monotonic() + 30","    pagination_started = time.monotonic()\n    deadline = pagination_started + 30"],["    ids = q(\"Array.from({length: libHistoryModel.count}, function(_, i) { return libHistoryModel.get(i).id })\")","    print(f\"history pagination duration: {time.monotonic()-pagination_started:.2f}s, {q('libHistoryModel.count')} of {total} rows\", flush=True)\n    ids = q(\"Array.from({length: libHistoryModel.count}, function(_, i) { return libHistoryModel.get(i).id })\")"],["(\"FAIL:\", \"long history\", \"checks failed\")","(\"FAIL:\", \"long history\", \"checks failed\", \"history pagination duration:\", \"history pagination diagnostic:\")"],["if line.startswith(\"long history\")))","if line.startswith((\"long history\", \"history pagination duration:\", \"history pagination diagnostic:\"))))"]]:
    edit("tests/test_download_history_scenario.py",old,replacement)
# Extend the established paste scenario: same real QML, modal cancellation
# and approval; no live account and no queue/file mutation.
edit("tests/test_search_paste_autosearch.py",
'''    url_searched = bool(q("_searchSeq === _navSeq"))

    # 3. One-shot:''',
'''    url_searched = bool(q("_searchSeq === _navSeq"))
    link = "https://tidal.com/browse/album/12345"
    q("root.navOrigin = 'search'; root.settingsOpen = false; root.libraryOpen = false; root.releasesOpen = false; root.browseOpen = false; root.openSearch()")
    settle(150)
    assert q("searchField.text") == link, "reopening Search discarded the link"
    assert q("customClearLinksButton.visible"), "explicit clear control missing"
    seq = q("_searchSeq")
    q("customClearLinksButton.clicked()")
    settle(100)
    assert q("customClearLinksGate.pending"), "confirmation did not open"
    q("customClearLinksCancel.clicked()")
    assert not q("customClearLinksGate.pending")
    assert q("searchField.text") == link, "cancel cleared the link"
    q("customClearLinksButton.clicked()")
    settle(100)
    assert q("customClearLinksGate.pending")
    q("customClearLinksConfirm.clicked()")
    assert not q("customClearLinksGate.pending")
    assert q("searchField.text") == "", "confirmed clear did not clear the link"
    assert q("_searchSeq") == seq, "clearing the link submitted a search"

    # 3. One-shot:''')
# New tests for the explicit hard cap and 60-second grace.
(root/"tests/test_b21_cache_bound.py").write_text('''from types import SimpleNamespace
import time
from waves.waves_ui.backend import WavesBridge

def test_b21_fresh_cache_is_bounded_even_above_the_soft_cap():
    now=time.monotonic()
    stub=SimpleNamespace(_OWN_CACHE_MAX=WavesBridge._OWN_CACHE_MAX,
        _own_cache={str(i):(now,None) for i in range(100000)})
    WavesBridge._evict_own_cache_locked(stub)
    assert len(stub._own_cache)==98304
    assert "99999" in stub._own_cache and "0" not in stub._own_cache

def test_b21_grace_retains_active_working_set_then_evicts():
    now=time.monotonic()
    stub=SimpleNamespace(_OWN_CACHE_MAX=100,
        _own_cache={str(i):(now,None) for i in range(150)})
    WavesBridge._evict_own_cache_locked(stub)
    assert len(stub._own_cache)==150
    stub._own_cache={k:(now-61,v[1]) for k,v in stub._own_cache.items()}
    WavesBridge._evict_own_cache_locked(stub)
    assert len(stub._own_cache)==100 and "149" in stub._own_cache
''',encoding="utf-8")

# Instrument only the B21 copy of the exact previously failing test; keep its
# 90-second limit and every original behavior assertion. Unbuffered stage
# markers and one all-thread traceback distinguish initialization, rendering,
# interaction and interpreter shutdown. No retry or timeout relaxation.
for old, new in [["proc=subprocess.run([sys.executable,__file__,\"--qml\"],env=env,capture_output=True,text=True,timeout=90)","try:\n            proc=subprocess.run([sys.executable,\"-u\",__file__,\"--qml\"],env=env,capture_output=True,text=True,timeout=90)\n        except subprocess.TimeoutExpired as exc:\n            def captured(value):\n                return value.decode(\"utf-8\", errors=\"replace\") if isinstance(value, bytes) else (value or \"\")\n            pytest.fail(\"B21 QML timed out at 90s; last scenario stages and thread dump:\\n\" +\n                        captured(exc.stdout)[-12000:] + \"\\n\" + captured(exc.stderr)[-24000:], pytrace=False)"],["    assert proc.returncode==0,(proc.stdout+proc.stderr)[-6000:]","    print(proc.stdout, end=\"\", flush=True)\n    assert proc.returncode==0,(proc.stdout+proc.stderr)[-16000:]"],["    from PySide6.QtCore import QEventLoop,QTimer,QUrl,QObject","    print(\"B21 QML: importing Qt\", flush=True)\n    from PySide6.QtCore import QEventLoop,QTimer,QUrl,QObject"],["    patch_offline()\n    from waves.waves_ui.app import _load_mono","    patch_offline()\n    print(\"B21 QML: offline login patched\", flush=True)\n    from waves.waves_ui.app import _load_mono"],["    app=QGuiApplication.instance() or QGuiApplication([])\n    engine=QQmlApplicationEngine()\n    bridge=WavesBridge(tidal=None)","    print(\"B21 QML: constructing GUI application\", flush=True)\n    app=QGuiApplication.instance() or QGuiApplication([])\n    engine=QQmlApplicationEngine()\n    print(\"B21 QML: constructing bridge\", flush=True)\n    bridge=WavesBridge(tidal=None)\n    print(\"B21 QML: bridge constructed\", flush=True)"],["    engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/\"waves/waves_ui/qml/Main.qml\")))","    engine.warnings.connect(lambda ws: print(\"B21 QML warning: \" + \"\\n\".join(w.toString() for w in ws), file=sys.stderr, flush=True))\n    print(\"B21 QML: loading Main.qml\", flush=True)\n    engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/\"waves/waves_ui/qml/Main.qml\")))\n    print(\"B21 QML: Main.qml loaded\", flush=True)"],["    root.resize(1280,820)","    root.resize(1280,820)\n    print(\"B21 QML: resized window\", flush=True)"],["    root.setVisible(True)\n    settle(300)","    print(\"B21 QML: showing window\", flush=True)\n    root.setVisible(True)\n    settle(300)\n    print(\"B21 QML: initial event pump complete\", flush=True)"],["    bridge._logged_in = True\n    bridge.loggedInChanged.emit()\n    settle(200)","    print(\"B21 QML: synthetic sign-in\", flush=True)\n    bridge._logged_in = True\n    bridge.loggedInChanged.emit()\n    settle(200)\n    print(\"B21 QML: synthetic sign-in event pump complete\", flush=True)"],["    bridge.browsePageLoaded.emit({\"key\":","    print(\"B21 QML: emitting playlist snapshot\", flush=True)\n    bridge.browsePageLoaded.emit({\"key\":"],["    sec=None\n    for _ in range(60):","    print(\"B21 QML: waiting for visual playlist section\", flush=True)\n    sec=None\n    for _ in range(60):"],["    f.setProperty(\"text\",\"extended mercier\")","    print(\"B21 QML: verifying actual filter and sort\", flush=True)\n    f.setProperty(\"text\",\"extended mercier\")"],["    print(\"B20 real QML playlist controls verified\")","    print(\"B20 real QML playlist controls verified\", flush=True)"],["if __name__==\"__main__\":\n    qml_scenario()","if __name__==\"__main__\":\n    import faulthandler\n    faulthandler.enable()\n    faulthandler.dump_traceback_later(45, repeat=False)\n    print(\"B21 QML: scenario entry\", flush=True)\n    try:\n        qml_scenario()\n        print(\"B21 QML: scenario returned\", flush=True)\n    finally:\n        faulthandler.cancel_dump_traceback_later()"]]:
    edit("tests/test_b20_playlist_view.py",old,new)
print("PASS: pinned complete 0.2.12 delta, B20 features retained, bounded ownership grace, confirmed link clear")
