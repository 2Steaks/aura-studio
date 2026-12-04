"""Endless playback: windowed streaming, calibrated loudness, seek/resume, transitions.

    player = Player(manifest)               # calibrates loudness once
    block = player.read(30.0)               # next 30 s of stereo audio
    state = player.state()                  # JSON-serialisable
    Player.resume(manifest, state)          # continues sample-exactly
    player.transition_to(other, at_s=600, duration_s=60)

Memory stays bounded however long it runs: audio is never kept, only small
per-window statistics and band envelopes for the repetition scan.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import soundfile as sf

from . import dsp
from .analysis import ENV_FRAME_S, EnvelopeTracker, detect_clicks, repetition_scan
from .assets import Catalogue
from .engine import FILTER_SETTLE_S, LIMITER_LOOKAHEAD_S, Engine

CALIBRATION_S = 300.0
WINDOW_S = 30.0

# Organic transitions (ADR-017): (start, end) as fractions of the transition, per role.
FADE_OUT = {"event": (0.0, 0.5), "accent": (0.0, 0.4), "texture": (0.15, 0.75), "bed": (0.3, 1.0)}
FADE_IN = {"bed": (0.0, 0.6), "texture": (0.2, 0.8), "event": (0.45, 1.0), "accent": (0.6, 1.0)}


def _ramp(x: np.ndarray, a: float, b: float, rising: bool) -> np.ndarray:
    u = np.clip((x - a) / max(1e-9, b - a), 0, 1)
    return np.sin(u * np.pi / 2) if rising else np.cos(u * np.pi / 2)


def calibrate(engine: Engine, seconds: float = CALIBRATION_S) -> float:
    """Constant gain (dB) that puts the piece at its loudness target, measured over the
    first `seconds` (one cycle at most). Deterministic: same manifest -> same gain."""
    span = min(seconds, engine.span)
    mix, _ = engine.render_window(0.0, span)
    return float(engine.m["mix"]["target_integrated_lufs"] - dsp.integrated_lufs(mix[: int(span * engine.sr)], engine.sr))


@dataclass
class _Transition:
    to: "Player"
    at_s: float
    duration_s: float


@dataclass
class Player:
    manifest: dict
    catalogue: Catalogue | None = None
    sample_rate: int | None = None
    binaural: bool | None = None
    position_s: float = 0.0
    gain_db: float | None = None
    monitor: bool = True
    _transition: _Transition | None = field(default=None, repr=False)

    def __post_init__(self):
        self.engine = Engine(self.manifest, self.catalogue, sample_rate=self.sample_rate, binaural=self.binaural)
        self.sr = self.engine.sr
        if self.gain_db is None:
            self.gain_db = calibrate(self.engine)
        self.ceiling = self.manifest["mix"]["max_true_peak_dbtp"] - 0.3
        self.log: list[dict] = []
        self.env = EnvelopeTracker(self.sr) if self.monitor else None

    # ----- state -----

    def state(self) -> dict:
        m = self.manifest
        return {"manifest_id": m["id"], "revision": m["provenance"]["revision"], "seed": m["seed"],
                "position_s": self.position_s, "gain_db": self.gain_db, "sample_rate": self.sr,
                "binaural": self.engine.binaural}

    @classmethod
    def resume(cls, manifest: dict, state: dict, catalogue: Catalogue | None = None, **kw) -> "Player":
        m = manifest
        if (m["id"], m["provenance"]["revision"], m["seed"]) != (state["manifest_id"], state["revision"], state["seed"]):
            raise ValueError("state belongs to a different manifest, revision or seed")
        return cls(m, catalogue, sample_rate=state["sample_rate"], binaural=state["binaural"],
                   position_s=state["position_s"], gain_db=state["gain_db"], **kw)

    def transition_to(self, other: dict, at_s: float, duration_s: float = 60.0,
                      catalogue: Catalogue | None = None) -> None:
        """Hand over to another soundscape: old events thin out first and old beds last,
        new beds arrive first and new events last (ADR-017)."""
        if at_s < self.position_s:
            raise ValueError("transition must start at or after the current position")
        nxt = Player(other, catalogue or self.catalogue, sample_rate=self.sr, binaural=self.engine.binaural, monitor=False)
        self._transition = _Transition(nxt, at_s, duration_s)

    # ----- audio -----

    def _recorded(self, engine: Engine) -> set:
        return {lid for lid, l in engine.layers.items() if l["behaviour"] == "continuous"
                and engine.used[lid] and all(r.method == "recording" for _, r in engine.used[lid])}

    def _block(self, engine: Engine, t0: float, t1: float, gain_db: float, layer_gain=None, stems: bool = False):
        """Gained, pre-limiter audio for [t0 - settle, t1 + lookahead) (settle trimmed later)."""
        pre = min(FILTER_SETTLE_S, t0)
        mix, st = engine.render_window(t0 - pre, t1, layer_gain=layer_gain, post_s=LIMITER_LOOKAHEAD_S, keep_stems=stems)
        g = 10 ** (gain_db / 20)
        if stems:
            k, n = int(round(pre * self.sr)), int(round((t1 - t0) * self.sr))
            self._stems = {lid: v[k:k + n] * g for lid, v in st.items()}
        return mix * g, pre

    def read(self, seconds: float = WINDOW_S) -> np.ndarray:
        t0, t1 = self.position_s, self.position_s + seconds
        n = int(round(seconds * self.sr))
        tr = self._transition
        self._stems = None
        if tr is None or t1 <= tr.at_s:
            mix, pre = self._block(self.engine, t0, t1, self.gain_db,
                                   stems=self.monitor and bool(self._recorded(self.engine)))
        elif t0 >= tr.at_s + tr.duration_s:
            return self._switch_and_read(seconds)
        else:
            T, D = tr.at_s, tr.duration_s
            out_gain = lambda lid, role, t: _ramp((t - T) / D, *FADE_OUT[role], rising=False)   # noqa: E731
            in_gain = lambda lid, role, t: _ramp(t / D, *FADE_IN[role], rising=True)            # noqa: E731
            a, pre = self._block(self.engine, t0, t1, self.gain_db, out_gain)
            b_t0 = max(0.0, t0 - T)
            b, b_pre = self._block(tr.to.engine, b_t0, t1 - T, tr.to.gain_db, in_gain)
            mix = a
            off = int(round((max(T, t0) - t0 + pre) * self.sr)) - int(round(b_pre * self.sr))
            k = min(len(b), len(mix) - off)
            mix[off:off + k] += b[:k]
            self.ceiling = min(self.ceiling, tr.to.ceiling)
        out = dsp.limit(mix, self.sr, self.ceiling)
        s = int(round(pre * self.sr))
        block = out[s:s + n]
        self._monitor(block, t0, t1)
        self.position_s = t1
        if tr is not None and t1 >= tr.at_s + tr.duration_s:
            self._finish_transition()
        return block

    def _finish_transition(self):
        tr = self._transition
        nxt = tr.to
        nxt.position_s = self.position_s - tr.at_s
        self.log.append({"event": "transition-complete", "at_s": self.position_s, "to": nxt.manifest["id"]})
        self.manifest, self.engine, self.gain_db = nxt.manifest, nxt.engine, nxt.gain_db
        self.ceiling = nxt.ceiling
        self._offset = getattr(self, "_offset", 0.0) + tr.at_s
        self.position_s = nxt.position_s
        self._transition = None

    def _switch_and_read(self, seconds):
        self.position_s = self._transition.at_s + self._transition.duration_s
        self._finish_transition()
        return self.read(seconds)

    # ----- monitoring -----

    def _monitor(self, block, t0, t1):
        if not self.monitor:
            return
        sr = self.sr
        evs = self.engine.events_between(t0 - 1, t1)
        onsets = [e.onset_s - t0 for lid, v in evs.items() if self.engine.used[lid] for e in v]
        tr = self._transition
        if tr is not None and t1 > tr.at_s:   # the incoming piece's events are planned too
            b = tr.to.engine.events_between(max(0.0, t0 - tr.at_s - 1), t1 - tr.at_s)
            onsets += [e.onset_s + tr.at_s - t0 for lid, v in b.items() if tr.to.engine.used[lid] for e in v]
        top = min(self.manifest["mix"].get("master", {}).get("lowpass_hz", 16000), 16000, sr * 0.45)
        kw = dict(band=(0.75 * top, top), ref_band=(0.2 * top, 0.45 * top))
        if self._stems:   # recordings carry natural transients: only check what the engine edits
            from .analysis import scoped_clicks
            clicks = scoped_clicks(self._stems, self._recorded(self.engine), sr, onsets, kw, t0, t1)
        else:
            clicks = detect_clicks(block, sr, onsets, **kw)
        from .analysis import _kweighted_power
        p = _kweighted_power(block, sr)
        b = int(0.4 * sr)
        blocks = p[: len(p) // b * b].reshape(-1, b).mean(axis=1)
        offset = getattr(self, "_offset", 0.0)
        self.log.append({
            "t0": round(t0 + offset, 3), "t1": round(t1 + offset, 3), "manifest": self.manifest["id"],
            "lufs": round(float(dsp.integrated_lufs(block, sr)), 2) if len(block) > sr else None,
            "true_peak_dbtp": round(dsp.true_peak_dbtp(block), 2),
            "clicks_s": None if clicks is None else [round(c + t0 + offset, 3) for c in clicks],
            "_block_powers": blocks.tolist(),
            "lufs_first_3s": round(float(dsp.integrated_lufs(block[: 3 * sr], sr)), 2) if len(block) >= 3 * sr else None,
            "lufs_last_3s": round(float(dsp.integrated_lufs(block[-3 * sr:], sr)), 2) if len(block) >= 3 * sr else None,
        })
        self.env.push(block)

    def summary(self) -> dict:
        """Whole-session measurements from the per-window log (no audio needed)."""
        wins = [w for w in self.log if "t0" in w]
        powers = np.concatenate([np.array(w["_block_powers"]) for w in wins]) if wins else np.zeros(0)
        lk = -0.691 + 10 * np.log10(np.maximum(powers, 1e-14))
        gated = lk[lk > -70]
        rel = 10 * np.log10(np.mean(10 ** (gated / 10))) - 10 if len(gated) else -70
        integ = -0.691 + 10 * np.log10(np.mean(powers[(lk > -70) & (lk > rel)])) if len(gated) else None
        lufs = [w["lufs"] for w in wins if w["lufs"] is not None]
        rep = repetition_scan(self.env.envelopes(), ENV_FRAME_S) if self.env is not None else None
        # 10 s loudness from 400 ms blocks (25 per window)
        p10 = powers[: len(powers) // 25 * 25].reshape(-1, 25).mean(axis=1) if len(powers) >= 50 else np.zeros(0)
        l10 = -0.691 + 10 * np.log10(np.maximum(p10, 1e-14))
        # Level change across each window boundary (last 3 s vs first 3 s). Cycle seams are
        # judged against ordinary boundaries: natural variation (a gust, a drip shower) moves
        # 3 s loudness too, so a seam only matters if it is an outlier.
        seams, ordinary = [], []
        span = self.engine.span if self.engine.endless else None
        for a, b in zip(wins, wins[1:]):
            if a["lufs_last_3s"] is None or b["lufs_first_3s"] is None or a["manifest"] != b["manifest"]:
                continue
            d = abs(a["lufs_last_3s"] - b["lufs_first_3s"])
            (seams if span and abs(b["t0"] % span) < 1e-6 else ordinary).append(round(d, 2))
        p95 = float(np.percentile(ordinary, 95)) if len(ordinary) >= 5 else None
        seam_excess = round(max(0.0, max(seams) - p95), 2) if seams and p95 is not None else None
        return {
            "duration_s": wins[-1]["t1"] if wins else 0,
            "max_short_term_lufs_delta_10s": round(float(np.max(np.abs(np.diff(l10)))), 2) if len(l10) > 1 else None,
            "cycle_seam_deltas_lu": seams,
            "boundary_delta_p95_lu": round(p95, 2) if p95 is not None else None,
            "cycle_seam_excess_lu": seam_excess,
            "integrated_lufs": round(float(integ), 2) if integ is not None else None,
            "window_lufs_range": [min(lufs), max(lufs)] if lufs else None,
            "max_window_step_lu": round(max((abs(a - b) for a, b in zip(lufs, lufs[1:])), default=0), 2),
            "max_true_peak_dbtp": max((w["true_peak_dbtp"] for w in wins), default=None),
            "clicks_s": None if any(w["clicks_s"] is None for w in wins) else [c for w in wins for c in w["clicks_s"]],
            "repetition": rep,
            "transitions": [w for w in self.log if w.get("event") == "transition-complete"],
        }


def evaluate(manifest: dict, summary: dict) -> list[dict]:
    """Apply the manifest's quality checks to a stream summary. Checks that need stems
    or per-layer data (audibility) are measured on fixed renders, not streams."""
    metrics = {
        "integrated_lufs_abs_error": None if summary["integrated_lufs"] is None
        else abs(summary["integrated_lufs"] - manifest["mix"]["target_integrated_lufs"]),
        "true_peak_dbtp": summary["max_true_peak_dbtp"],
        "click_count": None if summary["clicks_s"] is None else float(len(summary["clicks_s"])),
        "max_short_term_lufs_delta_10s": summary["max_short_term_lufs_delta_10s"],
        "cycle_seam_excess_lu": summary["cycle_seam_excess_lu"],
        "max_repetition_similarity": (summary["repetition"] or {}).get("max_similarity"),
        "near_repeat_count": None if summary["repetition"] is None else float(len(summary["repetition"]["near_repeats"])),
    }
    out = []
    for c in manifest["quality"].get("checks", []):
        v = None if "layer" in c else metrics.get(c.get("metric"))
        if v is None or "threshold" not in c:
            out.append({"id": c["id"], "status": "not-measured"})
            continue
        ok = {"<": v < c["threshold"], "<=": v <= c["threshold"], ">": v > c["threshold"],
              ">=": v >= c["threshold"], "==": v == c["threshold"]}[c.get("comparison", "<=")]
        out.append({"id": c["id"], "status": "pass" if ok else "fail", "value": round(v, 3), "threshold": c["threshold"]})
    return out


def stream_to_file(player: Player, path: str | Path, seconds: float, window_s: float = WINDOW_S,
                   bit_depth: int = 24, progress=None) -> dict:
    """Render `seconds` of playback to a WAV, one window at a time (bounded memory)."""
    subtype = {16: "PCM_16", 24: "PCM_24", 32: "FLOAT"}[bit_depth]
    done = 0.0
    with sf.SoundFile(str(path), "w", player.sr, 2, subtype=subtype) as f:
        while done < seconds - 1e-9:
            step = min(window_s, seconds - done)
            f.write(player.read(step))
            done += step
            if progress:
                progress(done)
    return player.summary()


def save_state(player: Player, path: str | Path):
    Path(path).write_text(json.dumps(player.state(), indent=2))
