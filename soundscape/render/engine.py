"""Render a manifest to audio, in independent time windows.

Core idea (ADR-015): `render_window(t0, t1)` depends only on the manifest, seed,
assets and the window bounds, never on previously rendered audio. That gives:
- endless playback with bounded memory (render window after window),
- exact seek/resume (render any window directly),
- fixed renders that are just one big window.

Each window is rendered over an extended range [t0 - PRE, t1 + POST] so that
reverb tails, IIR filter settling, ITD/HRIR delays and limiter lookahead are
exact at the window edges, then sliced.

Per layer: source -> processing -> gain (+drift, +evolution, +external fades)
-> spatial -> dry bus + reverb send. Master: reverb, filters, tilt.
Loudness normalisation and limiting are applied by the caller (`render()` for
fixed pieces, `stream.Player` for endless playback).
"""
from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

import numpy as np
import soundfile as sf

from . import binaural as bin_
from . import dsp
from .assets import Catalogue, Resolver
from .dist import rng_for, sample
from .models import CONTINUOUS_MODELS, EVENT_MODELS, REF_RMS, Ctx
from .timeline import Event, Timeline, compile_timeline

# Bump whenever a decision changes: a random draw added, reordered or removed, or a constant
# that decisions depend on. Apps that port the decisions (AURA) test against `plan` exports
# carrying this number, so a bump fails their conformance test until the port follows.
ENGINE_DECISIONS_VERSION = 2   # 2: a composed take's wrap is contiguous (ADR-028)

FIXED_FADE_S = 4.0
SEGMENT_S = 60.0          # continuous layers are generated in independent segments ...
SEGMENT_XFADE_S = 10.0    # ... joined by equal-power crossfades
FILTER_SETTLE_S = 1.0     # pre-roll for IIR filters and the limiter's release
LIMITER_LOOKAHEAD_S = 0.01

# layer_gain(layer_id, role, t_seconds_array) -> linear gain array (used for transitions)
LayerGain = Callable[[str, str, np.ndarray], np.ndarray]


@dataclass
class RenderResult:
    audio: np.ndarray
    sample_rate: int
    timeline: Timeline
    report: dict = field(default_factory=dict)
    stems: dict = field(default_factory=dict)

    def write(self, path: str | Path, bit_depth: int = 24):
        sf.write(str(path), self.audio, self.sample_rate, subtype={16: "PCM_16", 24: "PCM_24", 32: "FLOAT"}[bit_depth])


@dataclass
class RecordingChoice:
    """Which stretch of a recording one continuous segment plays (all decisions, no audio)."""
    asset: dict
    region: dict | None    # curator-marked region used, or None for the whole file
    order: str             # random | sequential | loop (take shorter than a segment)
    offset: int            # frames into the region (loop: where the first pass starts)
    xfade: int = 0         # loop only: crossfade frames at each wrap


# ---------- recordings ----------

