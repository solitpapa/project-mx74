"""Offline real filesystem tests for Custom destination-only downloads."""
from pathlib import Path
from threading import Event, Lock, local
from types import SimpleNamespace
import pytest
from waves.waves_ui import backend
from waves import download as engine

def make_download(tmp_path):
    td=backend._TrackedDownload.__new__(backend._TrackedDownload)
    td._tls=local()
    td._track_signals=None
    td._outcome_lock=Lock()
    td.ok_count=td.write_count=td.skip_count=td.fail_count=0
    td.event_abort=Event()
    td._force_redownload=False
    td._skip_existing_base=True
    td._destination_path=lambda media,template,quality,pos,total: (tmp_path/template/f"{media.id}.flac",".flac")
    td.fn_logger=backend.logger
    td._ownership_of=lambda tid: {"path":str(tmp_path/"foreign"/f"{tid}.flac"),"quality_tier":"LOSSLESS"}
    td._library_claim=lambda media: {"local_class":"lossless"}
    return td

def fake_media(i):
    return SimpleNamespace(id=i)

def put(p, text="audio"):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(text)
    return p

def test_same_track_in_three_playlists_album_and_single(tmp_path,monkeypatch):
    td=make_download(tmp_path)
    monkeypatch.setattr(engine,"read_item_id",lambda path: Path(path).stem)
    calls=[]
    def fake_item(self, file_template, *, media, event_stop=None, **kwargs):
        p,_=self._destination_path(media,file_template,None,0,0)
        calls.append(p)
        return True,put(p)
    monkeypatch.setattr(engine.Download,"item",fake_item)
    for folder in ("foreign","playlist A","playlist B","album","single"):
        ok,path=td.item(folder,media=fake_media(17))
        assert ok and Path(path).is_file()
        assert Path(path).parent==tmp_path/folder
    assert len(calls)==5
    for folder in ("foreign","playlist A","playlist B","album","single"):
        ok,path=td.item(file_template=folder,media=fake_media(17))
        assert ok and Path(path).is_file()
    assert len(calls)==5
    assert td.skip_count==5 and td.ok_count==10

def test_61_track_playlist_only_one_file_present(tmp_path,monkeypatch):
    td=make_download(tmp_path)
    monkeypatch.setattr(engine,"read_item_id",lambda path: Path(path).stem)
    for i in range(61):
        put(tmp_path/"foreign"/f"{i}.flac")
    put(tmp_path/"fixture playlist"/"0.flac")
    calls=[]
    def fake_item(self,file_template,*,media,event_stop=None,**kwargs):
        p,_=self._destination_path(media,file_template,None,0,0)
        calls.append(p)
        return True,put(p)
    monkeypatch.setattr(engine.Download,"item",fake_item)
    for i in range(61):
        assert td.item("fixture playlist",media=fake_media(i))[0]
    assert len(calls)==60
    assert len(list((tmp_path/"fixture playlist").glob("*.flac")))==61
    assert td.skip_count==1 and td.ok_count==61
    for i in range(61):
        assert td.item("fixture playlist",media=fake_media(i))[0]
    assert len(calls)==60

@pytest.mark.parametrize("kind",["missing","empty","wrong_id","directory"])
def test_invalid_destination_does_not_skip(tmp_path,monkeypatch,kind):
    td=make_download(tmp_path)
    p=tmp_path/"target"/"17.flac"
    if kind=="empty": put(p,"")
    if kind=="wrong_id": put(p)
    if kind=="directory": p.mkdir(parents=True)
    monkeypatch.setattr(engine,"read_item_id",lambda path:"99")
    assert td._claim_decision(fake_media(17),"target")[0] is None

def test_explicit_redownload_and_missing_preserve_or_replace(tmp_path,monkeypatch):
    td=make_download(tmp_path)
    p=put(tmp_path/"target"/"17.flac","original")
    before=p.stat().st_mtime_ns
    monkeypatch.setattr(engine,"read_item_id",lambda path:"17")
    calls=[]
    def fake_item(self,file_template,*,media,event_stop=None,**kwargs):
        calls.append(self.skip_existing)
        return True,put(p,"replacement")
    monkeypatch.setattr(engine.Download,"item",fake_item)
    assert td.item("target",media=fake_media(17))[0]
    assert p.read_text()=="original" and p.stat().st_mtime_ns==before
    assert calls==[]
    td._force_redownload=True
    assert td.item("target",media=fake_media(17))[0]
    assert calls==[False] and p.read_text()=="replacement"
    assert td.skip_existing is True

