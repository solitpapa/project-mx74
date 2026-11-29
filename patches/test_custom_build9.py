"""Build 9 offline regression: no real catalogue or stream requests."""
from pathlib import Path
from threading import Event, Lock, local
from types import SimpleNamespace
import pytest
from waves import custom_replacements as repl
from waves import download as engine
from waves.waves_ui import backend

def desc(tid="100000101", **changes):
    return {"id": tid, "title": "Fixture One", "artist": "Artist Alpha",
            "duration": 129, "isrc": "", "album": "Fixture One", **changes}

def candidate(**changes):
    return desc("100000102", **changes)

def test_report_source_duration_and_candidate():
    source = repl.descriptor({"id": "100000101", "title": "Fixture One",
                              "artist": "Artist Alpha", "duration": "2:09"})
    assert source["duration"] == 129
    assert repl.match(source, candidate())
    assert repl.match(source, candidate(duration=131))
    assert repl.match(source, candidate(duration=134))
    assert not repl.match(source, candidate(duration=135))

@pytest.mark.parametrize("change", [
    {"title": "Fixture One (Remix)"}, {"artist": "Other Artist"},
    {"duration": 0}, {"duration": 190}, {"id": "100000101"},
    {"title": ""}, {"artist": ""},
])
def test_strict_candidate_rejects_other_recordings(change):
    proposed = candidate()
    proposed.update(change)
    assert not repl.match(desc(), proposed)

def test_isrc_conflict_blocks_even_exact_title():
    assert not repl.match(desc(isrc="USAAA2600001"), candidate(isrc="USAAA2600002"))
    assert repl.match(desc(isrc="USAAA2600001"), candidate(isrc="usaaa2600001"))
    assert repl.match(desc(isrc=""), candidate(isrc="USAAA2600001"))

def test_approvals_are_account_and_playlist_scoped_persistent_and_revocable(tmp_path):
    p = tmp_path / repl.NAME
    assert repl.save(p, "account-a", "playlist-a", desc(), candidate())
    assert repl.get(p, "account-a", "playlist-a")["100000101"]["candidate"] == candidate()
    assert repl.get(p, "account-b", "playlist-a") == {}
    assert repl.get(p, "account-a", "playlist-b") == {}
    assert not repl.save(p, "", "playlist-a", desc(), candidate())
    assert not repl.save(p, "account-a", "playlist-a", desc(), candidate(title="wrong"))
    assert repl.save(p, "account-b", "playlist-b", desc(), candidate())
    assert repl.save(p, "account-a", "playlist-a", desc(), None)
    assert repl.get(p, "account-a", "playlist-a") == {}
    assert repl.get(p, "account-b", "playlist-b")
    assert not list(tmp_path.glob("*.tmp"))

def test_corrupt_and_oversize_store_never_authorizes(tmp_path, monkeypatch):
    p = tmp_path / repl.NAME
    p.write_text("{")
    assert repl.get(p, "a", "p") == {}
    p.write_text("{}")
    monkeypatch.setattr(repl, "MAX_BYTES", 1)
    assert repl.get(p, "a", "p") == {}
    assert not repl.save(p, "a", "p", desc(), candidate())

class FakeTrack(SimpleNamespace):
    pass

def make_dl(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "Track", FakeTrack)
    monkeypatch.setattr(backend.WavesBridge, "_replacement_description",
                        staticmethod(lambda tr: candidate()))
    monkeypatch.setattr(backend, "api_waits_wake_for", lambda _event: None)
    td = backend._TrackedDownload.__new__(backend._TrackedDownload)
    td._tls = local()
    td._track_signals = None
    td._outcome_lock = Lock()
    td.ok_count = td.write_count = td.skip_count = td.fail_count = 0
    td.event_abort = Event()
    td._force_redownload = False
    td._skip_existing_base = True
    td._destination_path = lambda media, template, quality, pos, total: (tmp_path / template / "Fixture One.flac", ".flac")
    td.fn_logger = backend.logger
    td._ownership_of = lambda _tid: None
    td._custom_replacements = {"100000101": {"source": desc(), "candidate": candidate()}}
    old = FakeTrack(id="100000101")
    new = FakeTrack(id="100000102")
    calls = []
    def resolve(tid):
        calls.append(tid)
        assert tid == new.id
        return new
    td.session = SimpleNamespace(track=resolve)
    return td, old, new, calls

