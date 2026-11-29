"""Build 7 regression tests; no network or account credentials."""
import base64
import random
from types import SimpleNamespace
import pytest
from waves.waves_ui.backend import _CustomTrackRollup, _delivered_rollup, _custom_track_rollup
from waves.waves_ui.manifest import normalize_numbered_dash_urls, overgenerated_tail_urls

def manifest(repeats, n, template="https://media.invalid/seg-$Number$.mp4?sig=fixture"):
    timeline = "".join(f'<S d="1" r="{r}"/>' for r in repeats)
    xml = f'<MPD><Period><AdaptationSet><Representation><SegmentTemplate initialization="https://media.invalid/init.mp4" media="{template}" startNumber="7"><SegmentTimeline>{timeline}</SegmentTimeline></SegmentTemplate></Representation></AdaptationSet></Period></MPD>'
    urls = ["https://media.invalid/init.mp4"] + [template.replace("$Number$", str(7+i)) for i in range(n)]
    return SimpleNamespace(manifest=base64.b64encode(xml.encode()).decode(), manifest_mime_type="application/dash+xml", urls=urls)

@pytest.mark.parametrize("repeats,n,want", [([2,3,0],7,8), ([0],2,1), ([3,0],5,5), ([5],6,6), ([1,1,1],4,6)])
def test_manifest_explicit_counts(repeats,n,want):
    sm = manifest(repeats,n)
    got = normalize_numbered_dash_urls(sm,sm.urls)
    assert len(got) == want+1
    assert got == ["https://media.invalid/init.mp4"] + [f"https://media.invalid/seg-{7+i}.mp4?sig=fixture" for i in range(want)]
    assert overgenerated_tail_urls(sm,got) == 0
    assert len(sm.urls) == n+1

def test_manifest_unproven_prefix_not_extended():
    sm = manifest([2,3,0],7)
    sm.urls[-1] = "https://other.invalid/unknown"
    assert normalize_numbered_dash_urls(sm,sm.urls) is sm.urls
    assert overgenerated_tail_urls(sm,sm.urls) == -1

@pytest.mark.parametrize("repeats", [[-1], [20000]])
def test_manifest_unbounded_not_extended(repeats):
    sm=manifest(repeats,2)
    assert normalize_numbered_dash_urls(sm,sm.urls) is sm.urls

@pytest.mark.parametrize("n", [25000,50000])
def test_rollup_large_with_retry_and_quality_reversal(n):
    reg={}
    state=_CustomTrackRollup(reg)
    for i in range(n):
        tid=str(i)
        for row in ({"status":"running","fpct":20}, {"status":"running","fpct":70},
                    {"status":"done","quality":"LOSSLESS"}):
            old=reg.get(tid)
            reg[tid]=row
            state.apply(tid,old,row)
    assert state.finish == pytest.approx(n)
    assert state.consumed == n
    assert not state.running
    assert state.delivered()==_delivered_rollup(reg)
    for i in range(100):
        tid=str(i)
        old=reg[tid]
        row={"status":"running","fpct":10,"quality":"HI-RES","pct":33}
        reg[tid]=row
        state.apply(tid,old,row)
    assert state.consumed == n-100
    assert len(state.running)==100
    assert state.finish == pytest.approx(n-90)
    assert state.delivered()==_delivered_rollup(reg)
    for i in range(100):
        tid=str(i)
        old=reg[tid]
        reg[tid]={"status":"done","quality":"LOSSLESS"}
        state.apply(tid,old,reg[tid])
    assert state.delivered()==("LOSSLESS",[])
    assert state.consumed==n

def test_rollup_random_oracle_and_registry_replacement():
    rng=random.Random(71)
    reg={}
    bridge=SimpleNamespace(_custom_track_rollups={})
    state=_custom_track_rollup(bridge,1,reg)
    for i in range(3000):
        tid=str(rng.randrange(200))
        old=reg.get(tid)
        row={"status":rng.choice(["queued","running","done","failed","cancelled","unavailable","skipped"]),
             "quality":rng.choice(["","LOSSLESS","HI-RES"]), "fpct":rng.randrange(101)}
        reg[tid]=row
        state.apply(tid,old,row)
        if i%37==0:
            assert state.delivered()==_delivered_rollup(reg)
            assert state.finish==pytest.approx(sum(_CustomTrackRollup.contribution(r)[0] for r in reg.values()))
            assert state.running=={t for t,r in reg.items() if r["status"]=="running"}
            assert state.consumed==sum(r["status"] in ("done","failed","cancelled","unavailable","skipped") for r in reg.values())
    new={"a":{"status":"queued"}}
    assert _custom_track_rollup(bridge,1,new).consumed==0
    assert _custom_track_rollup(bridge,1,new).reg is new
