"""Offline regression checks for job-local album cache and browse snapshots."""
from collections import OrderedDict
from threading import Lock
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from waves import download as engine
from waves.download import Download
from waves.waves_ui import backend
from tidalapi.exceptions import ObjectNotFound


def make_download():
    d=Download.__new__(Download)
    d._custom_album_cache=OrderedDict()
    d._custom_album_lock=Lock()
    d.fn_logger=MagicMock()
    d.session=MagicMock()
    d.session.country_code="PL"
    d.session.user.id="user"
    d.session.track.side_effect=lambda tid: SimpleNamespace(id=tid,album=SimpleNamespace(id="album"))
    d.session.album.side_effect=lambda aid: SimpleNamespace(id=aid, name="full", release_date="2020")
    return d


def test_album_reuse_does_not_cache_tracks_or_availability():
    d=make_download()
    a=d._track_with_album(SimpleNamespace(id=1))
    a.album.name="mutated"
    b=d._track_with_album(SimpleNamespace(id=2))
    assert b.album.name=="full"
    assert d.session.track.call_count==2
    assert d.session.album.call_count==1
    assert a.album is not b.album
    d.session.country_code="ES"
    assert d._track_with_album(SimpleNamespace(id=3)).album.name=="full"
    assert d.session.album.call_count==2


def test_expired_album_is_refetched(monkeypatch):
    d=make_download()
    now=[0.]
    monkeypatch.setattr(engine.time,"monotonic",lambda:now[0])
    for i,t in enumerate([0,299,301]):
        now[0]=t
        d._track_with_album(SimpleNamespace(id=i))
    assert d.session.track.call_count==3
    assert d.session.album.call_count==2


def test_missing_album_does_not_repeat_track_or_cache_failure(monkeypatch):
    d=make_download()
    # Use a local exception double so this test does not rely on the
    # external library's constructor details.
    class Gone(Exception): pass
    monkeypatch.setattr(engine,"ObjectNotFound",Gone)
    monkeypatch.setattr(engine,"name_builder_item",lambda m:"track")
    d.session.album.side_effect=Gone
    assert d._track_with_album(SimpleNamespace(id=1)).album.id=="album"
    assert d._track_with_album(SimpleNamespace(id=2)).album.id=="album"
    assert d.session.track.call_count==d.session.album.call_count==2
    assert not d._custom_album_cache
    d.session.track.side_effect=Gone
    with pytest.raises(Gone):
        d._track_with_album(SimpleNamespace(id=3))
    assert d.session.album.call_count==2


def test_non_404_album_failure_is_not_swallowed():
    d=make_download()
    d.session.album.side_effect=RuntimeError("simulated rate limit")
    with pytest.raises(RuntimeError):
        d._track_with_album(SimpleNamespace(id=1))
    assert not d._custom_album_cache


def test_page_cache_gate_during_download_only(monkeypatch):
    b=SimpleNamespace(_custom_page_save_gate=Lock(), _custom_page_save_last=None, _live_qids={1})
    impl=MagicMock()
    monkeypatch.setattr(backend.WavesBridge,"_save_page_cache_impl",impl)
    now=[0.]
    monkeypatch.setattr(backend.time,"monotonic",lambda:now[0])
    save=lambda: backend.WavesBridge._save_page_cache(b)
    save()
    now[0]=1
    save()
    assert impl.call_count==1
    now[0]=5
    with b._custom_page_save_gate:
        save()
    assert impl.call_count==1
    save()
    assert impl.call_count==2
    b._live_qids.clear()
    save(); save()
    assert impl.call_count==4
