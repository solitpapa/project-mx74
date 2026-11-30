"""B20: collection view is independent of TIDAL and the download queue."""
import json
import sys
from pathlib import Path
# Subprocess script import must resolve THIS reconstructed source tree.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from types import SimpleNamespace
import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtQml import QJSEngine
from tidalapi.media import Track, Video
from waves.waves_ui.backend import _all_playlist_items, WavesBridge
from waves.helper.playlist_sort import date_key

@pytest.fixture(scope="module")
def js():
    app = QCoreApplication.instance()
    if app is None:
        # Use the same GUI application type as existing QML suites.
        from PySide6.QtGui import QGuiApplication
        app = QGuiApplication([])
    engine = QJSEngine()
    src = Path(__file__).resolve().parents[1] / "waves/waves_ui/qml/PlaylistTrackView.js"
    r = engine.evaluate(src.read_text().replace(".pragma library", "", 1))
    assert not r.isError(), r.toString()
    yield engine
    del engine

def filtered(js, rows, query="", mode="original", ascending=True):
    # Evaluate data as JSON, never executable track metadata.
    r = js.evaluate("JSON.stringify(visibleRows(" + json.dumps(rows, ensure_ascii=True) + ","
                    + json.dumps(query) + "," + json.dumps(mode) + ","
                    + json.dumps(ascending) + "))")
    assert not r.isError(), r.toString()
    return json.loads(r.toString())

def pos(rows):
    return [r["num"] for r in rows]

def fixtures():
    return [
        {"id":"same","num":1,"title":"Yamore","artist":"MoBlack, Francis Mercier","version":"Extended Mix","date":"2024-06-07","playlist_added":"2026-11-30T09:00:00+00:00"},
        {"id":"same","num":2,"title":"Yamore","artist":"MoBlack, Francis Mercier","version":"Extended Mix","date":"2024-06-07","playlist_added":"2026-11-28T09:00:00+00:00"},
        {"id":"3","num":3,"title":"Drifting","artist":"Tiësto","version":"SISTEK Remix","date":"2023-06-22","playlist_added":""},
        {"id":"4","num":4,"title":"Peperuke","artist":"Alex Wann","date":"2024-02-23","playlist_added":"2026-11-29T09:00:00+00:00"},
        {"id":"5","num":5,"title":"Unknown","artist":"Z","date":"","playlist_added":""},
    ]

@pytest.mark.parametrize("mode,ascending,expected",[
    ("original",False,[1,2,3,4,5]),
    ("added",False,[1,4,2,3,5]),
    ("added",True,[2,4,1,3,5]),
    ("release",False,[1,2,4,3,5]),
    ("release",True,[3,4,1,2,5]),
    ("title",True,[3,4,5,1,2]),
    ("title",False,[1,2,5,4,3]),
    ("artist",True,[4,1,2,3,5]),
])
def test_sort_modes_and_stable_duplicates(js,mode,ascending,expected):
    rows=fixtures()
    assert pos(filtered(js,rows,mode=mode,ascending=ascending))==expected
    assert pos(rows)==[1,2,3,4,5]

def test_search_title_artist_version_tokens_and_no_match(js):
    rows=fixtures()
    assert pos(filtered(js,rows,"  MERCIER  extended "))==[1,2]
    assert pos(filtered(js,rows,"tiësto remix"))==[3]
    assert filtered(js,rows,"not in playlist")==[]
    assert pos(filtered(js,rows,"",mode="original"))==[1,2,3,4,5]

def test_search_25000_positions_including_last_and_duplicate_ids(js):
    rows=[{"id":str(i%5),"num":i+1,"title":f"Track {i}","artist":"A"} for i in range(25000)]
    rows[-1]["title"]="Unique closing track"
    assert pos(filtered(js,rows,"unique closing"))==[25000]
    out=filtered(js,rows,mode="original")
    assert len(out)==25000 and pos(out)==list(range(1,25001))
    assert len({r["id"] for r in out})==5
    assert js.evaluate("pageFor([{id:'x'},{id:'y'},{id:'z'}], 'z', 2)").toInt()==1