def test_explicit_modes_are_independent_and_per_media():
    bridge=SimpleNamespace()
    backend.WavesBridge.registerDownloadMissing(bridge,"a")
    backend.WavesBridge.registerRedownload(bridge,"b")
    assert bridge._custom_next_download_mode=={"a":"missing","b":"redownload"}
    backend.WavesBridge.registerDownloadMissing(bridge,"b")
    assert bridge._custom_next_download_mode["b"]=="missing"

def test_dialog_has_distinct_actions():
    qml=(Path(backend.__file__).parent/"qml"/"Main.qml").read_text()
    assert 'libraryClaimGate.proceed("missing")' in qml
    assert 'libraryClaimGate.proceed("redownload")' in qml
    assert 'waves.registerDownloadMissing(aid)' in qml
    assert 'CONFIRM REDOWNLOAD' in qml

def test_engine_false_success_is_not_counted(tmp_path,monkeypatch):
    td=make_download(tmp_path)
    monkeypatch.setattr(engine.Download,"item",lambda *a,**kw:(True,tmp_path/"missing.flac"))
    assert td.item("target",media=fake_media(17))[0] is False
    assert td.fail_count==1 and td.ok_count==0

def test_preview_cannot_mark_foreign_copy_as_destination_owned():
    assert backend.WavesBridge._predict_skips(SimpleNamespace(),1,{"template":"Playlists/test/{track_title}"},[])=={}

def test_symlink_mode_cannot_skip_missing_target(tmp_path):
    td=make_download(tmp_path)
    td.settings=SimpleNamespace(data=SimpleNamespace(symlink_to_track=True))
    td._track_dir_path=lambda *a: pytest.fail("Foreign track directory cannot authorize skip")
    result=td._prepare_file_paths_and_skip_logic(fake_media(17),"target",None,0,0)
    assert result[2:]==(False,False)


def test_repeat_playlist_reads_new_members_and_keeps_existing_files(tmp_path, monkeypatch):
    from waves.helper import tidal as helper

    class MutablePlaylist:
        def __init__(self):
            self.members = [fake_media(17)]
            self.offsets = []
        def tracks(self, limit, offset):
            self.offsets.append(offset)
            return self.members[offset:offset + limit]

    playlist = MutablePlaylist()
    monkeypatch.setattr(helper, "Playlist", MutablePlaylist)
    td = make_download(tmp_path)
    monkeypatch.setattr(engine, "read_item_id", lambda path: Path(path).stem)
    calls = []

    def fake_item(self, file_template, *, media, event_stop=None, **kwargs):
        p, _ = self._destination_path(media, file_template, None, 0, 0)
        calls.append(media.id)
        return True, put(p)

    monkeypatch.setattr(engine.Download, "item", fake_item)
    for media in helper.items_results_all(playlist, videos_include=False):
        assert td.item("playlist", media=media)[0]
    old = tmp_path / "playlist" / "17.flac"
    stamp = old.stat().st_mtime_ns
    playlist.members.append(fake_media(18))
    # A new explicit missing-only job in the same process re-enumerates
    # membership from offset zero, rather than reusing the completed list.
    for media in helper.items_results_all(playlist, videos_include=False):
        assert td.item("playlist", media=media)[0]
    assert playlist.offsets == [0, 100, 0, 100]
    assert calls == [17, 18]
    assert old.stat().st_mtime_ns == stamp
    assert (tmp_path / "playlist" / "18.flac").is_file()


