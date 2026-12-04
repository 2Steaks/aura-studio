"""Phase 3: windowed rendering, endless cycles, streaming player, transitions, repetition."""
import copy
import json
from pathlib import Path

import numpy as np
import pytest

from soundscape.manifest import validate
from soundscape.render.analysis import EnvelopeTracker, repetition_scan
from soundscape.render.assets import Catalogue
from soundscape.render.engine import Engine
from soundscape.render.stream import Player, evaluate

ROOT = Path(__file__).resolve().parent.parent
SR = 16000


FIXTURES = {"woodland": "tests/fixtures/woodland-synthetic.json",            # frozen synthesised pieces exercise the synthesis engine
            "woodland-endless": "tests/fixtures/woodland-endless-synthetic.json",
            "rainfall": "tests/fixtures/rainfall-synthetic.json"}   # frozen synthesised woodland (rev 6) exercises the synthesis engine


def load(name="woodland"):
    return json.loads((ROOT / FIXTURES.get(name, f"examples/{name}/manifest.json")).read_text())


def short_cycle(m, cycle=120):
    """Scale an endless manifest's cycle down for fast tests."""
    m = copy.deepcopy(m)
    k = cycle / m["duration"]["cycle_seconds"]
    m["duration"]["cycle_seconds"] = cycle
    for ph in m["evolution"]["phases"]:
        ph["start_s"] *= k
        ph["end_s"] *= k
        for mod in ph.get("modulations", []):
            mod["ramp_s"] *= k
    return m


@pytest.mark.needs_audio
@pytest.mark.parametrize("name", ["woodland", "woodland-endless"])
def test_windows_join_exactly(name):
    """Rendering in windows gives the same samples as one big window (stateless windows)."""
    m = load(name)
    one, _ = Engine(m, sample_rate=SR).render_window(30, 75)
    e = Engine(m, sample_rate=SR)
    parts = [e.render_window(a, a + 15)[0] for a in (30, 45, 60)]
    assert np.max(np.abs(np.concatenate(parts) - one)) < 1e-9 * np.max(np.abs(one))


@pytest.mark.needs_audio
def test_endless_cycles_vary_but_keep_structure():
    m = short_cycle(load("woodland-endless"))
    e = Engine(m, sample_rate=SR)
    ev = e.events_between(0, 360)["event-leaf-drips"]
    per = [[x.onset_s - c * 120 for x in ev if c * 120 <= x.onset_s < (c + 1) * 120] for c in range(3)]
    assert all(len(p) > 10 for p in per)
    assert per[0][:5] != per[1][:5] != per[2][:5]


@pytest.mark.needs_audio
def test_min_gap_across_cycle_boundary():
    m = short_cycle(load("woodland-endless"))
    e = Engine(m, sample_rate=SR)
    gusts = [x.onset_s for x in e.events_between(0, 1200)["event-canopy-gusts"]]
    assert all(b - a >= 35 - 1e-6 for a, b in zip(gusts, gusts[1:]))


def test_endless_seam_validator():
    m = load("woodland-endless")
    m["evolution"]["phases"][-1]["modulations"][0]["to"] = 2.0   # robin never returns to baseline
    rep = validate(m)
    assert any("seam will jump" in i.message for i in rep.warnings)


@pytest.mark.needs_audio
def test_player_resume_is_sample_exact():
    m = short_cycle(load("rainfall"))
    p = Player(m, sample_rate=SR)
    a = [p.read(10) for _ in range(3)]
    q = Player.resume(m, {**p.state(), "position_s": 10.0})
    b = [q.read(10) for _ in range(2)]
    assert np.array_equal(np.concatenate(a[1:]), np.concatenate(b))
    with pytest.raises(ValueError):
        Player.resume(load("woodland-endless"), p.state())


@pytest.mark.needs_audio
def test_player_long_session_stays_stable():
    m = short_cycle(load("woodland-endless"))
    p = Player(m, sample_rate=SR)
    for _ in range(16):                       # 4 cycles of 120 s
        p.read(30)
    s = p.summary()
    assert abs(s["integrated_lufs"] - m["mix"]["target_integrated_lufs"]) < 1.0
    assert s["max_true_peak_dbtp"] <= m["mix"]["max_true_peak_dbtp"]
    assert len(s["cycle_seam_deltas_lu"]) == 3 and s["cycle_seam_excess_lu"] is not None
    assert s["repetition"]["near_repeats"] == []
    checks = {c["id"]: c["status"] for c in evaluate(m, s)}
    assert checks["integrated-loudness"] == "pass" and checks["no-repetition"] == "pass"


@pytest.mark.needs_audio
def test_recorded_phrases_spread_across_pool():
    from soundscape.render.engine import Engine
    m = load("woodland")
    e = Engine(m, sample_rate=SR)
    lid = "event-blackbird"
    res = e.used[lid][0][1]
    if res.method != "recording":
        pytest.skip("no blackbird recordings catalogued")
    evs = e.events_between(0, 300)[lid]
    picks = [id(e._phrase_for(e.layers[lid], res, x)[1]) for x in evs]
    pool = len(e._phrase_pool(e.layers[lid], res))
    k = min(pool - 1, max(m["layers"][7]["variation"]["no_repeat_within"], pool // 2))
    for i in range(len(picks)):
        assert picks[i] not in picks[max(0, i - k):i]


def test_transition_is_gradual_and_completes():
    a, b = short_cycle(load("woodland-endless")), short_cycle(load("rainfall"))
    p = Player(a, sample_rate=SR, catalogue=Catalogue([], ROOT))   # synthesis only: independent of catalogue edits
    p.transition_to(b, at_s=20, duration_s=40)
    x = np.concatenate([p.read(10) for _ in range(9)])
    assert p.manifest["id"] == b["id"] and abs(p.position_s - 70) < 1e-9
    from soundscape.render.analysis import loudness_series
    l, _ = loudness_series(np.asarray(x, float), SR, 3.0, 1.0)
    assert np.max(np.abs(np.diff(l))) < 3.0          # no jumps during the handover
    with pytest.raises(ValueError):
        p.transition_to(a, at_s=10)                  # in the past


def test_repetition_scan_separates_reuse_from_randomness():
    rng = np.random.default_rng(1)
    x = 0.05 * rng.standard_normal(SR * 200)
    for t in rng.uniform(0, 200, 500):
        i, n = int(t * SR), int(0.05 * SR)
        x[i:i + n] += rng.uniform(0.1, 0.5) * np.sin(2 * np.pi * rng.uniform(800, 4000) * np.arange(n) / SR) * np.exp(-np.arange(n) / (0.01 * SR))
    tr = EnvelopeTracker(SR)
    tr.push(x)
    assert repetition_scan(tr.envelopes())["repeats"] == []
    y = x.copy()
    y[120 * SR:135 * SR] = x[30 * SR:45 * SR] + 0.05 * rng.standard_normal(15 * SR)
    tr2 = EnvelopeTracker(SR)
    for k in range(0, len(y), SR * 7):
        tr2.push(y[k:k + SR * 7])
    hits = repetition_scan(tr2.envelopes())["repeats"]
    assert hits and abs(hits[0]["at_s"] - hits[0]["matches_s"] - 90) < 1
