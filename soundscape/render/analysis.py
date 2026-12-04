"""S09-lite: automated measurements for a render, keyed to manifest quality.checks metric names.

Implemented: loudness (integrated, momentary, short-term, LRA), true peak, abrupt
level changes, transient ceiling, cycle seam, onset aperiodicity, bird activity,
event audibility (event-to-masker ratio from stems).
Clicks: high-band burst detector that ignores planned event onsets (detect_clicks).
"""
from __future__ import annotations

import numpy as np
import pyloudnorm as pyln

from . import dsp
from .timeline import Timeline


def _kweighted_power(x, sr):
    meter = pyln.Meter(sr)
    y = np.array(x, dtype=np.float64, copy=True)
    for f in meter._filters.values():          # pyloudnorm's BS.1770 K-weighting stages
        for ch in range(y.shape[1]):
            y[:, ch] = f.apply_filter(y[:, ch])
    return np.sum(y ** 2, axis=1)              # channel gains are 1.0 for L/R


def loudness_series(x, sr, win_s, hop_s=0.1):
    p = _kweighted_power(x, sr)
    c = np.concatenate([[0], np.cumsum(p)])
    w, h = int(win_s * sr), int(hop_s * sr)
    starts = np.arange(0, len(p) - w + 1, h)
    ms = (c[starts + w] - c[starts]) / w
    return -0.691 + 10 * np.log10(np.maximum(ms, 1e-12)), starts / sr


def lra(short_term):
    """EBU Tech 3342 loudness range (absolute gate -70, relative gate -20 LU)."""
    st = short_term[short_term > -70]
    if len(st) < 2:
        return 0.0
    rel = 10 * np.log10(np.mean(10 ** (st / 10))) - 20
    st = st[st > rel]
    return float(np.percentile(st, 95) - np.percentile(st, 10)) if len(st) > 1 else 0.0


def ioi_autocorrelation_peak(onsets, max_lag=10):
    ioi = np.diff(np.sort(onsets))
    if len(ioi) < max_lag + 5:
        return None
    z = (ioi - ioi.mean()) / (ioi.std() or 1)
    return float(max(abs(np.mean(z[:-k] * z[k:])) for k in range(1, max_lag + 1)))


def ioi_cv(onsets):
    """Coefficient of variation of inter-onset intervals: ~0 periodic, ~1 Poisson, >1 clustered."""
    ioi = np.diff(np.sort(onsets))
    if len(ioi) < 8:
        return None
    return float(ioi.std() / ioi.mean()) if ioi.mean() > 0 else None


def detect_clicks(audio, sr, exclude_onsets=(), band=(12000, 16000), ref_band=(3000, 7000),
                  ratio_db=24.0, flatness_db=-24.0, floor_dbfs=-62.0):
    """Count discontinuities (clicks/pops) that are not planned events.

    A click is (1) a sudden burst in a high band, ratio_db above the median of the
    surrounding 50 ms, and (2) spectrally flat: its high-band excess is within
    flatness_db of its mid-band excess (excess = rise over the local median). Natural transients from the models (drip
    ticks, rustle grains) roll off well before the high band, so they fail (2).
    Bins near planned event onsets are ignored. Bins are 1 ms. High-band peaks under
    floor_dbfs are ignored (inaudible in a mix at ambient loudness); impulses of
    about -40 dBFS and above are found reliably (tests).
    """
    from scipy.ndimage import median_filter
    mono = audio.mean(axis=1) if audio.ndim == 2 else audio
    hi_top = min(band[1], sr * 0.45)
    if band[0] >= hi_top or band[0] < 9000:
        return None        # not measurable: the top band overlaps intended content (low sample rate or dark master)
    b = int(sr / 1000)
    k = len(mono) // b

    def bin_peaks(lo, hi):
        x = np.abs(dsp.bandpass(mono, lo, hi, sr, order=4))
        return x[: k * b].reshape(k, b).max(axis=1)

    hp, mp = bin_peaks(band[0], hi_top), bin_peaks(*ref_band)
    base = median_filter(hp, size=51, mode="nearest") + 1e-12
    # compare each band's *excess* over its local median: the transient's own spectrum
    h_ex = np.maximum(hp - base, 0)
    m_ex = np.maximum(mp - median_filter(mp, size=51, mode="nearest"), 1e-12)
    hit = (hp / base > 10 ** (ratio_db / 20)) & (hp > 10 ** (floor_dbfs / 20)) & (h_ex / m_ex > 10 ** (flatness_db / 20))
    mask = np.ones(k, bool)
    for t in exclude_onsets:   # onset plus its early reflections (pre-delay + up to ~60 ms)
        a = int((t - 0.01) * 1000)
        mask[max(0, a):max(0, a + 130)] = False
    clicks = []
    for i in np.nonzero(hit & mask)[0]:
        if not clicks or i - clicks[-1] > 5:
            clicks.append(int(i))
    return [round(i / 1000, 3) for i in clicks]


