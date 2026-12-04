"""Export every decision the engine makes for a time range, as JSON (`soundscape-plan/1`).

    python -m soundscape plan <manifest.json> --from 0 --to 3600 [--seed N] [--sample-rate 48000] -o plan.json

For apps that port the engine's decisions instead of running it (AURA, ADR 0027 there):
their port must produce the same plan, decision for decision. Values come from the
renderer's own code paths (`Engine._segment_plan`, `_recording_choice`, `_drift_point`,
`_placement`, `events_between`, `_phrase_for`), never a second implementation.

Conventions:
- Times are absolute seconds; frames are at `sample_rate` after the engine's resampling.
- Continuous segment i covers [i * segment_s, (i + 1) * segment_s + segment_xfade_s); the
  window lists every segment overlapping [from_s, to_s).
- Automation segments are `[t0, t1, v0, v1, curve]` in cycle time: for an endless piece
  evaluate them at `t % cycle_s`.
- Drift: gain_db += depth_db / 2 * curve, the curve cosine-interpolated between `points`
  at times k * period_s. Points cover every grid interval the window touches.
- `rms_gain` multiplies the slice to bring it to `ref_rms` (it needs the audio, so it is the
  one value computed from samples).
"""
from __future__ import annotations

import copy
import math

from .engine import ENGINE_DECISIONS_VERSION, SEGMENT_S, SEGMENT_XFADE_S, Engine
from .models import REF_RMS

FORMAT = "soundscape-plan/1"


def segment_range(from_s: float, to_s: float) -> range:
    """Indices of continuous segments overlapping [from_s, to_s)."""
    i0 = max(0, math.floor((from_s - SEGMENT_XFADE_S) / SEGMENT_S))
    i1 = max(i0, math.ceil(to_s / SEGMENT_S))
    return range(i0, i1)


def _region(c, sr: int) -> dict | None:
    """The curator region a choice plays from (offsets count from its start); None = whole file."""
    if c.region is None:
        return None
    r = c.region
    return {"start_s": r["start_s"], "end_s": r["end_s"],
            "start_frame": int(r["start_s"] * sr), "end_frame": int(r["end_s"] * sr)}


def _component(e: Engine, layer, i: int, k: int, comp, res, choice) -> dict:
    out: dict = {"k": k, "method": res.method}
    if comp is not None:
        out["gain_db"] = comp["gain_db"]
        if "band_hz" in comp:
            out["band_hz"] = comp["band_hz"]
    if res.method == "procedural":
        out["model"] = res.source["model"]
    elif res.method == "recording":
        _, gain = e._recording_slice(choice, e._segment_len())
        out.update({
            "asset": choice.asset["id"], "region": _region(choice, e.sr), "order": choice.order,
            "offset_frames": choice.offset,
            "contiguous_in": e._seq_contiguous(layer, i), "contiguous_out": e._seq_contiguous(layer, i + 1),
            "rms_gain": float(gain),
        })
        if choice.order == "loop":
            out["loop_xfade_frames"] = choice.xfade
    return out


def _automation(a) -> dict:
    return {"base": a.base, "segments": [list(s) for s in a.segments]}


def _continuous(e: Engine, layer, from_s: float, to_s: float) -> dict:
    lid = layer["id"]
    az, el = e._placement(layer)
    out = {
        "behaviour": "continuous",
        "placement": {"azimuth_deg": az, "elevation_deg": el},
        "gain_automation": _automation(e._timeline_for(0).automation[lid]["gain_db"]),
        "drift": None,
        "segments": [],
    }
    c = layer.get("continuity", {})
    if c.get("gain_drift_db"):
        period = e._drift_period(layer)
        k0, k1 = math.floor(from_s / period), math.floor(to_s / period) + 1
        out["drift"] = {"depth_db": c["gain_drift_db"], "period_s": period,
                        "points": [{"k": k, "value": e._drift_point(lid, k)} for k in range(k0, k1 + 1)]}
    for i in segment_range(from_s, to_s):
        out["segments"].append({
            "index": i, "start_s": i * SEGMENT_S,
            "components": [_component(e, layer, i, k, comp, res, choice)
                           for k, comp, res, _, choice in e._segment_plan(layer, i)],
        })
    return out


def _intermittent(e: Engine, layer, events) -> dict:
    recs = [(k, res) for k, (_, res) in enumerate(e.used[layer["id"]]) if res.method == "recording"]
    evs = []
    for ev in events:
        d = dict(vars(ev))
        if recs:
            d["phrases"] = []
            for k, res in recs:
                asset, seg = e._phrase_for(layer, res, ev)
                d["phrases"].append({"k": k, "asset": asset["id"], "start_s": seg["start_s"], "end_s": seg["end_s"]})
        evs.append(d)
    return {"behaviour": "intermittent", "gain_automation": _automation(e._timeline_for(0).automation[layer["id"]]["gain_db"]),
            "events": evs}


def plan(manifest: dict, from_s: float, to_s: float, seed: int | None = None, sample_rate: int | None = None,
         catalogue=None, engine: Engine | None = None) -> dict:
    """Every engine decision for [from_s, to_s). Pass `engine` to reuse one (and its caches)."""
    if seed is not None and seed != manifest["seed"]:
        manifest = copy.deepcopy(manifest)
        manifest["seed"] = seed
    e = engine or Engine(manifest, catalogue, sample_rate=sample_rate)
    m, sr = e.m, e.sr
    events = e.events_between(from_s, to_s)
    layers, used_assets = {}, {}
    for lid, layer in e.layers.items():
        if not e.used[lid]:
            layers[lid] = {"behaviour": layer["behaviour"], "rendered": False}
            continue
        for _, res in e.used[lid]:
            for a in res.assets:
                used_assets[a["id"]] = a
        layers[lid] = (_continuous(e, layer, from_s, to_s) if layer["behaviour"] == "continuous"
                       else _intermittent(e, layer, events.get(lid, [])))
    d = m["duration"]
    return {
        "format": FORMAT,
        "engine_decisions_version": ENGINE_DECISIONS_VERSION,
        "manifest_id": m["id"], "revision": m["provenance"]["revision"], "seed": m["seed"], "sample_rate": sr,
        "duration": {"mode": d["mode"], "cycle_s": d["cycle_seconds"]} if e.endless else {"mode": d["mode"], "seconds": e.span},
        "window": {"from_s": from_s, "to_s": to_s},
        "constants": {"segment_s": SEGMENT_S, "segment_xfade_s": SEGMENT_XFADE_S, "ref_rms": REF_RMS},
        "assets": {aid: {"frames": len(e._asset_audio(a)), "source_sample_rate": a["technical"]["sample_rate"],
                         "segments": [{"start_s": s["start_s"], "end_s": s["end_s"]} for s in (a.get("segments") or [])]}
                   for aid, a in sorted(used_assets.items())},
        "layers": layers,
    }