def test_completed_playlist_reopens_real_download_button(tmp_path):
    import os
    import subprocess
    import sys
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=str(tmp_path),
               XDG_CONFIG_HOME=str(tmp_path),
               PYTHONPATH=str(Path(__file__).resolve().parents[1]))
    proc = subprocess.run([sys.executable, __file__, "--repeat-playlist-scenario"],
                          env=env, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def _repeat_playlist_scenario():
    import sys
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine, QQmlExpression
    from _qml_offline import PARK_LOGIN_QML, patch_offline
    patch_offline()
    from waves.waves_ui.app import _load_mono

    app = QGuiApplication([])
    app.setApplicationName("Waves")
    app.setOrganizationName("Waves")
    bridge = backend.WavesBridge(tidal=None)
    engine_qml = QQmlApplicationEngine()
    ctx = engine_qml.rootContext()
    ctx.setContextProperty("waves", bridge)
    ctx.setContextProperty("monoFont", _load_mono())
    ctx.setContextProperty("uiFontFamily", app.font().family())
    main = Path(backend.__file__).parent / "qml" / "Main.qml"
    src = main.read_text(encoding="utf-8")
    anchor = "ApplicationWindow {\n    id: root\n"
    assert src.count(anchor) == 1
    # Instantiate the production inline DownloadButton in an isolated
    # fixture window. Its actual MouseArea handler and gate are unchanged.
    fixture = '''
    DownloadButton {
        id: repeatPlaylistFixture
        mediaId: "repeat-playlist-test"
        label: "Download playlist"
        visible: false
        collectionCheck: false
        onTap: function() { repeatPlaylistFixture.directTaps += 1 }
        property int directTaps: 0
    }
'''
    testqml = main.with_name("CustomRepeatPlaylistFixture.qml")
    assert not testqml.exists()
    warnings = []
    engine_qml.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    try:
        testqml.write_text(src.replace(anchor, anchor + fixture, 1), encoding="utf-8")
        engine_qml.load(QUrl.fromLocalFile(str(testqml)))
        assert engine_qml.rootObjects(), warnings
        root = engine_qml.rootObjects()[0]
        def q(expr):
            e = QQmlExpression(QQmlEngine.contextForObject(root), root, expr)
            value = e.evaluate()
            assert not e.hasError(), e.error().toString()
            return value[0] if isinstance(value, tuple) else value
        def settle(ms=80):
            loop = QEventLoop()
            QTimer.singleShot(ms, loop.quit)
            loop.exec()
        root.resize(1280, 820)
        root.setVisible(True)
        settle(250)
        q("bootOverlay.done = true")
        q("bootContentShown = 1")
        q(PARK_LOGIN_QML)
        q("termsGate.visible = false")
        q("ffmpegGate.visible = false")
        tap = '''(function() {
            function area(item) {
                if (item.objectName === "dbTapArea") return item
                var kids = item.children || []
                for (var i = 0; i < kids.length; ++i) {
                    var found = area(kids[i])
                    if (found) return found
                }
                return null
            }
            var a = area(repeatPlaylistFixture)
            if (a) a.clicked(null)
            return !!a
        })()'''
        # Ownership is deliberately false: the registry may be partial,
        # not yet populated, or no longer describe the modified playlist.
        assert not q("repeatPlaylistFixture.owned")
        for state in ("queued", "preparing", "running"):
            bridge.downloadState.emit("repeat-playlist-test", state)
            settle()
            assert q(tap)
            assert not q("libraryClaimGate.shown"), state
            assert q("repeatPlaylistFixture.directTaps") == 0
        bridge.downloadState.emit("repeat-playlist-test", "done")
        settle()
        assert q('repeatPlaylistFixture.st === "done"')
        assert q(tap)
        assert q("libraryClaimGate.shown")
        assert q("libraryClaimGate.isOwned")
        assert q('libraryClaimGate.card.kind === "playlist"')
        assert q('libraryClaimGate.albumId === "repeat-playlist-test"')
        q("libraryClaimGate.shown = false")
        settle()
        # Multiple reopens without restarting or resetting the history.
        assert q(tap)
        assert q("libraryClaimGate.shown")
        assert q("repeatPlaylistFixture.directTaps") == 0
        q("libraryClaimGate.shown = false")
        assert not warnings, warnings
        bridge.shutdown()
    finally:
        testqml.unlink(missing_ok=True)
    print("PASS: terminal playlist reopens real missing/redownload gate; active jobs remain guarded")


if __name__ == "__main__":
    import sys
    assert sys.argv[1] == "--repeat-playlist-scenario"
    _repeat_playlist_scenario()
