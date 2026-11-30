"""B16 offline tests: no account, media, stream, or internet requests."""
from types import SimpleNamespace
import pytest
from waves import custom_replacements as repl
from waves.waves_ui import backend

def source(id="101", **kw):
    return dict(id=id, title="Echoes (Extended Mix)", artist="Refuse", duration=271,
                isrc="AAABC2600001", album="Original", **kw)

def candidate(id="201", **kw):
    out = dict(source(), id=id, album="New album")
    out.update(kw)
    return out

@pytest.mark.parametrize("changes", [
    {"title": "Echoes (Radio Edit)"},
    {"duration": 230},
    {"isrc": "BBABC2600002"},
    {"artist": "Different Artist"},
    {"title": "Another track", "artist": "Another act"},
])
def test_manual_metadata_mismatch_is_reviewable_but_never_auto_approved(tmp_path, changes):
    s, c = source(), candidate(**changes)
    p = tmp_path / repl.NAME
    assert not repl.match(s, c)
    assert repl.manual_eligible(s, c)
    assert "MANUAL REVIEW" in repl.manual_note(s, c)
    assert not repl.save(p, "a", "p", s, c)
    assert repl.save(p, "a", "p", s, c, manual=True)
    approval = repl.get(p, "a", "p")[s["id"]]
    assert approval["manual"] is True
    assert approval["candidate"] == c
    assert repl.approval_valid(approval, c)
    assert not repl.approval_valid(approval, dict(c, title="Changed after approval"))
    assert not repl.approval_valid(approval, dict(c, id="999"))
    assert repl.get(p, "other-account", "p") == {}
    assert repl.get(p, "a", "other-playlist") == {}

@pytest.mark.parametrize("changes", [
    {"id": "101"}, {"id": ""}, {"id": "https://evil.example/track/1"},
    {"title": ""}, {"artist": ""},
])
def test_manual_invalid_identity_never_approved(tmp_path, changes):
    c = candidate()
    c.update(changes)
    assert not repl.manual_eligible(source(), c)
    assert not repl.save(tmp_path / repl.NAME, "a", "p", source(), c, manual=True)

def test_unknown_source_duration_does_not_block_manual_approval(tmp_path):
    s, c = dict(source(), duration=0), candidate()
    assert not repl.match(s, c)
    assert repl.manual_eligible(s, c)
    assert "duration unknown" in repl.manual_note(s, c)
    assert repl.save(tmp_path / repl.NAME, "a", "p", s, c, manual=True)

def test_manual_approval_switch_and_revoke_with_legacy_store(tmp_path):
    p = tmp_path / repl.NAME
    s, auto, manual = source(), candidate(), candidate("202", duration=220)
    assert repl.save(p, "a", "p", s, auto)
    assert "manual" not in repl.get(p, "a", "p")[s["id"]]
    assert repl.save(p, "a", "p", s, manual, manual=True)
    assert repl.get(p, "a", "p")[s["id"]]["candidate"] == manual
    assert repl.save(p, "a", "p", s, auto)
    assert "manual" not in repl.get(p, "a", "p")[s["id"]]
    assert repl.save(p, "a", "p", s, None)
    assert repl.get(p, "a", "p") == {}

def bridge_fixture(tmp_path, monkeypatch, sources, session):
    emitted = []
    results = []
    scope = ["account", "playlist"]
    b = SimpleNamespace(
        _replacement_scope=lambda qid: tuple(scope) if qid == 9 else None,
        _replacement_busy=False, _queue=[], _logged_in=True,
        _missing_rows=lambda qid: ([dict(s, status="unavailable", kind="track") for s in sources], 1),
        _replacement_path=lambda: tmp_path / repl.NAME,
        tidal=SimpleNamespace(session=session),
        _job_tracks={9: {}},
        threadpool=SimpleNamespace(start=lambda fn: fn()),
        _replacement_description=lambda track: track if isinstance(track, dict) else track.descriptor,
        _emit_from_worker=lambda signal, payload: emitted.append(payload),
        replacementResults=SimpleNamespace(emit=lambda *args: results.append(args)),
    )
    monkeypatch.setattr(backend, "Worker", lambda fn: fn)
    monkeypatch.setattr(backend, "api_waits_wake_for", lambda event: None)
    return b, emitted, results, scope

def run(b, emitted, *args):
    backend.WavesBridge.findReplacements(b, *args)
    assert emitted
    payload = emitted.pop(0)
    backend.WavesBridge._on_replacement_ready(b, payload)
    return payload[3]

def test_manual_search_all_results_warning_and_explicit_selection(tmp_path, monkeypatch):
    s = source()
    choices = [candidate(str(200+i), title="Different " + str(i), duration=230+i) for i in range(20)]
    calls = []
    def search(query, **kw):
        calls.append((query, kw["limit"]))
        return {"tracks": choices}
    b, emitted, _, _ = bridge_fixture(tmp_path, monkeypatch, [s], SimpleNamespace(search=search))
    rows = run(b, emitted, 9, 0, "101", "Echoes different")
    assert calls == [("Echoes different", 20)]
    assert len(rows) == 20
    assert {r["candidate"]["id"] for r in rows} == {c["id"] for c in choices}
    assert all(r["manualOverride"] and not r["approved"] for r in rows)
    assert not backend.WavesBridge.approveReplacement(b, 9, "101", "201", True)
    assert backend.WavesBridge.approveManualReplacement(b, 9, "101", "201", True)
    assert repl.get(tmp_path / repl.NAME, "account", "playlist")["101"]["manual"]
    assert not backend.WavesBridge.approveManualReplacement(b, 9, "101", "202", False)
    assert backend.WavesBridge.approveManualReplacement(b, 9, "101", "201", False)