def scoped_clicks(stems: dict, recorded: set, sr: int, onsets, kw: dict, t0: float, t1: float):
    """Clicks the engine could have caused: in non-recorded layers (synthesis, phrase cuts)
    anywhere, and in recorded continuous layers only around segment joins. Stems start at t0."""
    from .engine import SEGMENT_S, SEGMENT_XFADE_S
    other = [v for k, v in stems.items() if k not in recorded]
    clicks = detect_clicks(sum(other).astype(np.float64), sr, onsets, **kw) if other else []
    if clicks is None:
        return None
    joins = [t - t0 for i in range(int(t0 // SEGMENT_S), int(t1 // SEGMENT_S) + 2)
             for t in (i * SEGMENT_S, i * SEGMENT_S + SEGMENT_XFADE_S) if t0 <= t <= t1 and i > 0]
    for lid in recorded & set(stems):
        hits = detect_clicks(stems[lid].astype(np.float64), sr, [], **kw) or []
        clicks += [h for h in hits if any(abs(h - j) < 0.1 for j in joins)]
    return sorted(clicks)


def event_to_masker_db(stem, rest, events, sr, band=(500, 8000), win_s=0.03):
    """Median over events of (event energy / everything-else energy) in band, in a short window at onset."""
    if not events:
        return None
    s = dsp.bandpass(stem.mean(axis=1), *band, sr)
    r = dsp.bandpass(rest.mean(axis=1), *band, sr)
    vals = []
    for e in events:
        # short transients: 30 ms at onset; slow events (gusts, phrases): their whole body
        w = int((win_s if e.duration_s < 0.5 else e.duration_s) * sr)
        a = int(e.onset_s * sr)
        es, er = np.mean(s[a:a + w] ** 2), np.mean(r[a:a + w] ** 2)
        if es > 0 and er > 0:
            vals.append(10 * np.log10(es / er))
    return float(np.median(vals)) if vals else None


def analyse(audio, sr, manifest: dict, timeline: Timeline, stems: dict | None = None) -> dict:
    mix = manifest["mix"]
    fixed = manifest["duration"]["mode"] == "fixed"
    st, st_t = loudness_series(audio, sr, 3.0, 1.0)
    mom, _ = loudness_series(audio, sr, 0.4, 0.1)
    ten, ten_t = loudness_series(audio, sr, 10.0, 10.0)
    edge = 10.0 if fixed else 0.0                       # ignore deliberate fades
    inner = (ten_t >= edge) & (ten_t + 10 <= len(audio) / sr - edge)
    ten_in = ten[inner]
    st_full = np.interp(np.arange(len(mom)) * 0.1, st_t, st)
    inner_m = (np.arange(len(mom)) * 0.1 >= edge) & (np.arange(len(mom)) * 0.1 <= len(audio) / sr - edge - 0.4)

    metrics = {
        "integrated_lufs": dsp.integrated_lufs(audio, sr),
        "true_peak_dbtp": dsp.true_peak_dbtp(audio),
        "loudness_range_lu": lra(st),
        "max_short_term_lufs_delta_10s": float(np.max(np.abs(np.diff(ten_in)))) if len(ten_in) > 1 else 0.0,
        "max_momentary_minus_short_term_lu": float(np.max((mom - st_full)[inner_m])) if inner_m.any() else 0.0,
    }
    # Abruptness = how fast the *sustained* level moves. A 3 s median of momentary
    # loudness ignores single transients (drips); diff over 1 s gives LU/s.
    from scipy.ndimage import median_filter
    sustained = median_filter(mom, size=31, mode="nearest")
    rate = np.abs(sustained[10:] - sustained[:-10])
    metrics["max_sustained_level_change_lu_per_s"] = float(np.max(rate[inner_m[:-10]])) if inner_m[:-10].any() else 0.0
    rendered = set(stems) if stems is not None else set(timeline.events)
    onsets = [e.onset_s for lid, evs in timeline.events.items() if lid in rendered for e in evs]
    top = min(mix.get("master", {}).get("lowpass_hz", 16000), 16000, sr * 0.45)
    kw = dict(band=(0.75 * top, top), ref_band=(0.2 * top, 0.45 * top))
    recorded = {l["id"] for l in manifest["layers"] if l["behaviour"] == "continuous" and l["source"]["type"] == "recording"}
    if stems and recorded & set(stems):
        # Field recordings contain natural clicks (twigs, drips); the engine can only add
        # clicks in synthesised/edited layers or at segment joins, so look there only.
        clicks = scoped_clicks(stems, recorded, sr, onsets, kw, 0.0, len(audio) / sr)
        metrics["click_scope"] = "synthesised/edited layers + recording joins"
    else:
        clicks = detect_clicks(audio, sr, onsets, **kw)
    metrics["click_count"] = None if clicks is None else len(clicks)
    metrics["click_times_s"] = None if clicks is None else clicks[:20]
    metrics["integrated_lufs_abs_error"] = abs(metrics["integrated_lufs"] - mix["target_integrated_lufs"])
    if not fixed:
        a, _ = loudness_series(audio[: 3 * sr], sr, 3.0, 3.0)
        b, _ = loudness_series(audio[-3 * sr:], sr, 3.0, 3.0)
        metrics["short_term_lufs_delta_at_cycle_boundary"] = float(abs(a[0] - b[0]))

    per_layer = {}
    for lid, evs in timeline.events.items():
        on = [e.onset_s for e in evs]
        per_layer[lid] = {"events": len(evs), "onset_interval_cv": ioi_cv(on),
                          "onset_interval_autocorrelation_peak": ioi_autocorrelation_peak(on)}

    bio = {s["id"] for s in manifest["environment"]["sound_sources"] if s["category"] == "biophony"}
    bird_layers = [l["id"] for l in manifest["layers"] if l["source_ref"] in bio]
    active = np.zeros(int(timeline.duration_s * 10) + 1, bool)
    for lid in bird_layers:
        if stems is not None and lid not in stems:
            continue  # layer not rendered: its planned events are not heard
        for e in timeline.events.get(lid, []):
            active[int(e.onset_s * 10):int((e.onset_s + e.duration_s) * 10)] = True
    metrics["bird_active_fraction"] = float(active.mean())

    if stems:
        total = sum(stems.values())
        for lid, stem in stems.items():
            if lid in timeline.events:
                per_layer[lid]["event_to_masker_db"] = event_to_masker_db(stem, total - stem, timeline.events[lid], sr)

    checks = []
    for c in manifest["quality"].get("checks", []):
        v = per_layer.get(c["layer"], {}).get(c.get("metric")) if "layer" in c else metrics.get(c.get("metric"))
        if v is None or "threshold" not in c:
            checks.append({"id": c["id"], "status": "not-measured", "metric": c.get("metric"),
                           **({"layer": c["layer"]} if "layer" in c else {})})
            continue
        ok = {"<": v < c["threshold"], "<=": v <= c["threshold"], ">": v > c["threshold"],
              ">=": v >= c["threshold"], "==": v == c["threshold"]}[c.get("comparison", "<=")]
        checks.append({"id": c["id"], "status": "pass" if ok else "fail", "value": round(v, 3), "threshold": c["threshold"],
                       **({"layer": c["layer"]} if "layer" in c else {})})
    lra_max = mix.get("max_loudness_range_lu")
    if lra_max is not None:
        checks.append({"id": "loudness-range", "status": "pass" if metrics["loudness_range_lu"] <= lra_max else "fail",
                       "value": round(metrics["loudness_range_lu"], 2), "threshold": lra_max})
    if metrics["click_count"] is not None:
        metrics["click_count"] = float(metrics["click_count"])
    return {"metrics": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in metrics.items()},
            "layers": per_layer, "checks": checks}


# ---------- long-session analysis (streaming-friendly) ----------

ENV_BANDS = ((150, 600), (600, 2500), (2500, 8000))
ENV_FRAME_S = 0.02


class EnvelopeTracker:
    """Band envelopes (20 ms log-RMS in 3 bands) computed window by window with
    filter state carried across windows, so a stream can be scanned for repetition
    without keeping its audio."""

    def __init__(self, sr: int):
        from scipy import signal
        self.sr = sr
        self.sos = [signal.butter(2, [lo, min(hi, sr * 0.45)], "bp", fs=sr, output="sos") for lo, hi in ENV_BANDS]
        self.zi = [np.zeros((s.shape[0], 2)) for s in self.sos]
        self.frame = int(ENV_FRAME_S * sr)
        self.carry = np.zeros((len(ENV_BANDS), 0))
        self.frames: list[np.ndarray] = []

    def push(self, audio: np.ndarray):
        from scipy import signal
        mono = audio.mean(axis=1) if audio.ndim == 2 else audio
        bands = []
        for k, sos in enumerate(self.sos):
            y, self.zi[k] = signal.sosfilt(sos, mono, zi=self.zi[k])
            bands.append(y)
        y = np.concatenate([self.carry, np.array(bands) ** 2], axis=1)
        n = y.shape[1] // self.frame
        if n:
            self.frames.append(10 * np.log10(y[:, : n * self.frame].reshape(len(self.sos), n, self.frame).mean(axis=2) + 1e-14))
        self.carry = y[:, n * self.frame:]

    def envelopes(self) -> np.ndarray:
        return np.concatenate(self.frames, axis=1) if self.frames else np.zeros((len(ENV_BANDS), 0))


def repetition_scan(env: np.ndarray, frame_s: float = ENV_FRAME_S, min_lag_s: float = 30.0,
                    patch_s: float = 6.0, hop_s: float = 3.0, threshold: float = 0.8) -> dict:
    """Find passages whose fine temporal structure recurs (looped or reused material).

    Each band's log envelope is detrended (1 s moving average removed), so steady
    textures look like uncorrelated noise and only *specific* patterns of events
    match. For every patch, the normalised cross-correlation against all earlier
    material at least min_lag_s back is computed per band (FFT); the score is the
    best band. Independent random material scores ~0.1-0.4; reused material ~1.
    """
    from scipy.ndimage import uniform_filter1d
    from scipy.signal import fftconvolve
    B, N = env.shape
    P, H, G = int(patch_s / frame_s), int(hop_s / frame_s), int(min_lag_s / frame_s)
    if N < P + G:
        return {"max_similarity": None, "repeats": [], "near_repeats": []}
    d = env - uniform_filter1d(env, size=int(1.0 / frame_s), axis=1, mode="nearest")
    d = d / (d.std(axis=1, keepdims=True) + 1e-9)
    c2 = np.concatenate([np.zeros((B, 1)), np.cumsum(d ** 2, axis=1)], axis=1)
    best, repeats = 0.0, []
    for i in range(G, N - P + 1, H):
        q = d[:, i:i + P]
        q = q - q.mean(axis=1, keepdims=True)
        qn = np.sqrt((q ** 2).sum(axis=1)) + 1e-9
        hist = d[:, : i - G + P]
        if hist.shape[1] < P:
            continue
        wn = np.sqrt(c2[:, P:hist.shape[1] + 1] - c2[:, : hist.shape[1] - P + 1]) + 1e-9
        score = np.zeros(hist.shape[1] - P + 1)
        for b in range(B):
            xc = fftconvolve(hist[b], q[b][::-1], mode="valid")
            score = np.maximum(score, xc / (qn[b] * wn[b]))
        j = int(np.argmax(score))
        if score[j] > best:
            best = float(score[j])
        if score[j] >= threshold:
            repeats.append({"at_s": round(i * frame_s, 2), "matches_s": round(j * frame_s, 2), "score": round(float(score[j]), 3)})
    near = [r for r in repeats if r["at_s"] - r["matches_s"] < NEAR_REPEAT_S]
    return {"max_similarity": round(best, 3), "repeats": repeats, "near_repeats": near}


NEAR_REPEAT_S = 120.0   # reuse closer than this is what listeners catch; distant reuse of a short phrase is like a real bird repeating itself


# ---------- reference benchmarking (Phase 4) ----------

OCTAVES = (63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)


def profile(audio: np.ndarray, sr: int) -> dict:
    """Level-independent description of a soundscape, comparable across recordings and renders.

    spectral_balance_db: octave-band energy relative to the 1 kHz band.
    onset_rate_per_min:  distinct transients (spectral flux peaks, 1-8 kHz).
    modulation_db:       how much band envelopes fluctuate in slow/medium/fast ranges
                         (0.1-1 Hz swells, 1-4 Hz bursts, 4-16 Hz grain), relative to mean level.
    stereo_correlation:  L/R correlation per band group (1 = mono, 0 = fully decorrelated).
    """
    from scipy import signal
    x = np.asarray(audio, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    mono = x.mean(axis=1)
    f, pxx = signal.welch(mono, sr, nperseg=8192)
    band = lambda c: pxx[(f >= c / np.sqrt(2)) & (f < c * np.sqrt(2))].sum() + 1e-20   # noqa: E731
    ref = band(1000)
    balance = {str(c): round(float(10 * np.log10(band(c) / ref)), 2) for c in OCTAVES if c * np.sqrt(2) < sr / 2}

    hop = int(0.01 * sr)
    _, _, Z = signal.stft(dsp.bandpass(mono, 1000, min(8000, sr * 0.45), sr), sr, nperseg=1024, noverlap=1024 - hop)
    mag = np.log1p(100 * np.abs(Z))
    flux = np.maximum(np.diff(mag, axis=1), 0).sum(axis=0)
    flux = flux - np.convolve(flux, np.ones(51) / 51, mode="same")          # local baseline
    thr = np.median(flux) + 4 * (np.median(np.abs(flux - np.median(flux))) + 1e-12)
    peaks, _ = signal.find_peaks(flux, height=thr, distance=int(0.05 / 0.01))
    onset_rate = len(peaks) / (len(mono) / sr / 60)

    env = EnvelopeTracker(sr)
    env.push(x)
    E = env.envelopes()                       # bands x frames (log, 20 ms)
    fs_env = 1 / ENV_FRAME_S
    mods = {}
    for name, (lo, hi) in {"swell_0.1-1Hz": (0.1, 1), "burst_1-4Hz": (1, 4), "grain_4-16Hz": (4, 16)}.items():
        if E.shape[1] > 4 * fs_env / lo:
            sos = signal.butter(2, [lo, min(hi, fs_env * 0.45)], "bp", fs=fs_env, output="sos")
            mods[name] = round(float(np.mean([np.std(signal.sosfiltfilt(sos, e)) for e in E])), 2)
    corr = {}
    for name, (lo, hi) in {"low": (60, 400), "mid": (400, 3000), "high": (3000, min(12000, sr * 0.45))}.items():
        l, r = dsp.bandpass(x[:, 0], lo, hi, sr), dsp.bandpass(x[:, 1], lo, hi, sr)
        corr[name] = round(float(np.corrcoef(l, r)[0, 1]), 3) if np.std(l) > 0 and np.std(r) > 0 else 1.0
    st, _ = loudness_series(x, sr, 3.0, 1.0)
    return {
        "duration_s": round(len(mono) / sr, 1),
        "spectral_balance_db": balance,
        "onset_rate_per_min": round(onset_rate, 1),
        "modulation_db": mods,
        "stereo_correlation": corr,
        "loudness_range_lu": round(lra(st), 2),
    }


def compare_profiles(render: dict, reference: dict) -> dict:
    """Differences render - reference, plus plain-language findings for the mixing skill."""
    bands = [b for b in reference["spectral_balance_db"] if b in render["spectral_balance_db"]]
    spec = {b: round(render["spectral_balance_db"][b] - reference["spectral_balance_db"][b], 1) for b in bands}
    mods = {k: round(render["modulation_db"][k] - reference["modulation_db"][k], 2)
            for k in reference["modulation_db"] if k in render["modulation_db"]}
    corr = {k: round(render["stereo_correlation"][k] - reference["stereo_correlation"][k], 3) for k in reference["stereo_correlation"]}
    ratio = (render["onset_rate_per_min"] + 1) / (reference["onset_rate_per_min"] + 1)
    findings = []
    for b, d in spec.items():
        if abs(d) >= 6:
            findings.append(f"{b} Hz band {'+' if d > 0 else ''}{d} dB vs reference (relative to 1 kHz)")
    if ratio > 1.6 or ratio < 1 / 1.6:
        findings.append(f"onset density x{ratio:.1f} vs reference ({render['onset_rate_per_min']} vs {reference['onset_rate_per_min']} /min)")
    for k, d in mods.items():
        if abs(d) >= 1.5:
            findings.append(f"envelope {k} {'more' if d > 0 else 'less'} active than reference ({d:+.1f} dB)")
    for k, d in corr.items():
        if abs(d) >= 0.3:
            findings.append(f"{k} band stereo {'narrower' if d > 0 else 'wider'} than reference (corr {d:+.2f})")
    lra_d = render["loudness_range_lu"] - reference["loudness_range_lu"]
    if abs(lra_d) >= 3:
        findings.append(f"loudness range {lra_d:+.1f} LU vs reference")
    spec_dist = float(np.sqrt(np.mean(np.square(list(spec.values()))))) if spec else None
    return {"spectral_diff_db": spec, "spectral_rms_diff_db": round(spec_dist, 2) if spec_dist is not None else None,
            "onset_rate_ratio": round(ratio, 2), "modulation_diff_db": mods, "stereo_corr_diff": corr,
            "loudness_range_diff_lu": round(lra_d, 2), "findings": findings}


def compare_to_references(render: dict, refs: list[dict], margin_db: float = 3.0) -> dict:
    """Judge a render against the *range* spanned by several real recordings of the same
    kind of place. Real recordings differ a lot (mic, distance, weather, background), so a
    render is only flagged where it falls outside every reference, by more than a margin."""
    out: dict = {"features": {}, "findings": [], "references": len(refs)}

    def judge(name, value, values, margin, unit, fmt="{:+.1f}"):
        lo, hi = min(values) - margin, max(values) + margin
        outside = 0.0 if lo <= value <= hi else (value - hi if value > hi else value - lo)
        out["features"][name] = {"render": round(value, 2), "reference_range": [round(min(values), 2), round(max(values), 2)],
                                 "outside_by": round(outside, 2)}
        if outside:
            out["findings"].append(f"{name}: {value:.1f} vs real {min(values):.1f}..{max(values):.1f} ({fmt.format(outside)} {unit} outside)")

    for b in render["spectral_balance_db"]:
        vals = [r["spectral_balance_db"][b] for r in refs if b in r["spectral_balance_db"]]
        if vals:
            judge(f"balance_{b}Hz", render["spectral_balance_db"][b], vals, margin_db, "dB")
    for k in render["modulation_db"]:
        vals = [r["modulation_db"][k] for r in refs if k in r["modulation_db"]]
        if vals:
            judge(f"modulation_{k}", render["modulation_db"][k], vals, 0.5, "dB")
    for k in render["stereo_correlation"]:
        judge(f"stereo_corr_{k}", render["stereo_correlation"][k], [r["stereo_correlation"][k] for r in refs], 0.15, "")
    judge("onset_rate_log2", float(np.log2(render["onset_rate_per_min"] + 1)),
          [float(np.log2(r["onset_rate_per_min"] + 1)) for r in refs], 0.5, "octaves")
    judge("loudness_range_lu", render["loudness_range_lu"], [r["loudness_range_lu"] for r in refs], 1.5, "LU")
    n = len(out["features"])
    out["inside_fraction"] = round(sum(1 for f in out["features"].values() if f["outside_by"] == 0) / n, 3) if n else None
    return out
