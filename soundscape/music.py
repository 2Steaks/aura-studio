"""Composed music as a soundscape layer (ADR-028).

A melodic layer (a beat, a motif, a drone) is composed and rendered elsewhere (the music-production
skill) and plays here as an `owned` recording: one continuous layer, `continuity.order: "sequential"`.
The engine plays such a take in 70 s slices that start every 60 s (`SEGMENT_S` plus a `SEGMENT_XFADE_S`
crossfade) and wraps after `(L - 70) // 60 + 1` slices. A loop of length P therefore joins sample-exactly
only when P is a whole multiple of `SEGMENT_S` and the take is the loop followed by its own first
`SEGMENT_XFADE_S` seconds: the last slice then ends on exactly the audio the wrap crossfades into.

    python -m soundscape music fit loop.wav -o take.wav     # stretch to a multiple of 60 s, append the head

A loop rendered from MIDI is rarely exact: tempo is stored in whole microseconds per beat, so 72 BPM plays
at 72.000029 and 270 bars come out 17 samples short of 900 s. `fit` stretches by that much (0.0007 cents)."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import soundfile as sf

from .render.engine import SEGMENT_S, SEGMENT_XFADE_S

TOLERANCE_S = 0.1        # a loop further than this from a multiple of SEGMENT_S is the wrong length, not a rounding error
TAPS = 16                # half-length of the interpolation kernel
BETA = 8.0               # Kaiser window shape


def loop_seconds_for(duration_s: float) -> float:
    """The multiple of SEGMENT_S a loop of this length is meant to be; ValueError if it is not near one."""
    k = round(duration_s / SEGMENT_S)
    if k < 1 or abs(duration_s - k * SEGMENT_S) > TOLERANCE_S:
        raise ValueError(f"loop is {duration_s:.4f} s; a music layer's loop must be a whole multiple of {SEGMENT_S:g} s "
                         f"(the engine's slice step), e.g. bars x beats per bar x 60 / BPM = {SEGMENT_S:g} x k. "
                         f"At 72 BPM in 4/4, 270 bars are 900 s")
    return k * SEGMENT_S


def stretch_loop(x: np.ndarray, n_out: int, chunk: int = 1 << 15) -> np.ndarray:
    """Resample one period of a loop (frames x channels) to exactly n_out frames by windowed-sinc
    interpolation, reading circularly so the stretched loop still joins its own start."""
    n_in = len(x)
    if n_in == n_out:
        return x.copy()
    ratio = n_in / n_out
    cutoff = min(1.0, 1.0 / ratio) * 0.98
    k = np.arange(-TAPS + 1, TAPS + 1)
    out = np.empty((n_out, x.shape[1]), dtype=np.float64)
    for j0 in range(0, n_out, chunk):
        j = np.arange(j0, min(n_out, j0 + chunk))
        p = j * ratio
        i = np.floor(p).astype(np.int64)
        d = (p - i)[:, None] - k[None, :]                      # distance of each tap from the wanted position
        win = np.i0(BETA * np.sqrt(np.clip(1 - (d / TAPS) ** 2, 0, None))) / np.i0(BETA)   # Kaiser, continuous in d
        w = cutoff * np.sinc(cutoff * d) * win
        idx = (i[:, None] + k[None, :]) % n_in
        out[j] = np.einsum("nt,ntc->nc", w, x[idx])
    return out


def fit(loop_path: str | Path, out_path: str | Path, sample_rate: int | None = None) -> dict:
    """Write the take for a sequential music layer: the loop stretched to a whole multiple of SEGMENT_S,
    then its own first SEGMENT_XFADE_S seconds. Returns what was done."""
    x, sr = sf.read(str(loop_path), always_2d=True, dtype="float64")
    if sample_rate and sample_rate != sr:
        raise ValueError(f"loop is {sr} Hz, expected {sample_rate} Hz")
    loop_s = loop_seconds_for(len(x) / sr)
    n_loop = int(round(loop_s * sr))
    y = stretch_loop(x, n_loop)
    head = int(round(SEGMENT_XFADE_S * sr))
    take = np.concatenate([y, y[:head]])
    peak = float(np.max(np.abs(take)))
    if peak >= 1.0:
        raise ValueError(f"stretched loop peaks at {peak:.3f}; render it with more headroom")
    sf.write(str(out_path), take, sr, subtype="PCM_24")
    return {"loop_frames_in": len(x), "loop_frames": n_loop, "loop_seconds": loop_s, "take_frames": len(take),
            "take_seconds": len(take) / sr, "sample_rate": sr,
            "stretch_ppm": (n_loop / len(x) - 1) * 1e6, "pitch_cents": -1200 * math.log2(n_loop / len(x))}


def check_layer(layer: dict, asset: dict, manifest: dict, frames: int | None, sample_rate: int | None) -> list[str]:
    """Problems that stop a composed take from looping bar-exactly in this layer (empty list: none).
    frames/sample_rate come from the audio file; None when it isn't cached (length then unchecked)."""
    out = []
    c = layer.get("continuity", {})
    if layer.get("behaviour") != "continuous":
        out.append("a composed loop must be a continuous layer")
    if c.get("order") != "sequential":
        out.append('continuity.order must be "sequential": random regions cut the music off the bar line')
    if c.get("gain_drift_db"):
        out.append("continuity.gain_drift_db must be 0: level wobble on music sounds like a mixing fault")
    if len(layer.get("source", {}).get("asset_ids", [])) != 1:
        out.append("pin exactly one asset: the sequential joins are sample-exact only within one take")
    if asset.get("segments"):
        out.append(f"{asset['id']} has segments; a composed take plays whole")
    if frames is None or not sample_rate:
        out.append(f"{asset['id']} is not cached: its length (loop + {SEGMENT_XFADE_S:g} s) could not be checked")
        return out
    step, head = int(round(SEGMENT_S * sample_rate)), int(round(SEGMENT_XFADE_S * sample_rate))
    loop = frames - head
    if loop <= 0 or loop % step:
        out.append(f"{asset['id']} is {frames} frames; it must be a multiple of {step} (loop) plus {head} (head): "
                   f"off by {loop % step if loop > 0 else frames} frames. Use `python -m soundscape music fit`")
        return out
    dur = manifest.get("duration", {})
    if dur.get("mode") == "endless":
        cycle = int(round(dur["cycle_seconds"] * sample_rate))
        if cycle % loop:
            out.append(f"cycle_seconds {dur['cycle_seconds']:g} is not a multiple of the {loop / sample_rate:g} s loop: "
                       "the music would drift against the evolution")
    return out