def test_approved_alias_preserves_file_and_makes_no_catalogue_call(tmp_path, monkeypatch):
    td, old, new, calls = make_dl(tmp_path, monkeypatch)
    p = tmp_path / "playlist" / "Fixture One.flac"
    p.parent.mkdir()
    p.write_bytes(b"existing")
    stamp = p.stat().st_mtime_ns
    monkeypatch.setattr(engine, "read_item_id", lambda _: new.id)
    monkeypatch.setattr(engine.Download, "item", lambda *a, **kw: pytest.fail("Must not fetch"))
    ok, actual = td.item("playlist", media=old, list_position=55)
    assert ok and actual == p
    assert calls == [] and p.stat().st_mtime_ns == stamp and p.read_bytes() == b"existing"
    assert not hasattr(old, "waves_custom_replacement_id")

def test_approved_missing_uses_new_id_old_ledger_and_original_position(tmp_path, monkeypatch):
    td, old, new, calls = make_dl(tmp_path, monkeypatch)
    seen = []
    def fake_item(self, file_template, *, media, event_stop=None, **kwargs):
        seen.append((media.id, media.waves_identity_id, kwargs["list_position"], kwargs["keep_album"]))
        assert media.waves_custom_replacement
        p, _ = self._destination_path(media, file_template, None, 0, 0)
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(b"replacement")
        return True, p
    monkeypatch.setattr(engine.Download, "item", fake_item)
    assert td.item("playlist", media=old, list_position=55)[0]
    assert calls == ["100000102"]
    assert seen == [("100000102", "100000101", 55, True)]
    assert not hasattr(new, "waves_identity_id")
    assert td.ok_count == 1

def test_unapproved_item_does_not_search_or_substitute(tmp_path, monkeypatch):
    td, old, new, calls = make_dl(tmp_path, monkeypatch)
    td._custom_replacements = {}
    def fake_item(self, file_template, *, media, event_stop=None, **kwargs):
        assert media is old
        p, _ = self._destination_path(media, file_template, None, 0, 0)
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(b"original")
        return True, p
    monkeypatch.setattr(engine.Download, "item", fake_item)
    assert td.item("playlist", media=old)[0]
    assert calls == []

def test_replacement_lookup_failure_does_not_fetch_or_retry(tmp_path, monkeypatch):
    td, old, new, calls = make_dl(tmp_path, monkeypatch)
    def fail(tid):
        calls.append(tid)
        raise RuntimeError("mock unavailable")
    td.session.track = fail
    monkeypatch.setattr(engine.Download, "item", lambda *a, **kw: pytest.fail("No retry or fallback"))
    assert td.item("playlist", media=old) == (False, "")
    assert calls == [new.id]
    assert td.fail_count == 1

def test_refreshed_candidate_mismatch_is_not_downloaded(tmp_path, monkeypatch):
    td, old, new, calls = make_dl(tmp_path, monkeypatch)
    monkeypatch.setattr(backend.WavesBridge, "_replacement_description",
                        staticmethod(lambda tr: candidate(title="Fixture One (Remix)")))
    monkeypatch.setattr(engine.Download, "item", lambda *a, **kw: pytest.fail("Wrong recording"))
    assert td.item("playlist", media=old) == (False, "")
    assert calls == [new.id] and td.fail_count == 1

