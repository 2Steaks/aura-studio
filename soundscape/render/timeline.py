"""Compile a composition manifest into a deterministic event timeline.

The timeline is the engine's only input besides audio sources: every random
choice is made here, from the manifest seed, so the same manifest + seed always
yields the same timeline (and, with the same assets, the same audio).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from .dist import mean, rng_for, sample

DEFAULT_JITTER = 0.3          # jittered-periodic: +/-30 % per interval
RATE_BLOCK_S = 60.0           # events_per_minute is redrawn every block
MAX_DEFER_S = 15.0            # avoid_overlap_with: give up after deferring this long
COUNT_SPREAD = 0.35           # event count std as a fraction of Poisson's (1.0 = true Poisson)


@dataclass
class Event:
    layer: str
    onset_s: float
    duration_s: float
    gain_db: float
    azimuth_deg: float
    elevation_deg: float
    distance_m: float
    pitch_ratio: float
    stretch: float
    lowpass_hz: float | None
    variant: int
    seed: int
    speed_deg_per_s: float
    triggered_by: str | None = None


# ---------- automation ----------

def _shape(x: float, curve: str) -> float:
    x = min(max(x, 0.0), 1.0)
    if curve == "s-curve":
        return 0.5 - 0.5 * math.cos(math.pi * x)
    if curve == "exponential":
        return (math.exp(3 * x) - 1) / (math.exp(3) - 1)
    return x


@dataclass
class Automation:
    """Piecewise ramps for one parameter of one layer."""
    base: float
    segments: list[tuple[float, float, float, float, str]] = field(default_factory=list)  # t0, t1, v0, v1, curve

    def value(self, t: float) -> float:
        v = self.base
        for t0, t1, v0, v1, curve in self.segments:
            if t < t0:
                break
            v = v1 if t >= t1 or t1 == t0 else v0 + (v1 - v0) * _shape((t - t0) / (t1 - t0), curve)
        return v

    def curve(self, n: int, sr: int, control_rate: int = 100) -> np.ndarray:
        """Sample-rate array of values (computed at control rate, linearly interpolated)."""
        tc = np.arange(0, n / sr + 1 / control_rate, 1 / control_rate)
        vc = np.array([self.value(t) for t in tc])
        return np.interp(np.arange(n) / sr, tc, vc)

    @property
    def is_constant(self) -> bool:
        return not self.segments


def build_automation(manifest: dict) -> dict[str, dict[str, Automation]]:
    out: dict[str, dict[str, Automation]] = {}
    for l in manifest["layers"]:
        proc = l.get("processing", {})
        out[l["id"]] = {
            "gain_db": Automation(mean(l["level"]["gain_db"])),
            "events_per_minute_scale": Automation(1.0),
            "lowpass_hz": Automation(proc.get("lowpass_hz", 20000.0)),
            "reverb_send": Automation(proc.get("reverb_send", 0.0)),
            "width": Automation(l["spatial"].get("width", 0.0)),
        }
    phases = sorted(manifest.get("evolution", {}).get("phases", []), key=lambda p: p["start_s"])
    for p in phases:
        for m in p.get("modulations", []):
            a = out[m["layer"]][m["parameter"]]
            cur = a.value(p["start_s"])
            a.segments.append((p["start_s"], p["start_s"] + m["ramp_s"], cur, m["to"], m.get("curve", "linear")))
    return out


# ---------- event generation ----------

def _rate_blocks(timing: dict, duration: float, rng) -> np.ndarray:
    n = max(1, math.ceil(duration / RATE_BLOCK_S))
    return np.array([max(0.0, sample(timing["events_per_minute"], rng)) for _ in range(n)])


def _lam(t: float, blocks: np.ndarray, scale: Automation) -> float:
    """Instantaneous rate in events per second."""
    b = blocks[min(int(t // RATE_BLOCK_S), len(blocks) - 1)]
    return max(0.0, b * scale.value(t)) / 60.0


def _poisson(duration, blocks, scale, rng, rate_div=1.0, min_gap=0.0) -> list[float]:
    """Reduced-variance Poisson onsets (ADR-009).

    Count is drawn close to the expected count implied by the rate curve, then
    onsets are placed by inverse-CDF sampling of that curve, rejecting any closer
    than min_gap. Placement stays random; density matches the plan even at low rates.
    """
    step = 0.25
    grid = np.arange(0, duration, step)
    lam = np.array([_lam(t, blocks, scale) for t in grid]) / rate_div
    expected = lam.sum() * step
    if expected <= 0:
        return []
    n = max(0, int(round(rng.normal(expected, np.sqrt(expected) * COUNT_SPREAD))))
    cdf = np.cumsum(lam)
    cdf /= cdf[-1]
    out: list[float] = []
    for _ in range(n * 30):
        if len(out) >= n:
            break
        t = float(grid[np.searchsorted(cdf, rng.random())] + rng.uniform(0, step))
        if t < duration and all(abs(t - o) >= min_gap for o in out):
            out.append(t)
    return sorted(out)


def _jittered(duration, blocks, scale, rng) -> list[float]:
    out, t = [], rng.uniform(0, 5)
    while t < duration:
        lam = _lam(t, blocks, scale)
        if lam <= 0:
            t += 1.0
            continue
        out.append(t)
        t += (1 / lam) * (1 + rng.uniform(-DEFAULT_JITTER, DEFAULT_JITTER))
    return out


def _onsets(layer: dict, duration: float, scale: Automation, rng) -> list[tuple[float, float]]:
    """[(onset, duration)] for one intermittent layer."""
    timing = layer["timing"]
    blocks = _rate_blocks(timing, duration, rng)
    dur = lambda: max(0.02, sample(timing.get("event_duration_s", 1.0), rng))  # noqa: E731
    pattern = timing["pattern"]
    gap = timing.get("min_gap_s", 0.0)
    if pattern == "poisson":
        return [(t, dur()) for t in _poisson(duration, blocks, scale, rng, min_gap=gap)]
    if pattern == "jittered-periodic":
        return [(t, dur()) for t in _jittered(duration, blocks, scale, rng)]
    # clustered: cluster onsets are Poisson at rate / mean size; events chain inside
    c = timing["cluster"]
    out = []
    for t0 in _poisson(duration, blocks, scale, rng, rate_div=max(1.0, mean(c["size"])), min_gap=gap):
        t = t0
        for _ in range(max(1, round(sample(c["size"], rng)))):
            d = dur()
            out.append((t, d))
            t += d + max(0.0, sample(c["gap_s"], rng))
    return out


def _make_event(layer: dict, onset: float, dur: float, rng, master_seed: int, idx: int,
                recent: list[int], triggered_by: str | None = None, keys: tuple = ()) -> Event:
    sp, var = layer["spatial"], layer.get("variation", {})
    nvar = max(1, var.get("min_variants", 1))
    avoid = set(recent[-var.get("no_repeat_within", 0):]) if var.get("no_repeat_within") else set()
    choices = [v for v in range(nvar) if v not in avoid] or list(range(nvar))
    variant = int(rng.choice(choices))
    recent.append(variant)
    mv = sp.get("movement", {})
    speed = 0.0
    if mv.get("type") in ("drift", "pass-by", "random-walk") and "speed_deg_per_s" in mv:
        speed = sample(mv["speed_deg_per_s"], rng) * (1 if rng.random() < 0.5 else -1)
    return Event(
        layer=layer["id"], onset_s=round(onset, 4), duration_s=round(dur, 4),
        gain_db=sample(layer["level"]["gain_db"], rng) + sample(var.get("gain_jitter_db", 0), rng),
        azimuth_deg=sample(sp["azimuth_deg"], rng),
        elevation_deg=sample(sp.get("elevation_deg", 0), rng),
        distance_m=sample(sp.get("distance_m", 1), rng),
        pitch_ratio=2 ** (sample(var.get("pitch_semitones", 0), rng) / 12),
        stretch=sample(var.get("time_stretch", 1), rng),
        lowpass_hz=sample(var["lowpass_hz"], rng) if "lowpass_hz" in var else None,
        variant=variant,
        seed=int(rng_for(master_seed, layer["id"], "event", idx, *keys).integers(2**31)),
        speed_deg_per_s=speed,
        triggered_by=triggered_by,
    )


def _enforce_min_gap(events: list[Event], gap: float) -> list[Event]:
    out: list[Event] = []
    for e in sorted(events, key=lambda e: e.onset_s):
        if out and e.onset_s - out[-1].onset_s < gap and e.triggered_by is None:
            continue
        out.append(e)
    return out


def _enforce_max_simultaneous(events: list[Event], k: int) -> list[Event]:
    out: list[Event] = []
    for e in sorted(events, key=lambda e: e.onset_s):
        active = [x for x in out if x.onset_s + x.duration_s > e.onset_s]
        if len(active) < k:
            out.append(e)
    return out


def _defer(events: list[Event], blockers: list[Event], rng) -> list[Event]:
    out = []
    for e in events:
        original = e.onset_s
        for _ in range(8):
            clash = next((b for b in blockers if b.onset_s < e.onset_s + e.duration_s and e.onset_s < b.onset_s + b.duration_s), None)
            if clash is None:
                break
            e.onset_s = round(clash.onset_s + clash.duration_s + rng.uniform(0.5, 2.0), 4)
        else:
            continue
        if e.onset_s - original <= MAX_DEFER_S:
            out.append(e)
    return out


@dataclass
class Timeline:
    duration_s: float
    sample_rate: int
    seed: int
    events: dict[str, list[Event]]
    automation: dict[str, dict[str, Automation]]

    def to_json(self) -> dict[str, Any]:
        return {
            "duration_s": self.duration_s, "sample_rate": self.sample_rate, "seed": self.seed,
            "events": {k: [asdict(e) for e in v] for k, v in self.events.items()},
        }


def compile_timeline(manifest: dict, duration_s: float | None = None, cycle: int = 0) -> Timeline:
    """Compile one fixed piece, or one cycle of an endless piece (times relative to the cycle start).
    Each cycle has its own random streams, so cycles share structure but never repeat."""
    K = () if cycle == 0 else ("cycle", cycle)
    d = manifest["duration"]
    duration = duration_s or (d["seconds"] if d["mode"] == "fixed" else d["cycle_seconds"])
    seed = manifest["seed"]
    auto = build_automation(manifest)
    layers = {l["id"]: l for l in manifest["layers"]}
    events: dict[str, list[Event]] = {}
    recents: dict[str, list[int]] = {}

    # 1. base events
    for lid, l in layers.items():
        if l["behaviour"] != "intermittent":
            continue
        rng = rng_for(seed, lid, "onsets", *K)
        recents[lid] = []
        events[lid] = [_make_event(l, t, dur, rng, seed, i, recents[lid], keys=K)
                       for i, (t, dur) in enumerate(_onsets(l, duration, auto[lid]["events_per_minute_scale"], rng))]

    # 2. causal triggers (source events spawn target events)
    for lid, l in layers.items():
        for k, trig in enumerate(l.get("triggers", [])):
            target = layers[trig["layer"]]
            rng = rng_for(seed, lid, "trigger", k, *K)
            spawned = []
            for e in events.get(lid, []):
                if rng.random() >= trig["probability"]:
                    continue
                t0 = e.onset_s + sample(trig["delay_s"], rng)
                # spawned events thin out exponentially (a shaken canopy sheds most water first)
                spread = min(e.duration_s * 0.6, 4.0)
                for j in range(max(1, round(sample(trig.get("count", 1), rng)))):
                    t = t0 + min(rng.exponential(spread / 1.5), spread * 2.5)
                    if t < duration:
                        spawned.append(_make_event(target, t, max(0.02, sample(target["timing"].get("event_duration_s", 0.2), rng)),
                                                   rng, seed, 100000 + len(spawned), recents[target["id"]], triggered_by=lid, keys=K))
            events[target["id"]].extend(spawned)

    # 3. constraints, in manifest order (later layers defer to earlier ones)
    finalised: dict[str, list[Event]] = {}
    for lid, l in layers.items():
        if lid not in events:
            continue
        ev = _enforce_min_gap(events[lid], l["timing"].get("min_gap_s", 0))
        if "max_simultaneous" in l.get("constraints", {}):
            ev = _enforce_max_simultaneous(ev, l["constraints"]["max_simultaneous"])
        blockers = [b for o in l.get("constraints", {}).get("avoid_overlap_with", []) for b in finalised.get(o, [])]
        if blockers:
            ev = _defer(ev, blockers, rng_for(seed, lid, "defer", *K))
        finalised[lid] = sorted([e for e in ev if e.onset_s < duration], key=lambda e: e.onset_s)

    return Timeline(duration, manifest["mix"]["output"]["sample_rate"], seed, finalised, auto)
