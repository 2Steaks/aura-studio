"""`plan` exports: every decision the renderer makes, for apps that port the engine (AURA)."""
import json
from pathlib import Path

import pytest

from soundscape.__main__ import main
from soundscape.render.engine import ENGINE_DECISIONS_VERSION, SEGMENT_S, SEGMENT_XFADE_S, Engine
from soundscape.render.plan import plan, segment_range

ROOT = Path(__file__).resolve().parent.parent
SR = 16000
pytestmark = pytest.mark.needs_audio      # every plan reads real recordings (frames, RMS gains)
PIECES = {"rainfall": "examples/rainfall/manifest.json",                          # recorded, random order, regions
          "woodland-endless": "examples/woodland-endless/manifest.json",          # sequential order, evolution
          "synthetic": "tests/fixtures/woodland-endless-synthetic.json"}          # procedural, hybrid, recorded events


def load(name):
    return json.loads((ROOT / PIECES[name]).read_text())


class Spy:
    """Records what render_window actually used, through the engine's own methods."""

    def __init__(self, monkeypatch):
        self.segments, self.gains, self.drift, self.placement, self.events, self.phrases = {}, {}, {}, {}, [], {}
        E = Engine
        seg_plan, rec_slice, drift_pt, place = E._segment_plan, E._recording_slice, E._drift_point, E._placement
        render_event, phrase_for = E._render_event, E._phrase_for

        def _segment_plan(eng, layer, i):
            out = seg_plan(eng, layer, i)
            self.segments[(layer["id"], i)] = out
            return out

        def _recording_slice(eng, c, n):
            y, g = rec_slice(eng, c, n)
            self.gains[(c.asset["id"], c.order, c.offset)] = float(g)
            return y, g

        def _drift_point(eng, lid, k):
            v = drift_pt(eng, lid, k)
            self.drift[(lid, k)] = v
            return v

        def _placement(eng, layer):
            v = place(eng, layer)
            self.placement[layer["id"]] = v
            return v

        def _render_event(eng, layer, e):
            self.events.append(e)
            return render_event(eng, layer, e)

        def _phrase_for(eng, layer, res, e):
            a, sg = phrase_for(eng, layer, res, e)
            self.phrases.setdefault((layer["id"], e.seed, e.onset_s), []).append((a["id"], sg["start_s"], sg["end_s"]))
            return a, sg

        for fn in (_segment_plan, _recording_slice, _drift_point, _placement, _render_event, _phrase_for):
            monkeypatch.setattr(E, fn.__name__, fn)


@pytest.mark.parametrize("name,window", [("rainfall", (100, 250)), ("woodland-endless", (830, 980)),
                                         ("synthetic", (50, 140))])
def test_plan_matches_what_render_used(monkeypatch, name, window):
    m = load(name)
    t0, t1 = window
    spy = Spy(monkeypatch)
    rendered = Engine(m, sample_rate=SR)
    rendered.render_window(t0, t1)
    monkeypatch.undo()
    p = plan(m, t0, t1, sample_rate=SR)

    assert p["engine_decisions_version"] == ENGINE_DECISIONS_VERSION and p["sample_rate"] == SR
    for lid, L in p["layers"].items():
        if L["behaviour"] != "continuous":
            continue
        assert (L["placement"]["azimuth_deg"], L["placement"]["elevation_deg"]) == spy.placement[lid]
        # the plan lists exactly the segments the render used that overlap the window
        used = {i for (l, i) in spy.segments if l == lid and i * SEGMENT_S + SEGMENT_S + SEGMENT_XFADE_S > t0}
        assert [s["index"] for s in L["segments"]] == sorted(used)
        for s in L["segments"]:
            got = spy.segments[(lid, s["index"])]
            assert len(got) == len(s["components"])
            for c, (k, _, res, _, choice) in zip(s["components"], got):
                assert c["k"] == k and c["method"] == res.method
                if res.method != "recording":
                    continue
                assert (c["asset"], c["order"], c["offset_frames"]) == (choice.asset["id"], choice.order, choice.offset)
                assert c["rms_gain"] == spy.gains[(choice.asset["id"], choice.order, choice.offset)]
                assert c["contiguous_in"] == rendered._seq_contiguous(m_layer(m, lid), s["index"])
        if L["drift"]:
            for pt in L["drift"]["points"]:
                if (lid, pt["k"]) in spy.drift:
                    assert pt["value"] == spy.drift[(lid, pt["k"])]
            heard = {k for (l, k) in spy.drift if l == lid and (k + 1) * L["drift"]["period_s"] > t0 and k * L["drift"]["period_s"] < t1}
            assert heard <= {pt["k"] for pt in L["drift"]["points"]}

    # events: every event the render played with onset in the window, with the same phrases
    played = sorted((e.layer, e.onset_s, e.seed) for e in spy.events if t0 <= e.onset_s < t1)
    planned = sorted((lid, ev["onset_s"], ev["seed"]) for lid, L in p["layers"].items() if L["behaviour"] == "intermittent"
                     for ev in L["events"])
    assert planned == played
    for lid, L in p["layers"].items():
        for ev in L.get("events", []):
            if "phrases" in ev:
                assert [(ph["asset"], ph["start_s"], ph["end_s"]) for ph in ev["phrases"]] == spy.phrases[(lid, ev["seed"], ev["onset_s"])]
    if name == "synthetic":
        assert any("phrases" in ev for L in p["layers"].values() for ev in L.get("events", []))