def test_actual_item_id_alias_and_ui_controls():
    media = SimpleNamespace(id="100000101", waves_custom_replacement_id="100000102")
    assert engine._waves_owned_ids(media) == {"100000101", "100000102"}
    qml = (Path(backend.__file__).parent / "qml" / "Main.qml").read_text()
    assert "FIND REPLACEMENTS" in qml and "DOWNLOAD APPROVED" in qml
    assert "tracks processed" in qml
    assert "waves.approveReplacement" in qml
    assert "waves.cancelReplacementSearch" in qml

def test_refusal_diagnostics_distinguish_metadata_and_stream():
    from waves import missing_tracks
    td = backend._TrackedDownload.__new__(backend._TrackedDownload)
    td._tls = local()
    error = RuntimeError("secret body must not enter report")
    error.response = SimpleNamespace(status_code=404)
    td._custom_refusal_reason("Catalogue metadata", error)
    row = {"status": "unavailable", "refusal_reason": td._tls.custom_refusal_reason}
    assert "Catalogue metadata: RuntimeError (HTTP 404)" in missing_tracks.row_cells(row)[0]
    assert "secret body" not in missing_tracks.row_cells(row)[0]
    td._custom_refusal_reason("Playback stream", error)
    row["refusal_reason"] = td._tls.custom_refusal_reason
    assert "Playback stream" in missing_tracks.row_cells(row)[0]


def fixture_two_pair():
    return (
        repl.descriptor({"id": "100000103", "title": "Fixture Two",
                         "artist": "Artist Beta, Artist Gamma", "duration": "9:30",
                         "album": "Compilation A"}),
        repl.descriptor({"id": "100000104", "title": "Fixture Two (Original Mix)",
                         "artist": "Artist Beta, Artist Gamma", "duration": 570,
                         "album": "Compilation B"}),
    )


def test_fixture_two_report_regression_and_full_credits():
    source, target = fixture_two_pair()
    assert repl.match(source, target)
    assert repl.search_query(source) == "Fixture Two Artist Beta"
    assert repl.match(source, {**target, "artist": "Artist Gamma, Artist Beta"})
    assert repl.match(source, {**target, "title": "Fixture Two [Original Version]"})
    for title in ("Fixture Two (Radio Edit)", "Fixture Two (Extended Mix)",
                  "Fixture Two (Mix Cut)", "Fixture Two (Artist Gamma Remix)", "Fixture Two (Live)"):
        assert not repl.match(source, {**target, "title": title})
    assert repl.match(source, {**target, "artist": "Artist Beta"})
    assert repl.review_level(source, {**target, "artist": "Artist Beta"}) == 1
    assert repl.match(source, {**target, "duration": 573})
    assert not repl.match(source, {**target, "duration": 576})
    assert not repl.match({**source, "isrc": "GBAAA0600001"},
                          {**target, "isrc": "GBBBB0600002"})
    assert repl.search_query(target) == "Fixture Two Artist Beta"


def test_fixture_two_catalogue_search_includes_candidate_11_through_20(tmp_path, monkeypatch):
    source, target = fixture_two_pair()
    calls, emitted = [], []
    wrong = [{**target, "id": str(1000 + i), "title": "Fixture Two (Radio Edit)"}
             for i in range(12)]
    def search(query, **kwargs):
        calls.append((query, kwargs["limit"]))
        return {"tracks": wrong + [target]}
    session = SimpleNamespace(search=search)
    bridge = SimpleNamespace(
        _replacement_scope=lambda qid: ("a", "p"),
        _replacement_busy=False, _queue=[], _logged_in=True,
        _missing_rows=lambda qid: ([{**source, "status": "unavailable", "kind": "track"}], 1),
        _replacement_path=lambda: tmp_path / repl.NAME,
        tidal=SimpleNamespace(session=session),
        threadpool=SimpleNamespace(start=lambda fn: fn()),
        _replacement_description=lambda track: track,
        _emit_from_worker=lambda signal, value: emitted.append((signal, value)),
    )
    monkeypatch.setattr(backend, "Worker", lambda fn: fn)
    monkeypatch.setattr(backend, "api_waits_wake_for", lambda event: None)
    backend.WavesBridge.findReplacements(bridge, 9, 0)
    assert calls == [("Fixture Two Artist Beta", 20)]
    assert len(emitted) == 1
    rows = emitted[0][1][3]
    assert [r["candidate"]["id"] for r in rows] == ["100000104"]
    assert not rows[0]["approved"]
    assert not (tmp_path / repl.NAME).exists()


