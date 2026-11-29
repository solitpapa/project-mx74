"""B15 regression; synthetic catalogues, no account, media or internet access."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from waves import custom_replacements as repl
from waves.waves_ui import backend

def pair():
    source = repl.descriptor({"id": "253586036", "title": "Echoes (feat. Rosie Meyer) [Extended Mix]",
        "artist": "Refuse", "duration": "4:31", "album": "Echoes"})
    target = repl.descriptor({"id": "90015", "title": "Echoes (feat. Rosie Meyer) - Extended Mix",
        "artist": "Refuse, Rosie Meyer", "duration": 271, "album": "Echoes (feat. Rosie Meyer)"})
    return source, target

def test_echoes_normalized_credits_versions_and_score():
    source, target = pair()
    assert repl.title_key(source["title"]) == repl.title_key(target["title"])
    assert repl.normalized_credits(source) == repl.normalized_credits(target) == {"refuse", "rosie meyer"}
    assert repl.match(source, target)
    assert repl.score(source, target) == 100
    assert repl.search_query(source).casefold() == "echoes refuse"
    assert source["title"].endswith("[Extended Mix]")
    assert target["artist"] == "Refuse, Rosie Meyer"

@pytest.mark.parametrize("version", ["Radio Edit", "Original Mix", "Live", "Instrumental", "Other Artist Remix", "Acoustic"])
def test_echoes_conflicting_version_never_approved(version):
    source, target = pair()
    assert not repl.match(source, dict(target, title=f"Echoes (feat. Rosie Meyer) - {version}"))

def test_echoes_duration_and_isrc_conflict_remain_blocked():
    source, target = pair()
    assert not repl.match(source, dict(target, duration=277))
    assert not repl.match(dict(source, isrc="PLAAA2600001"), dict(target, isrc="PLAAA2600002"))
    assert not repl.match(source, dict(target, artist="Unrelated Artist"))

def test_search_queries_are_distinct_bounded_and_include_isrc():
    source, _ = pair()
    queries = list(repl.search_queries(dict(source, isrc="PLAAA2600001")))
    assert queries[0].casefold() == "echoes refuse"
    assert "PLAAA2600001" in queries
    assert any("rosie meyer" in q.casefold() for q in queries)
    assert any("extended mix" in q.casefold() for q in queries)
    assert len(queries) == len(set(q.casefold() for q in queries)) <= 5
    assert max(map(len, queries)) <= 99

def test_cached_playlist_filters_unavailable_and_preserves_credit():
    source, target = pair()
    ledger = {source["id"]: dict(source, status="unavailable"), target["id"]: dict(target, status="skipped")}
    assert repl.candidate_pool(ledger) == (target,)

@pytest.mark.parametrize("url, expected", [
    ("https://tidal.com/track/90015/u", "90015"),
    ("https://listen.tidal.com/browse/track/90015", "90015"),
    ("90015", "90015"),
    ("https://tidal.com.example.org/track/90015", ""),
    ("https://tidal.com@evil.example/track/90015", ""),
    ("https://tidal.com/album/90015", ""),
])
def test_manual_link_parsing(url, expected):
    assert repl.track_link(url) == expected

def fake_bridge(tmp_path, monkeypatch, source, session, ledger=None):
    emitted = []
    bridge = SimpleNamespace(
        _replacement_scope=lambda qid: ("a", "p"),
        _replacement_busy=False, _queue=[], _logged_in=True,
        _missing_rows=lambda qid: ([dict(source, status="unavailable", kind="track")], 1),
        _replacement_path=lambda: tmp_path / repl.NAME,
        tidal=SimpleNamespace(session=session),
        _job_tracks={9: ledger or {}},
        threadpool=SimpleNamespace(start=lambda fn: fn()),
        _replacement_description=lambda track: track,
        _emit_from_worker=lambda signal, payload: emitted.append(payload),
    )
    monkeypatch.setattr(backend, "Worker", lambda fn: fn())
    monkeypatch.setattr(backend, "api_waits_wake_for", lambda event: None)
    return bridge, emitted

def test_echoes_adaptive_fallback_then_stop(tmp_path, monkeypatch):
    source, target = pair()
    calls = []
    def search(query, **kwargs):
        calls.append(query)
        return {"tracks": [] if len(calls) == 1 else [target]}
    bridge, emitted = fake_bridge(tmp_path, monkeypatch, source, SimpleNamespace(search=search))
    backend.WavesBridge.findReplacements(bridge, 9, 0)
    assert len(calls) == 2
    assert emitted[0][3][0]["candidate"] == target
    assert not emitted[0][3][0]["approved"]
    assert not (tmp_path / repl.NAME).exists()

def test_echoes_cached_playlist_candidate(tmp_path, monkeypatch):
    source, target = pair()
    calls = []
    def search(query, **kwargs):
        calls.append(query)
        return {"tracks": []}
    bridge, emitted = fake_bridge(tmp_path, monkeypatch, source, SimpleNamespace(search=search),
                                  {target["id"]: dict(target, status="skipped")})
    backend.WavesBridge.findReplacements(bridge, 9, 0)
    assert emitted[0][3][0]["candidate"] == target
    assert len(calls) <= 1

def test_manual_track_link_uses_only_metadata_and_requires_approval(tmp_path, monkeypatch):
    source, target = pair()
    calls = []
    def track(tid):
        calls.append(tid)
        return target
    bridge, emitted = fake_bridge(tmp_path, monkeypatch, source, SimpleNamespace(track=track))
    backend.WavesBridge.findReplacements(bridge, 9, 0, source["id"], "https://tidal.com/track/90015/u")
    assert calls == ["90015"]
    assert emitted[0][3][0]["candidate"] == target
    assert not emitted[0][3][0]["approved"]

def test_manual_query_uses_entered_phrase(tmp_path, monkeypatch):
    source, target = pair()
    calls = []
    def search(query, **kwargs):
        calls.append(query)
        return {"tracks": [target]}
    bridge, emitted = fake_bridge(tmp_path, monkeypatch, source, SimpleNamespace(search=search))
    backend.WavesBridge.findReplacements(bridge, 9, 0, source["id"], "Echoes Rosie Meyer")
    assert calls == ["Echoes Rosie Meyer"]
    assert emitted[0][3][0]["candidate"] == target

def test_mirami_backend_uses_all_actual_candidate_artists(monkeypatch):
    monkeypatch.setattr(backend, "name_builder_title", lambda track: track.name)
    monkeypatch.setattr(backend, "name_builder_artist", lambda track: "Mirami")
    monkeypatch.setattr(backend, "_track_isrc", lambda track: "")
    track = SimpleNamespace(id="90016", name="Sexualna", duration=196,
        artists=[SimpleNamespace(name="Mirami"), SimpleNamespace(name="VovaZilvova")],
        album=SimpleNamespace(name="Sexualna"))
    description = backend.WavesBridge._replacement_description(track)
    assert description["artist"] == "Mirami, VovaZilvova"
    assert description["title"] == "Sexualna"

def test_candidate_qml_binding_renders_own_full_credits():
    # Evaluate the actual candidate Text binding from the installed QML in Qt,
    # not a reimplemented Python label or merely a substring search.
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlEngine, QQmlComponent
    from PySide6.QtCore import QUrl
    app = QGuiApplication.instance() or QGuiApplication([])
    qml = (Path(backend.__file__).parent / "qml" / "Main.qml").read_text()
    lines = qml.splitlines()
    ix = next(i for i, line in enumerate(lines) if 'objectName: "customReplacementCandidateCredits"' in line)
    binding = lines[ix + 1].strip()
    assert binding.startswith("text:")
    assert "ToolTip.text: text" in "\n".join(lines[ix:ix+6])
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("modelData", {
        "source": {"artist": "Mirami", "title": "Sexualna"},
        "candidate": {"id": "90016", "artist": "Mirami, VovaZilvova", "title": "Sexualna (Original Mix)"}
    })
    component = QQmlComponent(engine)
    component.setData(("import QtQuick\nText { textFormat: Text.PlainText; " + binding + "\n}").encode(), QUrl())
    obj = component.create()
    assert obj is not None, [str(err) for err in component.errors()]
    assert obj.property("text") == "Mirami, VovaZilvova — Sexualna (Original Mix)"
    obj.deleteLater()