def m_layer(m, lid):
    return next(l for l in m["layers"] if l["id"] == lid)


def test_offsets_are_in_range_and_orders_reported():
    p = plan(load("woodland-endless"), 0, 1800, sample_rate=SR)
    orders = set()
    for L in p["layers"].values():
        for s in L["segments"]:
            for c in s["components"]:
                orders.add(c["order"])
                r = c["region"]
                length = (r["end_frame"] - r["start_frame"]) if r else p["assets"][c["asset"]]["frames"]
                assert 0 <= c["offset_frames"] <= length - int(round((SEGMENT_S + SEGMENT_XFADE_S) * SR))
    assert orders == {"sequential", "random"}
    bed = p["layers"]["bed-forest-air"]["segments"]
    assert [s["components"][0]["contiguous_in"] for s in bed[:3]] == [False, True, True]


def test_plan_is_deterministic_and_window_independent():
    m = load("woodland-endless")
    a = plan(m, 0, 1200, sample_rate=SR)
    assert json.dumps(a) == json.dumps(plan(m, 0, 1200, sample_rate=SR))
    b = plan(m, 600, 1200, sample_rate=SR)
    for lid, L in b["layers"].items():
        whole = {s["index"]: s for s in a["layers"][lid]["segments"]}
        assert all(s == whole[s["index"]] for s in L["segments"])
        pts = {pt["k"]: pt["value"] for pt in a["layers"][lid]["drift"]["points"]}
        assert all(pts[pt["k"]] == pt["value"] for pt in L["drift"]["points"] if pt["k"] in pts)


def test_seed_override_changes_decisions():
    m = load("rainfall")
    a, b = plan(m, 0, 600, sample_rate=SR), plan(m, 0, 600, seed=7, sample_rate=SR)
    assert b["seed"] == 7 and m["seed"] == 42
    offs = lambda p: [s["components"][0]["offset_frames"] for s in p["layers"]["bed-rain-tent"]["segments"]]  # noqa: E731
    assert offs(a) != offs(b)


def test_segment_range_edges():
    assert list(segment_range(0, 60)) == [0]
    assert list(segment_range(0, 60.5)) == [0, 1]
    assert list(segment_range(70, 120)) == [1]          # segment 0 ends at 70 (exclusive)
    assert list(segment_range(69.9, 120)) == [0, 1]


def test_cli_plan(tmp_path, capsys):
    out = tmp_path / "p.json"
    assert main(["plan", PIECES["rainfall"], "--from", "1190", "--to", "1210", "--sample-rate", str(SR), "-o", str(out)]) == 0
    p = json.loads(out.read_text())
    assert p["format"] == "soundscape-plan/1" and p["window"] == {"from_s": 1190, "to_s": 1210}
    assert [s["index"] for s in p["layers"]["bed-rain-tent"]["segments"]] == [19, 20]