def test_collection_accounting_distinguishes_positions_and_files(tmp_path):
    # Synthetic accounting example.
    media = [SimpleNamespace(id=str(i)) for i in range(1108)]
    media.extend(media[:16])
    paths = [tmp_path / f"{i}.flac" for i in range(1097)]
    paths.extend(paths[:16])
    result = engine._custom_collection_counts(media, paths)
    assert result == {"positions": 1124, "known_ids": 1124, "unique_ids": 1108,
                      "duplicate_id_positions": 16, "returned_paths": 1113,
                      "unique_paths": 1097, "shared_path_positions": 16,
                      "positions_without_path": 11, "destination_dirs": 1}
    # Different catalogue IDs can also share a path, so don't conflate the two.
    media = [SimpleNamespace(id="one"), SimpleNamespace(id="two")]
    result = engine._custom_collection_counts(media, [paths[0], paths[0]])
    assert result["duplicate_id_positions"] == 0
    assert result["shared_path_positions"] == 1
    assert not paths[0].exists()  # accounting does not create or scan files


def test_queue_ledger_artist_snapshot_and_registry_fallback():
    emitted = []
    bridge = SimpleNamespace(
        _queue_item=lambda qid: {"qid": qid},
        _job_tracks={42: {
            "a": {"id": "a", "title": "Fixture Two", "artist": "Artist Beta, Artist Gamma", "status": "unavailable"},
            "b": {"id": "b", "title": "Other", "artist": "Other Artist", "status": "skipped"},
        }},
        _job_owned={}, _job_fetched={},
        queueTracksLoaded=SimpleNamespace(emit=lambda qid, rows: emitted.append(rows)),
    )
    backend.WavesBridge._merge_queue_tracks(bridge, 42, [
        {"id": "a", "num": 1, "title": "Fixture Two", "artist": ""},
        {"id": "c", "num": 2, "title": "Song", "artist": "Full Credit, Guest"},
        {"id": "a", "num": 3, "title": "Fixture Two", "artist": "Artist Beta, Artist Gamma"},
    ])
    assert [row["artist"] for row in emitted[-1]] == [
        "Artist Beta, Artist Gamma", "Full Credit, Guest", "Artist Beta, Artist Gamma", "Other Artist"]
    assert [row["status"] for row in emitted[-1]] == ["unavailable", "pending", "unavailable", "skipped"]
    backend.WavesBridge._merge_queue_tracks(bridge, 42, [])
    assert {r["id"]: r["artist"] for r in emitted[-1]} == {
        "a": "Artist Beta, Artist Gamma", "b": "Other Artist"}


def test_queue_skip_event_keeps_full_credits(monkeypatch):
    events = []
    dl = backend._TrackedDownload.__new__(backend._TrackedDownload)
    dl._outcome_lock = Lock()
    dl.ok_count = dl.skip_count = 0
    dl._track_signals = SimpleNamespace(track_event=SimpleNamespace(emit=events.append))
    monkeypatch.setattr(backend, "name_builder_title", lambda media: media.name)
    monkeypatch.setattr(backend, "_track_detail", lambda media: {"artist": "Artist Beta, Artist Gamma"})
    track = SimpleNamespace(id="100000103", name="Fixture Two", duration=570, track_num=1, volume_num=1)
    dl._emit_skip(track, {"kind": "destination", "pos": 435})
    assert events[0]["artist"] == "Artist Beta, Artist Gamma"
    assert events[0]["pos"] == 435 and events[0]["status"] == "skipped"