def test_manual_link_different_id_or_explicitly_unavailable_rejected(tmp_path, monkeypatch):
    calls = []
    def track(tid):
        calls.append(tid)
        return candidate("999")
    b, emitted, _, _ = bridge_fixture(tmp_path, monkeypatch, [source()], SimpleNamespace(track=track))
    rows = run(b, emitted, 9, 0, "101", "https://tidal.com/track/201/u")
    assert calls == ["201"]
    assert not rows[0]["candidate"]
    assert not backend.WavesBridge.approveManualReplacement(b, 9, "101", "999", True)
    b.tidal.session.track = lambda tid: SimpleNamespace(descriptor=candidate(tid, duration=220), allow_streaming=False)
    rows = run(b, emitted, 9, 0, "101", "https://tidal.com/track/201/u")
    assert rows[0]["candidate"]["id"] == "201"
    assert rows[0]["blocked"]
    assert not backend.WavesBridge.approveManualReplacement(b, 9, "101", "201", True)

def test_scope_and_previous_candidate_remain_available_after_other_track_search(tmp_path, monkeypatch):
    s1, s2 = source(), dict(source("102"), title="Other")
    c1, c2 = candidate("201", duration=230), candidate("202", title="Other")
    calls = []
    def track(tid):
        calls.append(tid)
        return c1 if tid == "201" else c2
    b, emitted, _, scope = bridge_fixture(tmp_path, monkeypatch, [s1, s2], SimpleNamespace(track=track))
    snap = backend.WavesBridge.replacementSnapshot(b, 9)
    assert [r["id"] for r in snap["sources"]] == ["101", "102"]
    assert not calls
    run(b, emitted, 9, 0, "101", "201")
    run(b, emitted, 9, 0, "102", "202")
    assert backend.WavesBridge.approveManualReplacement(b, 9, "101", "201", True)
    assert backend.WavesBridge.approveReplacement(b, 9, "102", "202", True)
    assert calls == ["201", "202"]
    backend.WavesBridge.cancelReplacementSearch(b)
    snap = backend.WavesBridge.replacementSnapshot(b, 9)
    assert set(snap["approved"]) == {"101", "102"}
    assert backend.WavesBridge.approveManualReplacement(b, 9, "101", "201", False)
    assert calls == ["201", "202"]
    scope[0] = "different"
    assert not backend.WavesBridge.approveReplacement(b, 9, "102", "202", False)
    assert backend.WavesBridge.replacementSnapshot(b, 9)["approved"] == {}

def test_auto_search_remains_strict_and_single_track_scope(tmp_path, monkeypatch):
    s1, s2 = source(), source("102")
    wrong = candidate("201", duration=300)
    right = candidate("202")
    calls = []
    def search(query, **kw):
        calls.append(query)
        return {"tracks": [wrong, right]}
    b, emitted, _, _ = bridge_fixture(tmp_path, monkeypatch, [s1,s2], SimpleNamespace(search=search))
    rows = run(b, emitted, 9, 0, "102", "")
    assert len(calls) == 1
    assert len(rows) == 1 and rows[0]["source"]["id"] == "102"
    assert rows[0]["candidate"]["id"] == "202"
    assert not rows[0]["manualOverride"]
    assert not backend.WavesBridge.approveManualReplacement(b, 9, "102", "201", True)

def test_manual_choice_survives_auto_refresh_on_same_track(tmp_path, monkeypatch):
    s, strict, loose = source(), candidate("202"), candidate("201", duration=220)
    session = SimpleNamespace(track=lambda tid: loose, search=lambda *a, **k: {"tracks": [strict]})
    b, emitted, _, _ = bridge_fixture(tmp_path, monkeypatch, [s], session)
    run(b, emitted, 9, 0, "101", "201")
    run(b, emitted, 9, 0)
    assert backend.WavesBridge.approveManualReplacement(b, 9, "101", "201", True)
    assert backend.WavesBridge.approveReplacement(b, 9, "101", "202", True)


def test_invalid_manual_url_never_contacts_arbitrary_host(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("Invalid URL must not make any catalogue request")
    b, emitted, _, _ = bridge_fixture(tmp_path, monkeypatch, [source()],
                                      SimpleNamespace(track=fail, search=fail))
    rows = run(b, emitted, 9, 0, "101", "https://tidal.com.evil.example/track/201")
    assert len(rows) == 1
    assert not rows[0]["candidate"]
    assert "Invalid official TIDAL track link" in rows[0]["note"]

def test_manual_metadata_lookup_works_with_incomplete_original(tmp_path, monkeypatch):
    s, c = dict(source(), duration=0, artist=""), candidate()
    calls = []
    def track(tid):
        calls.append(tid)
        return c
    b, emitted, _, _ = bridge_fixture(tmp_path, monkeypatch, [s], SimpleNamespace(track=track))
    rows = run(b, emitted, 9, 0, "101", "201")
    assert calls == ["201"]
    assert rows[0]["candidate"] == c and rows[0]["manualOverride"]
    assert backend.WavesBridge.approveManualReplacement(b, 9, "101", "201", True)
    assert repl.get(tmp_path / repl.NAME, "account", "playlist")["101"]["candidate"] == c