def test_browse_ceiling_and_exact_25000_boundary():
    class Fake:
        def __init__(self): self.calls=[]
        def items(self,limit=100,offset=0):
            self.calls.append(offset)
            rows=[]
            for i in range(offset,min(offset+limit,25000)):
                t=(Video if i%50==0 else Track).__new__(Video if i%50==0 else Track)
                t.id=i
                rows.append(t)
            return rows
    pl=Fake()
    out,complete=_all_playlist_items(pl,ceiling=25000)
    assert complete and len(out)==25000 and pl.calls[-1]==25000
    assert isinstance(out[0],Video) and isinstance(out[1],Track)
    pl=Fake()
    out,complete=_all_playlist_items(pl)
    assert not complete and len(out)==10100 and pl.calls[-1]==10000

def test_partial_view_cannot_replace_known_membership():
    stub=SimpleNamespace(_ownership=SimpleNamespace(record_members_replace=lambda *args: pytest.fail("partial membership written")))
    WavesBridge._record_page_members(stub,{"header":{"kind":"playlist","id":"p","playlist_scan_complete":False},"sections":[{"items":[{"id":"x"}]}]})

def test_added_date_is_separate_from_release_and_favorite():
    t=Track.__new__(Track)
    t.id=101
    t.duration=180
    t.date_added="2026-11-30T11:00:00+02:00"
    t.user_date_added="2026-10-01"
    t.version="Extended Mix"
    pl=SimpleNamespace(id="p",name="Test",creator=None,description="",items=lambda limit,offset:[t] if offset==0 else [])
    stub=SimpleNamespace(_objs={"playlist":{"p":pl}},_track_dict=lambda tr:{"id":"101","date":"2024-06-07","num":99},_record_page_members=lambda payload:None)
    payload=WavesBridge._build_browse_item(stub,"playlist","p","item:playlist:p")
    row=payload["sections"][0]["items"][0]
    assert row["playlist_added"]==date_key("2026-11-30T09:00:00Z")
    assert row["date"]=="2024-06-07" and row["num"]==1 and row["version"]=="Extended Mix"
    assert payload["header"]["playlist_scan_complete"] is True
    t.date_added=None
    assert WavesBridge._build_browse_item(stub,"playlist","p","item:playlist:p")["sections"][0]["items"][0]["playlist_added"]==""

def test_real_qml_playlist_controls():
    # Keep Qt's global state out of the parent pytest process.
    import os, subprocess, sys, tempfile
    env=dict(os.environ,QT_QPA_PLATFORM="offscreen")
    with tempfile.TemporaryDirectory(prefix="waves-b20-") as home:
        env.update(HOME=home,XDG_CONFIG_HOME=home)
        proc=subprocess.run([sys.executable,__file__,"--qml"],env=env,capture_output=True,text=True,timeout=90)
    assert proc.returncode==0,(proc.stdout+proc.stderr)[-6000:]