def test_fixture_three_review_keeps_both_credit_variants():
    source = repl.descriptor({"id": "100000105", "title": "Fixture Three",
                              "artist": "Artist Delta", "duration": "3:16", "album": "Fixture Three"})
    # Synthetic candidate IDs, credits and durations.
    solo = repl.descriptor({"id": "9001", "title": "Fixture Three",
                            "artist": "Artist Delta", "duration": "3:13", "album": "Album C"})
    guest = dict(solo, id="9002", artist="Artist Delta, Guest Epsilon")
    assert repl.match(source, solo) and repl.match(source, guest)
    assert repl.match(guest, source)
    assert repl.review_note(source, solo).startswith("LIKELY MATCH")
    assert repl.review_note(source, guest).startswith("POSSIBLE MATCH")
    assert "credits differ" in repl.review_note(source, guest)
    assert "duration -3s" in repl.review_note(source, guest)
    assert repl.rank(source, solo) < repl.rank(source, guest)
    assert not repl.match(source, dict(guest, title="Fixture Three (Guest Remix)", duration=329))
    assert not repl.match(source, dict(guest, artist="Unrelated Artist"))
    assert not repl.match(source, dict(guest, duration=190))
    assert not repl.match(dict(source, isrc="PLAAA1100001"), dict(guest, isrc="PLAAA1100002"))


def test_fixture_three_both_choices_are_manual_and_switchable(tmp_path, monkeypatch):
    source = repl.descriptor({"id": "100000105", "title": "Fixture Three", "artist": "Artist Delta", "duration": 196})
    solo = dict(source, id="9001", duration=193)
    guest = dict(solo, id="9002", artist="Artist Delta, Guest Epsilon")
    calls, emitted = [], []
    def search(query, **kwargs):
        calls.append((query, kwargs["limit"]))
        return {"tracks": [guest, solo]}
    session = SimpleNamespace(search=search)
    p = tmp_path / repl.NAME
    bridge = SimpleNamespace(
        _replacement_scope=lambda qid: ("a", "p"),
        _replacement_busy=False, _queue=[], _logged_in=True,
        _missing_rows=lambda qid: ([{**source, "status": "unavailable", "kind": "track"}], 1),
        _replacement_path=lambda: p, tidal=SimpleNamespace(session=session),
        threadpool=SimpleNamespace(start=lambda fn: fn()),
        _replacement_description=lambda track: track,
        _emit_from_worker=lambda signal, value: emitted.append(value),
        replacementResults=SimpleNamespace(emit=lambda *args: None),
    )
    monkeypatch.setattr(backend, "Worker", lambda fn: fn)
    monkeypatch.setattr(backend, "api_waits_wake_for", lambda event: None)
    backend.WavesBridge.findReplacements(bridge, 9, 0)
    assert calls == [("Fixture Three Artist Delta", 20)]
    rows = emitted[0][3]
    assert [row["candidate"]["id"] for row in rows] == ["9001", "9002"]
    assert not any(row["approved"] for row in rows)
    assert not p.exists()
    backend.WavesBridge._on_replacement_ready(bridge, emitted[0])
    assert backend.WavesBridge.approveReplacement(bridge, 9, source["id"], "9002", True)
    assert repl.get(p, "a", "p")[source["id"]]["candidate"]["id"] == "9002"
    assert backend.WavesBridge.approveReplacement(bridge, 9, source["id"], "9001", True)
    assert repl.get(p, "a", "p")[source["id"]]["candidate"]["id"] == "9001"
    assert backend.WavesBridge.approveReplacement(bridge, 9, source["id"], "9001", False)
    assert repl.get(p, "a", "p") == {}
