#!/usr/bin/env python3
"""Integrate the pinned complete upstream 0.2.12 delta into the verified B20 reconstruction.
Copy upstream-only files byte-for-byte; apply every changed hunk in shared files
without losing any B20 code. Fail closed on unexpected source or ambiguity."""
import ast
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
edit(qml,'''    id: root
    Dialog {
        id: replacementDialog''',
'''    id: root
    Dialog {
        id: customClearLinksDialog
        objectName: "customClearLinksDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        modal: true
        closePolicy: Popup.NoAutoClose
        title: "Clear links?"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Label {
            text: "Clear the TIDAL link from the search field? Downloads and files are not affected."
            wrapMode: Text.WordWrap
            implicitWidth: 350
            color: root.textHi
        }
        background: Rectangle { color: root.surface; radius: 12; border.color: root.outline }
        onAccepted: {
            searchDecoder.submitPending = false
            searchDecoder.submitArmed = false
            if (searchDecoder.decoding) searchDecoder.finish()
            searchField.clear()
        }
    }
    Dialog {
        id: replacementDialog''')
edit(qml,'''                                PasteGlyph {
                                    id: pasteGlyph''',
'''                                SpecBtn {
                                    id: customClearLinksButton
                                    objectName: "customClearLinksButton"
                                    label: "CLEAR LINKS"
                                    visible: searchBox.isTidalUrl(searchDecoder.decoding ? searchDecoder._final : searchField.text)
                                    enabled: !searchDecoder.decoding
                                    onClicked: customClearLinksDialog.open()
                                }
                                PasteGlyph {
                                    id: pasteGlyph''')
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
    q("customClearLinksDialog.open()")
    settle(100)
    q("customClearLinksDialog.reject()")
    assert q("searchField.text") == link, "cancel cleared the link"
    q("customClearLinksDialog.open()")
    settle(100)
    q("customClearLinksDialog.accept()")
    assert q("searchField.text") == "", "confirmed clear did not clear the link"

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
print("PASS: pinned complete 0.2.12 delta, B20 features retained, bounded ownership grace, confirmed link clear")