def qml_scenario():
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from PySide6.QtCore import QEventLoop,QTimer,QUrl,QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine,QQmlEngine,QQmlExpression
    # Import QtQuick BEFORE loading QML so Shiboken uses QQuickWindow and
    # QQuickItem wrappers instead of a generic QWindow/QObject.
    from PySide6.QtQuick import QQuickWindow, QQuickItem
    from _qml_offline import patch_offline, PARK_LOGIN_QML
    patch_offline()
    from waves.waves_ui.app import _load_mono
    app=QGuiApplication.instance() or QGuiApplication([])
    engine=QQmlApplicationEngine()
    bridge=WavesBridge(tidal=None)
    engine.rootContext().setContextProperty("waves",bridge)
    engine.rootContext().setContextProperty("monoFont",_load_mono())
    engine.rootContext().setContextProperty("uiFontFamily",app.font().family())
    engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/"waves/waves_ui/qml/Main.qml")))
    assert engine.rootObjects()
    root=engine.rootObjects()[0]
    assert isinstance(root,QQuickWindow), type(root)
    root.resize(1280,820)
    def q(expr,obj=root):
        e=QQmlExpression(QQmlEngine.contextForObject(obj),obj,expr)
        r=e.evaluate()
        assert not e.hasError(),e.error().toString()
        return r[0] if isinstance(r,tuple) else r
    def settle(ms=250):
        loop=QEventLoop()
        QTimer.singleShot(ms,loop.quit)
        loop.exec()
    # Let the offline login callback finish before publishing the playlist:
    # onLoggedInChanged intentionally clears all account-specific Browse pages.
    root.setVisible(True)
    settle(300)
    q(PARK_LOGIN_QML)
    q("bootOverlay.done = true; bootContentShown = 1")
    # Mirror the established offline history scenario: exercise the signed-in
    # UI, with cached-token login disabled and no real TIDAL session.
    bridge._logged_in = True
    bridge.loggedInChanged.emit()
    settle(200)
    q(PARK_LOGIN_QML)
    q("root.browseOpen = true; root.libraryOpen = false; root.settingsOpen = false; root.artistOpen = false; root.releasesOpen = false")
    q("termsGate.visible = false; ffmpegGate.visible = false")
    settle(200)
    assert q("root.signedIn") is True
    q("root.browsePageKey = 'item:playlist:p'; root.browsePage = null; root.browsePageLoading = true")
    rows=fixtures()
    for r in rows:
        r.update(kind="track",album="",album_id="",duration="3:00",quality="LOSSLESS",art="")
    bridge.browsePageLoaded.emit({"key":"item:playlist:p","title":"Fixture","header":{"kind":"playlist","id":"p","title":"Fixture","art":"","stats":"5 tracks","playlist_scan_complete":True},"sections":[{"title":"5 tracks","rowKind":"tracks","data":"","items":rows}],"error":False})
    # Repeater delegates live in the visual QQuickItem tree, not
    # necessarily in QObject's ownership tree. Inspect the actual page.
    def visual_find(item,name):
        if item.objectName()==name:
            return item
        for child in item.childItems():
            found=visual_find(child,name)
            if found is not None:
                return found
        return None
    sec=None
    for _ in range(60):
        settle(50)
        sec=visual_find(root.contentItem(),"customPlaylistTrackSection")
        if sec is not None and not q("root.browsePageBuilding"):
            break
    assert q("root.browsePageKey")=="item:playlist:p", "playlist navigation was reset"
    assert q("root.browsePage.header.kind")=="playlist", "playlist payload not applied"
    assert sec is not None and sec.isVisible(), "playlist section not visible in visual tree"
    f=visual_find(sec,"customPlaylistTrackFilter")
    sort=visual_find(sec,"customPlaylistTrackSort")
    direction=visual_find(sec,"customPlaylistTrackDirection")
    assert f is not None and sort is not None and direction is not None
    assert q("JSON.stringify(items.map(function(x){return x.num}))",sec)=="[1,2,3,4,5]"
    f.setProperty("text","extended mercier")
    settle(350)
    assert q("JSON.stringify(items.map(function(x){return x.num}))",sec)=="[1,2]"
    f.setProperty("text","")
    settle(350)
    sort.setProperty("currentIndex",1)
    q("activated(1)",sort)
    settle()
    assert q("JSON.stringify(items.map(function(x){return x.num}))",sec)=="[1,4,2,3,5]"
    q("clicked()",direction)
    settle()
    assert q("JSON.stringify(items.map(function(x){return x.num}))",sec)=="[2,4,1,3,5]"
    sort.setProperty("currentIndex",0)
    q("activated(0)",sort)
    settle()
    assert q("JSON.stringify(items.map(function(x){return x.num}))",sec)=="[1,2,3,4,5]"
    print("B20 real QML playlist controls verified")

if __name__=="__main__":
    qml_scenario()