def _load(asset: dict, base: Path, sr: int) -> np.ndarray:
    from scipy.signal import resample_poly
    x, fsr = sf.read(str(base / asset["path"]), always_2d=True, dtype="float32")   # single precision: long beds stay small
    if fsr != sr:
        g = np.gcd(fsr, sr)
        x = resample_poly(x, sr // g, fsr // g, axis=0).astype(np.float32)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, 1)
    return x[:, :2]


def _cut_phrase(x: np.ndarray, seg: dict, sr: int) -> np.ndarray:
    y = x[int(seg["start_s"] * sr):int(seg["end_s"] * sr)].copy()
    f = min(len(y) // 4, int(0.008 * sr))       # 8 ms edge fades: cut points must not click
    if f:
        ramp = np.sin(np.linspace(0, np.pi / 2, f)) ** 2
        y[:f] *= ramp
        y[-f:] *= ramp[::-1]
    p = np.max(np.abs(y))
    return y / p if p > 0 else y


def _resample_ratio(x, ratio):
    if abs(ratio - 1) < 1e-4:
        return x
    idx = np.arange(0, len(x) - 1, ratio)
    return np.interp(idx, np.arange(len(x)), x)


def _equal_power(n: int, rising: bool) -> np.ndarray:
    # eased phase: zero slope at both ends (no gain corner where a fade starts or stops),
    # still sin^2 + cos^2 = 1 at every sample
    u = np.linspace(0, 1, n)
    t = (np.pi / 2) * (1 - np.cos(np.pi * u)) / 2
    return np.sin(t) if rising else np.cos(t)


class _LRU(OrderedDict):
    def __init__(self, size):
        super().__init__()
        self.size = size

    def get_or(self, key, fn):
        if key in self:
            self.move_to_end(key)
            return self[key]
        v = fn()
        self[key] = v
        if len(self) > self.size:
            self.popitem(last=False)
        return v


# ---------- engine ----------

class Engine:
    def __init__(self, manifest: dict, catalogue: Catalogue | None = None, providers=None,
                 sample_rate: int | None = None, binaural: bool | None = None):
        self.m = manifest
        self.cat = catalogue or Catalogue.load()
        self.sr = sample_rate or manifest["mix"]["output"]["sample_rate"]
        self.binaural = (manifest["mix"]["output"]["channels"] == "binaural") if binaural is None else binaural
        d = manifest["duration"]
        self.endless = d["mode"] == "endless"
        self.span = d["cycle_seconds"] if self.endless else d["seconds"]
        ev_res = Resolver(self.cat, set(EVENT_MODELS), providers)
        co_res = Resolver(self.cat, set(CONTINUOUS_MODELS), providers)
        self.layers = {l["id"]: l for l in manifest["layers"]}
        self.used: dict[str, list] = {}
        self.layer_report: dict[str, dict] = {}
        for lid, layer in self.layers.items():
            res = (co_res if layer["behaviour"] == "continuous" else ev_res).resolve(layer["source"])
            used = [(c, r) for c, r in res if r.method != "unavailable"]
            self.used[lid] = used
            self.layer_report[lid] = {
                "method": ("hybrid:" if layer["source"]["type"] == "hybrid" else "") + ",".join(r.method for _, r in res),
                "skipped": [why for _, r in res for why in r.reasons],
                "rendered": bool(used),
            }
        self.ir = dsp.synth_ir(manifest["environment"], self.sr, rng_for(manifest["seed"], "reverb"))
        self.pre_s = len(self.ir) / self.sr + FILTER_SETTLE_S
        self.lookback_s = self._max_event_len()
        self._cycles = _LRU(4)
        self._segments = _LRU(4 * max(1, len(self.layers)))
        self._fixed_tl: Timeline | None = None
        self._fixed_duration: float | None = None

    # ----- time structure -----

    def _max_event_len(self) -> float:
        longest = 1.0
        for l in self.layers.values():
            t = l.get("timing", {})
            if "event_duration_s" in t:
                d = t["event_duration_s"]
                hi = d if isinstance(d, (int, float)) else d.get("max", d.get("value", max(d.get("choices", [1]))))
                if isinstance(d, dict) and d["dist"] == "normal":
                    hi = d["mean"] + 4 * d["std"]
                ts = l.get("variation", {}).get("time_stretch", 1)
                ts_hi = ts if isinstance(ts, (int, float)) else ts.get("max", ts.get("mean", 1) * 1.3)
                longest = max(longest, hi * ts_hi)
        return longest + 12.0   # model tails (gust release, decays) + reverb safety

    def automation(self, lid: str, param: str):
        """(scalar fn, array fn) evaluating an automation at absolute time (cycles wrap)."""
        a = self._timeline_for(0).automation[lid][param]
        if not self.endless:
            return a.value, lambda t: np.array([a.value(x) for x in t])
        return (lambda t: a.value(t % self.span),
                lambda t: np.array([a.value(x % self.span) for x in t]))

    def _timeline_for(self, cycle: int) -> Timeline:
        if not self.endless:
            if self._fixed_tl is None:
                self._fixed_tl = compile_timeline(self.m, self._fixed_duration)
            return self._fixed_tl
        return self._cycles.get_or(cycle, lambda: compile_timeline(self.m, self.span, cycle=cycle))

    def events_between(self, a: float, b: float) -> dict[str, list[Event]]:
        """Events with onset in [a, b), absolute times. Endless: cycles stitched, with
        min_gap enforced across the cycle boundary against the previous cycle."""
        out: dict[str, list[Event]] = {lid: [] for lid in self.layers if self.layers[lid]["behaviour"] == "intermittent"}
        if not self.endless:
            for lid, evs in self._timeline_for(0).events.items():
                out[lid] = [e for e in evs if a <= e.onset_s < b]
            return out
        for c in range(max(0, math.floor(a / self.span)), math.floor(max(a, b - 1e-9) / self.span) + 1):
            tl, base = self._timeline_for(c), c * self.span
            prev = self._timeline_for(c - 1) if c > 0 else None
            for lid, evs in tl.events.items():
                gap = self.layers[lid]["timing"].get("min_gap_s", 0)
                last_prev = (prev.events[lid][-1].onset_s - self.span) if prev and prev.events.get(lid) else -1e9
                for e in evs:
                    if e.onset_s - last_prev < gap and e.triggered_by is None:
                        continue
                    t = e.onset_s + base
                    if a <= t < b:
                        out[lid].append(replace(e, onset_s=t))
        return out

    # ----- window -----

    def render_window(self, t0: float, t1: float, layer_gain: LayerGain | None = None,
                      keep_stems: bool = False, post_s: float = 0.0):
        """Master bus (pre-loudness) for [t0, t1 + post_s), plus optional per-layer dry stems."""
        sr = self.sr
        e0 = max(0.0, t0 - self.pre_s)
        e1 = t1 + post_s
        n = int(round((e1 - e0) * sr))
        tt = e0 + np.arange(n) / sr
        dry = np.zeros((n, 2))
        send = np.zeros(n)
        stems = {}
        events = self.events_between(e0 - self.lookback_s, e1)
        for lid, layer in self.layers.items():
            if not self.used[lid]:
                continue
            if layer["behaviour"] == "continuous":
                out, snd = self._continuous(layer, e0, n, tt, layer_gain)
            else:
                out, snd = self._events(layer, events.get(lid, []), e0, n, layer_gain)
            dry += out
            send += snd
            if keep_stems:
                stems[lid] = out[int(round((t0 - e0) * sr)):].astype(np.float32)
        from scipy.signal import oaconvolve
        mix = dry
        if np.any(send):
            mix = mix + np.stack([oaconvolve(send, self.ir[:, c])[:n] for c in range(2)], 1)
        master = self.m["mix"].get("master", {})
        if "highpass_hz" in master:
            mix = dsp.highpass(mix, master["highpass_hz"], sr)
        if "lowpass_hz" in master:
            mix = dsp.lowpass(mix, master["lowpass_hz"], sr)
        mix = dsp.tilt(mix, master.get("spectral_tilt_db_per_octave", 0), sr)
        s = int(round((t0 - e0) * sr))
        return mix[s:], stems

    # ----- continuous -----

    def _segment(self, layer, i: int) -> np.ndarray:
        """Processed segment i of a continuous layer: [i*SEG, (i+1)*SEG + XF)."""
        lid, sr = layer["id"], self.sr

        def make():
            n = self._segment_len()
            sig = np.zeros((n, 2))
            for k, comp, res, rng, choice in self._segment_plan(layer, i):
                if res.method == "procedural":
                    x = CONTINUOUS_MODELS[res.source["model"]](res.source.get("parameters", {}), Ctx(sr, n, rng))
                elif res.method == "recording":
                    y, gain = self._recording_slice(choice, n)
                    x = y * gain
                else:
                    continue
                if comp is not None:
                    if "band_hz" in comp:
                        x = dsp.bandpass(x, *comp["band_hz"], sr)
                    x = x * 10 ** (comp["gain_db"] / 20)
                sig += x
            sig = self._process(sig, layer, at_times=i * SEGMENT_S + np.arange(n) / sr)
            return sig.astype(np.float32)
        return self._segments.get_or((lid, i), make)

    def _segment_len(self) -> int:
        return int(round((SEGMENT_S + SEGMENT_XFADE_S) * self.sr))

    def _segment_plan(self, layer, i: int):
        """Decisions for segment i: [(k, component, resolution, rng, RecordingChoice | None)].
        Shared by rendering and `plan` exports, so the two can't disagree."""
        lid, n = layer["id"], self._segment_len()
        out = []
        for k, (comp, res) in enumerate(self.used[lid]):
            rng = rng_for(self.m["seed"], lid, "segment", i, k)
            choice = self._recording_choice(layer, res, i, n, rng) if res.method == "recording" else None
            out.append((k, comp, res, rng, choice))
        return out

    def _recording_choice(self, layer, res, i, n, rng) -> RecordingChoice:
        """A random region of the recording, avoiding regions used by the previous few
        segments (repetition management), looping with a crossfade only if too short."""
        a = res.assets[i % len(res.assets)]
        regions = [r for r in (a.get("segments") or []) if (r["end_s"] - r["start_s"]) * self.sr >= n]
        region = regions[i // len(res.assets) % len(regions)] if regions else None   # curator-marked usable regions
        L = len(self._region_audio(a, region))
        seq = self._seq_steps(layer, L, n)
        if seq:
            # play the take straight through (ab-005: one loved 285 s take repeated within 2 min
            # when picked at random). Slices advance by one segment, so consecutive slices overlap
            # on identical audio; one gain for the whole take and complementary fades
            # (`_seq_contiguous`) make those joins reproduce the take exactly (ab-006: the
            # 10 s blend of two different moments was heard). Only the wrap is a real crossfade.
            k = i // len(res.assets)
            return RecordingChoice(a, region, "sequential", (k % seq) * int(round(SEGMENT_S * self.sr)))
        if L > n:
            span = L - n
            recent = [self._rec_offset(layer["id"], j, span) for j in range(max(0, i - 4), i)]
            off = int(rng.integers(0, span + 1))
            for _ in range(20):                         # keep away from recently used regions
                if all(abs(off - r) > n for r in recent):
                    break
                off = int(rng.integers(0, span + 1))
            return RecordingChoice(a, region, "random", off)
        xf = min(int(layer.get("continuity", {}).get("crossfade_s", 4) * self.sr), L // 4)
        return RecordingChoice(a, region, "loop", int(rng.integers(0, max(1, L - xf))), xf)

    def _region_audio(self, a: dict, region: dict | None) -> np.ndarray:
        x = self._asset_audio(a)
        return x if region is None else x[int(region["start_s"] * self.sr):int(region["end_s"] * self.sr)]

    def _recording_slice(self, c: RecordingChoice, n: int):
        """(audio, gain) for a choice: n frames of the region, and the gain that brings them
        to REF_RMS (sequential order: one gain for the whole take)."""
        x = self._region_audio(c.asset, c.region)
        if c.order == "sequential":
            return x[c.offset:c.offset + n], REF_RMS / max(1e-9, self._take_rms(c.asset, x))
        if c.order == "random":
            y = x[c.offset:c.offset + n]
        else:
            xf = c.xfade
            y = x[c.offset:].copy()
            while len(y) < n:
                y[-xf:] = y[-xf:] * _equal_power(xf, False)[:, None] + x[:xf] * _equal_power(xf, True)[:, None]
                y = np.concatenate([y, x[xf:]])
            y = y[:n]
        return y, REF_RMS / max(1e-9, np.sqrt(np.mean(y ** 2)))

    def _seq_steps(self, layer, L: int, n: int) -> int:
        """Slices per pass for sequential order (0 = not sequential / take too short)."""
        if layer.get("continuity", {}).get("order") != "sequential" or L < n:
            return 0
        steps = (L - n) // int(round(SEGMENT_S * self.sr)) + 1
        return steps if steps >= 2 else 0

    def _take_rms(self, a: dict, x: np.ndarray) -> float:
        if not hasattr(self, "_rms_cache"):
            self._rms_cache = {}
        if a["id"] not in self._rms_cache:
            self._rms_cache[a["id"]] = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
        return self._rms_cache[a["id"]]

    def _seq_contiguous(self, layer, i: int) -> bool:
        """True when segment i continues segment i-1 on the same audio (sequential order,
        one recording, not the wrap back to the start)."""
        if i <= 0 or layer.get("continuity", {}).get("order") != "sequential":
            return False
        recs = [res for _, res in self.used[layer["id"]] if res.method == "recording"]
        if len(recs) != 1 or len(recs[0].assets) != 1 or len(self.used[layer["id"]]) != 1:
            return False
        a = recs[0].assets[0]
        x = self._asset_audio(a)
        regions = [r for r in (a.get("segments") or [])]
        if len(regions) > 1:
            return False
        L = len(x) if not regions else int((regions[0]["end_s"] - regions[0]["start_s"]) * self.sr)
        n = self._segment_len()
        steps = self._seq_steps(layer, L, n)
        if not steps:
            return False
        # A composed take is its loop plus the loop's own first SEGMENT_XFADE_S (ADR-028): where the last slice
        # ends exactly at the file's end, the wrap crossfades identical audio, so it is contiguous too
        # (equal-power fades there would swell the music by 3 dB).
        wraps_on_itself = a.get("origin") == "composed" and (L - n) % int(round(SEGMENT_S * self.sr)) == 0
        return i % steps != 0 or wraps_on_itself

    def _rec_offset(self, lid, j, span):
        return int(rng_for(self.m["seed"], lid, "segment", j, 0).integers(0, span + 1))

    def _continuous(self, layer, e0, n, tt, layer_gain):
        sr, lid = self.sr, layer["id"]
        seg_n = int(round(SEGMENT_S * sr))
        xf_n = int(round(SEGMENT_XFADE_S * sr))
        sig = np.zeros((n, 2))
        i0 = max(0, math.floor((e0 - SEGMENT_XFADE_S) / SEGMENT_S))
        i1 = math.floor((e0 + n / sr) / SEGMENT_S)
        for i in range(i0, i1 + 1):
            seg = self._segment(layer, i).astype(np.float64)
            env = np.ones(len(seg))
            if i > 0:
                env[:xf_n] = _equal_power(xf_n, True) ** 2 if self._seq_contiguous(layer, i) else _equal_power(xf_n, True)
            env[seg_n:] = (_equal_power(len(seg) - seg_n, False) ** 2 if self._seq_contiguous(layer, i + 1)
                           else _equal_power(len(seg) - seg_n, False))   # squared: amplitude-complementary for identical audio
            start = int(round(i * SEGMENT_S * sr)) - int(round(e0 * sr))   # segment start relative to window
            a, b = max(0, start), min(n, start + len(seg))
            if a < b:
                sig[a:b] += seg[a - start:b - start] * env[a - start:b - start, None]

        _, gain_arr = self.automation(lid, "gain_db")
        tc = np.arange(e0, e0 + n / sr + 0.01, 0.01)
        gain_db = np.interp(tt, tc, gain_arr(tc))
        c = layer.get("continuity", {})
        if c.get("gain_drift_db"):
            gain_db = gain_db + c["gain_drift_db"] / 2 * self._drift(lid, tt, self._drift_period(layer))
        g = 10 ** (gain_db / 20)
        if layer_gain is not None:
            g = g * layer_gain(lid, layer["role"], tt)
        sig *= g[:, None]

        az, el = self._placement(layer)
        width = self._timeline_for(0).automation[lid]["width"].base
        sig = bin_.width_blend(sig, az, el, width, sr) if self.binaural else dsp.apply_width(sig, az, width, sr)
        _, send_arr = self.automation(lid, "reverb_send")
        send = sig.mean(axis=1) * np.interp(tt, tc, send_arr(tc))
        return sig, send

    def _placement(self, layer) -> tuple[float, float]:
        """Static (azimuth, elevation) of a continuous layer."""
        sp = layer["spatial"]
        rng = rng_for(self.m["seed"], layer["id"], "placement")
        return sample(sp["azimuth_deg"], rng), sample(sp.get("elevation_deg", 0), rng)

    def _drift_period(self, layer) -> float:
        c = layer.get("continuity", {})
        return sample(c.get("drift_period_s", 60), rng_for(self.m["seed"], layer["id"], "drift-period"))

    def _drift_point(self, lid, k: int) -> float:
        """Drift curve value at grid point k (absolute time k * period), in [-1, 1)."""
        return rng_for(self.m["seed"], lid, "drift", k).uniform(-1, 1)

    def _drift(self, lid, tt, period):
        """Stateless slow random curve: random points on an absolute time grid."""
        x = tt / period
        k0, k1 = int(np.floor(x[0])), int(np.floor(x[-1])) + 1
        pts = np.array([self._drift_point(lid, k) for k in range(k0, k1 + 1)])
        i = np.floor(x).astype(int) - k0
        f = 0.5 - 0.5 * np.cos(np.pi * (x - np.floor(x)))
        return pts[i] * (1 - f) + pts[i + 1] * f

    # ----- events -----

    def _render_event(self, layer, e: Event) -> np.ndarray:
        """Mono, processed, gained event clip (before spatialisation)."""
        sr = self.sr
        rng = np.random.default_rng(e.seed)
        ctx = Ctx(sr, int(e.duration_s * e.stretch * sr), rng, e.pitch_ratio)
        parts = []
        for comp, res in self.used[layer["id"]]:
            if res.method == "procedural":
                x = EVENT_MODELS[res.source["model"]](res.source.get("parameters", {}), ctx)
            elif res.method == "recording":
                asset, seg = self._phrase_for(layer, res, e)
                x = _resample_ratio(_cut_phrase(self._asset_audio(asset).mean(axis=1), seg, sr), e.pitch_ratio)
                if abs(e.stretch - 1) > 1e-3:
                    x = _resample_ratio(x, 1 / e.stretch)
            else:
                continue
            if comp is not None:
                if "band_hz" in comp:
                    x = dsp.bandpass(x, *comp["band_hz"], sr)
                x = x * 10 ** (comp["gain_db"] / 20)
            parts.append(x)
        if not parts:
            return np.zeros(0)
        x = np.zeros(max(len(p) for p in parts))
        for p in parts:
            x[:len(p)] += p
        x = self._process(x, layer, at=e.onset_s)
        if e.lowpass_hz:
            x = dsp.lowpass(x, e.lowpass_hz, sr)
        gain_at, _ = self.automation(layer["id"], "gain_db")
        base = self._timeline_for(0).automation[layer["id"]]["gain_db"].base
        x *= 10 ** ((e.gain_db + gain_at(e.onset_s) - base) / 20)
        fade = layer.get("timing", {}).get("fade_in_s", 0)
        if fade:
            k = min(len(x), int(fade * sr))
            x[:k] *= np.linspace(0, 1, k)
        return x

    def _events(self, layer, events: list[Event], e0, n, layer_gain):
        sr = self.sr
        out = np.zeros((n, 2))
        snd = np.zeros(n)
        send_at, _ = self.automation(layer["id"], "reverb_send")
        for e in events:
            s = int(round(e.onset_s * sr)) - int(round(e0 * sr))
            x = self._render_event(layer, e)
            if len(x) == 0 or s + len(x) + bin_.HRIR_LEN <= 0 or s >= n:
                continue
            if layer_gain is not None:
                x = x * layer_gain(layer["id"], layer["role"], e.onset_s + np.arange(len(x)) / sr)
            if self.binaural:
                st = (bin_.render_moving(x, e.azimuth_deg, e.speed_deg_per_s, e.elevation_deg, sr) if e.speed_deg_per_s
                      else bin_.render_static(x, e.azimuth_deg, e.elevation_deg, sr))
            else:
                st = dsp.pan_moving(x, e.azimuth_deg, e.speed_deg_per_s, sr) if e.speed_deg_per_s else dsp.pan_static(x, e.azimuth_deg, sr)
            a, b = max(0, s), min(n, s + len(st))
            if a < b:
                out[a:b] += st[a - s:b - s]
                xs = np.zeros(len(st))
                xs[:len(x)] = x
                snd[a:b] += xs[a - s:b - s] * send_at(e.onset_s)
        return out, snd

    # ----- recorded phrases (repetition management) -----

    def _asset_audio(self, asset: dict) -> np.ndarray:
        if not hasattr(self, "_audio_cache"):
            self._audio_cache = _LRU(16)
        return self._audio_cache.get_or(asset["id"], lambda: _load(asset, self.cat.base, self.sr))

    def _phrase_pool(self, layer, res) -> list[tuple[dict, dict]]:
        """Every usable phrase across the layer's assets. Phrases longer than 1.5x the
        planned event length are left out when shorter ones exist (often several phrases)."""
        d = layer.get("timing", {}).get("event_duration_s")
        hi = None if d is None else (d if isinstance(d, (int, float)) else d.get("max", d.get("mean")))
        pool = [(a, sg) for a in res.assets
                for sg in (a.get("segments") or [{"start_s": 0, "end_s": a["technical"]["duration_s"]}])]
        if hi:
            fit = [p for p in pool if p[1]["end_s"] - p[1]["start_s"] <= 1.5 * hi]
            pool = fit or pool
        return pool

    def _phrase_assignment(self, layer, res, cycle: int) -> dict[int, int]:
        """Event seed -> phrase index for one cycle (or the whole fixed piece): walks the
        events in order and never reuses a phrase until about half the pool has been heard
        (at least `no_repeat_within`). Deterministic and independent of window boundaries."""
        lid = layer["id"]
        if not hasattr(self, "_assign_cache"):
            self._assign_cache = _LRU(32)

        def make():
            pool_n = len(self._phrase_pool(layer, res))
            k = min(pool_n - 1, max(layer.get("variation", {}).get("no_repeat_within", 0), pool_n // 2))
            rng = rng_for(self.m["seed"], lid, "phrases", cycle)
            recent: list[int] = []
            if cycle > 0 and self.endless:   # carry the end of the previous cycle (one level, no recursion)
                prev = self._timeline_for(cycle - 1).events.get(lid, [])
                prng = rng_for(self.m["seed"], lid, "phrases", cycle - 1)
                recent = [int(prng.integers(pool_n)) for _ in prev][-k:] if k > 0 else []
            out = {}
            for e in self._timeline_for(cycle).events.get(lid, []):
                avoid = set(recent[-k:]) if k > 0 else set()
                choices = [i for i in range(pool_n) if i not in avoid] or list(range(pool_n))
                i = int(rng.choice(choices))
                recent.append(i)
                out[e.seed] = i
            return out
        return self._assign_cache.get_or((lid, cycle), make)

    def _phrase_for(self, layer, res, e: Event):
        pool = self._phrase_pool(layer, res)
        cycle = int(e.onset_s // self.span) if self.endless else 0
        idx = self._phrase_assignment(layer, res, cycle).get(e.seed)
        if idx is None:                       # e.g. an event dropped/added at a boundary
            idx = e.seed % len(pool)
        return pool[idx]

    # ----- shared -----

    def _process(self, x, layer, at: float | None = None, at_times: np.ndarray | None = None):
        sr = self.sr
        p = layer.get("processing", {})
        if "highpass_hz" in p:
            x = dsp.highpass(x, p["highpass_hz"], sr)
        lp = self._timeline_for(0).automation[layer["id"]]["lowpass_hz"]
        val, arr = self.automation(layer["id"], "lowpass_hz")
        if at is not None:
            x = dsp.lowpass(x, val(at), sr)
        elif lp.is_constant:
            x = dsp.lowpass(x, lp.base, sr)
        else:  # time-varying lowpass: crossfade between the extremes
            vals = [lp.base] + [s[3] for s in lp.segments]
            hi, lo = max(vals), min(vals)
            a, b = dsp.lowpass(x, hi, sr), dsp.lowpass(x, lo, sr)
            tc = np.arange(at_times[0], at_times[-1] + 0.01, 0.01)
            curve = np.interp(at_times, tc, arr(tc))
            w = (np.log(hi) - np.log(curve)) / max(1e-9, np.log(hi) - np.log(lo))
            x = a * (1 - w[:, None]) + b * w[:, None] if x.ndim == 2 else a * (1 - w) + b * w
        if p.get("eq"):
            x = dsp.eq(x, p["eq"], sr)
        return x

    def report(self, duration_s: float) -> dict:
        lr = {k: dict(v) for k, v in self.layer_report.items()}
        if not self.endless:
            for lid, evs in self._timeline_for(0).events.items():
                lr[lid]["events"] = len(evs)
        return {
            "manifest_id": self.m["id"], "revision": self.m["provenance"]["revision"], "seed": self.m["seed"],
            "duration_s": duration_s, "sample_rate": self.sr, "output": "binaural" if self.binaural else "stereo",
            "mode": "endless" if self.endless else "fixed",
            "layers": lr, "missing_layers": [k for k, v in lr.items() if not v["rendered"]],
        }

    # ----- fixed render -----

    def render(self, duration_s: float | None = None, keep_stems: bool = False) -> RenderResult:
        """One-shot render. Fixed pieces get fades and exact loudness normalisation;
        endless manifests render the first `duration_s` (default one cycle) without fades."""
        dur = duration_s or self.span
        if not self.endless:
            self._fixed_duration = duration_s
            self._fixed_tl = None
        mix, stems = self.render_window(0.0, dur, keep_stems=keep_stems, post_s=LIMITER_LOOKAHEAD_S)
        n = int(round(dur * self.sr))
        sr = self.sr
        if not self.endless:
            f = min(int(FIXED_FADE_S * sr), n // 4)
            ramp = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, f)))[:, None]
            mix[:f] *= ramp
            mix[n - f:n] *= ramp[::-1]
            mix[n:] = 0
        mx = self.m["mix"]
        ceiling = mx["max_true_peak_dbtp"] - 0.3
        target = mx["target_integrated_lufs"]
        pre = mix.copy()
        gain_db = target - dsp.integrated_lufs(mix[:n], sr)
        for _ in range(3):   # limiting transient-rich beds (rain on canvas) costs loudness: re-measure and top up
            mix = dsp.limit(pre * 10 ** (gain_db / 20), sr, ceiling)
            short = target - dsp.integrated_lufs(mix[:n], sr)
            if abs(short) < 0.2:
                break
            gain_db += short
        mix = mix[:n]
        tl = self._timeline_for(0) if not self.endless else Timeline(dur, sr, self.m["seed"],
                                                                     self.events_between(0, dur), self._timeline_for(0).automation)
        tl.sample_rate = sr
        stems = {k: v[:n] for k, v in stems.items()}
        return RenderResult(mix, sr, tl, self.report(dur), stems)


def render(manifest: dict, duration_s: float | None = None, sample_rate: int | None = None,
           catalogue: Catalogue | None = None, keep_stems: bool = False, binaural: bool | None = None) -> RenderResult:
    return Engine(manifest, catalogue, sample_rate=sample_rate, binaural=binaural).render(duration_s, keep_stems)
