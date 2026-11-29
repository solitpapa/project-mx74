"""Offline cache behavior: successful synced hits only; no new traffic."""
import pytest
from waves import lyrics


@pytest.fixture(autouse=True)
def clear():
    with lyrics._custom_cache_lock:
        lyrics._custom_cache.clear()
    yield
    with lyrics._custom_cache_lock:
        lyrics._custom_cache.clear()


def test_same_recording_reuses_synced_result(monkeypatch):
    calls = []
    def fetch(*args):
        calls.append(args)
        return "[00:01] line", "line"
    monkeypatch.setattr(lyrics, "fetch_lrclib_lyrics", fetch)
    f = lyrics.fetch_lrclib_lyrics_cached
    args = (object(), "Artist", "Title", "Album", 180, "Title")
    assert f(*args) == f(*args) == ("[00:01] line", "line")
    assert len(calls) == 1
    assert f(*args[:-2], 181, "Title") == ("[00:01] line", "line")
    assert len(calls) == 2


@pytest.mark.parametrize("answer", [("", ""), ("", "plain")])
def test_misses_and_plain_do_not_prevent_later_lookup(monkeypatch, answer):
    results = iter([answer, ("synced", "plain")])
    monkeypatch.setattr(lyrics, "fetch_lrclib_lyrics", lambda *a: next(results))
    args = (object(), "A", "T", "AL", 100)
    assert lyrics.fetch_lrclib_lyrics_cached(*args) == answer
    assert lyrics.fetch_lrclib_lyrics_cached(*args) == ("synced", "plain")


def test_expiration_and_lru(monkeypatch):
    now = [0.]
    monkeypatch.setattr(lyrics, "_custom_clock", lambda: now[0])
    monkeypatch.setattr(lyrics, "_CUSTOM_CACHE_MAX", 2)
    calls = []
    def fetch(*args):
        calls.append(args[2])
        return "synced", ""
    monkeypatch.setattr(lyrics, "fetch_lrclib_lyrics", fetch)
    def f(t):
        return lyrics.fetch_lrclib_lyrics_cached(object(), "A", t, "AL", 100)
    f("1"); f("2"); f("1"); f("3"); f("2")
    assert calls == ["1", "2", "3", "2"]
    assert len(lyrics._custom_cache) == 2
    now[0] = 3601
    f("2")
    assert calls[-2:] == ["2", "2"]


def test_large_response_not_retained(monkeypatch):
    monkeypatch.setattr(lyrics, "fetch_lrclib_lyrics", lambda *a: ("x"*40000, ""))
    assert len(lyrics.fetch_lrclib_lyrics_cached(object(), "A", "T", "AL", 100)[0]) == 40000
    assert not lyrics._custom_cache
