"""Procedural sound models (engine-neutral names from the manifest).

Two kinds:
- event models: (params, ctx) -> mono float64 array, peak-normalised to 1.0
- continuous models: (params, ctx) -> (n, 2) float64 array, RMS-normalised to REF_RMS

Physically informed, not physically exact: each model captures the cues listeners
use to recognise the sound (resonance, decay, pitch glide, density, turbulence).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from scipy import signal

from .dist import param, sample

REF_RMS = 10 ** (-20 / 20)   # continuous reference: 0 dB gain = -20 dBFS RMS (events: 0 dB = 0 dBFS peak)


@dataclass
class Ctx:
    sr: int
    n: int                      # samples requested (events: nominal length; models may add tail)
    rng: np.random.Generator
    pitch_ratio: float = 1.0
    shared: dict = field(default_factory=dict)   # shared between hybrid components of one event


def _bounds(d, default):
    if d is None:
        return default
    if isinstance(d, (int, float)):
        return float(d), float(d)
    if d["dist"] in ("uniform", "truncnorm"):
        return d["min"], d["max"]
    if d["dist"] == "choose":
        return min(d["choices"]), max(d["choices"])
    if d["dist"] == "const":
        return d["value"], d["value"]
    return d["mean"] - 2 * d["std"], d["mean"] + 2 * d["std"]


def _soft_onset(x, sr, ms=0.5):
    """Raised-cosine onset: a real impact has a finite rise; a step from zero is a digital click."""
    k = min(len(x), max(2, int(sr * ms / 1000)))
    x[:k] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, k))
    return x


def _norm_peak(x):
    p = np.max(np.abs(x))
    return x / p if p > 0 else x


def _norm_rms(x):
    r = np.sqrt(np.mean(x ** 2))
    return x * (REF_RMS / r) if r > 0 else x


def smooth_random(n: int, sr: int, period_s: float, rng, lo=-1.0, hi=1.0) -> np.ndarray:
    """Slowly varying random curve: random points every period, cosine-interpolated."""
    k = int(np.ceil(n / sr / max(period_s, 0.05))) + 2
    pts = rng.uniform(lo, hi, k)
    x = np.arange(n) / sr / max(period_s, 0.05)
    i = np.floor(x).astype(int)
    f = 0.5 - 0.5 * np.cos(np.pi * (x - i))
    return pts[i] * (1 - f) + pts[i + 1] * f


MAX_MODE_HZ = 11000   # small water/leaf impacts carry little energy above this


def _modes(t, freqs, amps, decays, rng):
    out = np.zeros_like(t)
    for f, a, d in zip(freqs, amps, decays):
        ph = rng.uniform(0, 2 * np.pi)     # always drawn, so the RNG stream doesn't depend on the cap
        if f < MAX_MODE_HZ:
            out += a * np.exp(-t / d) * np.sin(2 * np.pi * f * t + ph)
    return out


def _tick(sr, rng, ms=1.0, hp=3000):
    """Impact transient, band-limited: real water impacts don't carry much energy above ~9 kHz."""
    n = max(8, int(sr * ms / 1000))
    x = rng.standard_normal(n) * np.exp(-np.linspace(0, 6, n))
    hi = min(hp * 3.5, 9000, sr * 0.45)
    return signal.sosfilt(signal.butter(2, [hp, hi], "bp", fs=sr, output="sos"), x)


# ---------- event models ----------

def drip_leaf_impact(p, c: Ctx):
    """Drop on a leaf: bright tick + a few damped, inharmonic leaf modes + occasional splash droplets."""
    r, sr = c.rng, c.sr
    decay = param(p, "impact_decay_ms", r, 50) / 1000
    f0 = param(p, "resonance_hz", r, 1800) * c.pitch_ratio
    size = param(p, "drop_size_mm", r, 4)
    n = int(sr * (decay * 6 + 0.04))
    t = np.arange(n) / sr
    freqs = [f0, f0 * r.uniform(1.45, 1.9), f0 * r.uniform(2.3, 3.2), f0 * r.uniform(0.55, 0.7)]
    body = _modes(t, freqs, [1, 0.5, 0.25, 0.35], [decay, decay * 0.6, decay * 0.35, decay * 0.8], r)
    x = body
    tick = _tick(sr, r, ms=r.uniform(0.4, 1.5), hp=2500)
    x[:len(tick)] += tick * r.uniform(0.6, 1.4)
    if r.random() < 0.4:  # secondary droplets
        for _ in range(r.integers(1, 4)):
            off = int(sr * r.uniform(0.006, 0.03))
            tk = _tick(sr, r, ms=0.4, hp=4000) * r.uniform(0.1, 0.35)
            x[off:off + len(tk)] += tk[: max(0, n - off)]
    x *= np.minimum(1, np.linspace(1, 0, n) * 4)  # tail fade
    return _norm_peak(_soft_onset(x, sr)) * min(1.0, (size / 6) ** 1.2 + 0.2)


def drip_resonant_plop(p, c: Ctx):
    """Drop into water (van den Doel bubble): rising-pitch damped sine after a soft impact."""
    r, sr = c.rng, c.sr
    f0 = param(p, "bubble_resonance_hz", r, 1100) * c.pitch_ratio
    ratio = param(p, "pitch_glide_ratio", r, 1.3)
    decay = param(p, "decay_ms", r, 80) / 1000
    n = int(sr * (decay * 6 + 0.03))
    t = np.arange(n) / sr
    f = f0 * (1 + (ratio - 1) * (1 - np.exp(-t / (decay * 0.7))))
    phase = 2 * np.pi * np.cumsum(f) / sr
    x = np.exp(-t / decay) * np.sin(phase)
    tick = _tick(sr, r, ms=2.0, hp=800) * 0.5
    x[:len(tick)] += tick
    if r.random() < 0.3:  # a second, smaller bubble
        off = int(sr * r.uniform(0.02, 0.06))
        f2 = f0 * r.uniform(1.4, 2.0)
        t2 = t[: n - off]
        x[off:] += _soft_onset(0.35 * np.exp(-t2 / (decay * 0.5)) * np.sin(2 * np.pi * f2 * t2 * (1 + 0.2 * t2 / decay)), sr)
    return _norm_peak(_soft_onset(x, sr))


def drip_membrane_thud(p, c: Ctx):
    """Heavy drop on taut canvas: low membrane modes + soft lowpassed impact."""
    r, sr = c.rng, c.sr
    size = param(p, "drop_size_mm", r, 6)
    decay = param(p, "thud_decay_ms", r, 120) / 1000
    f0 = (95 + 12 * (9 - size)) * c.pitch_ratio
    n = int(sr * (decay * 5 + 0.03))
    t = np.arange(n) / sr
    x = _modes(t, [f0, f0 * 1.59, f0 * 2.14, f0 * 2.3], [1, 0.6, 0.35, 0.3], [decay, decay * 0.7, decay * 0.5, decay * 0.4], r)
    imp = r.standard_normal(int(sr * 0.006)) * np.exp(-np.linspace(0, 5, int(sr * 0.006)))
    imp = signal.sosfilt(signal.butter(2, 1800, "lp", fs=sr, output="sos"), imp)
    x[:len(imp)] += imp * 1.5
    return _norm_peak(_soft_onset(x, sr))


def _gust_envelope(p, c: Ctx):
    if "envelope" in c.shared:
        return c.shared["envelope"]
    r, sr, n = c.rng, c.sr, c.n
    att = param(p, "gust_attack_s", r, 3)
    rel = param(p, "gust_release_s", r, 6)
    total = max(n / sr, att + rel)
    m = int(total * sr)
    t = np.arange(m) / sr
    # Attack/release are shaped in dB (even perceived swell), from -30 dB, smoothed at the ends.
    def swell(x):
        return 10 ** ((-30 * (1 - (0.5 - 0.5 * np.cos(np.pi * np.clip(x, 0, 1))))) / 20)
    env = np.where(t < att, swell(t / att), np.where(t < total - rel, 1.0, swell(1 - (t - (total - rel)) / rel)))
    env = env * np.minimum(1, np.minimum(t, total - t) / 0.05)   # no step at the very edges
    turb = param(p, "turbulence", r, 0.4)
    env = env * (1 + turb * 0.6 * smooth_random(m, sr, r.uniform(0.3, 0.8), r))
    env = np.clip(env, 0, None) ** 1.3
    c.shared["envelope"] = env
    return env


def wind_canopy_gust(p, c: Ctx):
    """Gust through foliage: noise shaped in the STFT domain by a moving spectral peak that rises with gust strength."""
    r, sr = c.rng, c.sr
    env = _gust_envelope(p, c)
    m = len(env)
    fc0 = param(p, "band_centre_hz", r, 500) * c.pitch_ratio
    nfft, hop = 2048, 512
    f, tt, Z = signal.stft(r.standard_normal(m), fs=sr, nperseg=nfft, noverlap=nfft - hop)
    e_frames = np.interp(tt, np.arange(m) / sr, env)
    fc = fc0 * (0.6 + 0.9 * e_frames) * (1 + 0.15 * smooth_random(len(tt), sr / hop, 0.7, r))
    lf = np.log2(np.maximum(f, 20))[:, None]
    shape = np.exp(-0.5 * ((lf - np.log2(fc)[None, :]) / 1.1) ** 2) + 0.08 / np.maximum(f, 20)[:, None] ** 0.3
    Z *= shape * e_frames[None, :]
    _, x = signal.istft(Z, fs=sr, nperseg=nfft, noverlap=nfft - hop)
    x = x[:m]
    x = signal.sosfilt(signal.butter(2, 40, "hp", fs=sr, output="sos"), x)
    return _norm_peak(x)


def foliage_rustle(p, c: Ctx):
    """Leaf rustle: dense micro-grains of bright noise whose density follows the (shared) gust envelope."""
    r, sr = c.rng, c.sr
    env = _gust_envelope(p, c)
    m = len(env)
    x = np.zeros(m + sr // 10)
    max_rate = param(p, "grains_per_second_max", r, 900)
    lam = (env ** 2) * max_rate / sr
    onsets = np.nonzero(r.random(m) < lam)[0]
    bank = []
    for _ in range(48):
        g = r.standard_normal(int(sr * r.uniform(0.002, 0.009)))
        g *= np.hanning(len(g))
        hi = min(r.uniform(6000, 11000), sr * 0.45)
        bank.append(signal.sosfilt(signal.butter(2, [min(r.uniform(1800, 3500), hi * 0.6), hi], "bp", fs=sr, output="sos"), g))
    gains = r.uniform(0.2, 1.0, len(onsets)) ** 2
    picks = r.integers(0, len(bank), len(onsets))
    for o, g, k in zip(onsets, gains, picks):
        b = bank[k]
        x[o:o + len(b)] += g * b
    return _norm_peak(x[:m])


EVENT_MODELS: dict[str, Callable] = {
    "drip.leaf-impact": drip_leaf_impact,
    "drip.resonant-plop": drip_resonant_plop,
    "drip.membrane-thud": drip_membrane_thud,
    "wind.canopy-gust": wind_canopy_gust,
    "foliage.rustle": foliage_rustle,
}


# ---------- continuous models (stereo) ----------

def _shaped_noise(n, sr, rng, slope_db_per_oct, lowpass=None, highpass=None):
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / sr)
    f[0] = f[1]
    spec *= (f / 1000) ** (slope_db_per_oct / 6.02)
    x = np.fft.irfft(spec, n)
    if lowpass:
        x = signal.sosfiltfilt(signal.butter(2, lowpass, "lp", fs=sr, output="sos"), x)
    if highpass:
        x = signal.sosfiltfilt(signal.butter(2, highpass, "hp", fs=sr, output="sos"), x)
    return x


def ambience_pink_noise_bed(p, c: Ctx):
    """Distant air: pink noise with extra tilt, lowpassed, slowly breathing, decorrelated L/R."""
    r, sr, n = c.rng, c.sr, c.n
    tilt = param(p, "tilt_db_per_octave", r, -1.5)
    lp = param(p, "lowpass_hz", r, 5000)
    depth = param(p, "slow_modulation_depth_db", r, 1.5)
    hp = param(p, "highpass_hz", r, 30)
    chans = []
    for _ in range(2):
        x = _shaped_noise(n, sr, r, -3 + tilt, lowpass=lp, highpass=hp)
        # separate slow motion in low and high bands so the bed "moves" rather than pumps
        lo = signal.sosfiltfilt(signal.butter(2, 400, "lp", fs=sr, output="sos"), x)
        hi = x - lo
        lo *= 10 ** (depth * smooth_random(n, sr, r.uniform(6, 14), r) / 20)
        hi *= 10 ** (depth * smooth_random(n, sr, r.uniform(3, 8), r) / 20)
        chans.append(lo + hi)
    return _norm_rms(np.stack(chans, 1))


def _grain_cloud(c: Ctx, rate_lo, rate_hi, mod_period, mod_depth, kernels, pan_spread=1.0):
    r, sr, n = c.rng, c.sr, c.n
    mod = smooth_random(n, sr, mod_period, r) * mod_depth
    rate = rate_lo + (rate_hi - rate_lo) * (0.5 + 0.5 * mod)
    onsets = np.nonzero(r.random(n) < rate / sr)[0]
    tail = max(len(k) for k in kernels)
    out = np.zeros((n + tail, 2))
    pans = r.uniform(-pan_spread, pan_spread, len(onsets))
    gains = r.lognormal(0, 0.6, len(onsets))
    picks = r.integers(0, len(kernels), len(onsets))
    for o, pan, g, k in zip(onsets, pans, gains, picks):
        ker = kernels[k] * g
        th = (pan + 1) * np.pi / 4
        out[o:o + len(ker), 0] += ker * np.cos(th)
        out[o:o + len(ker), 1] += ker * np.sin(th)
    return out[:n]


def drip_granular_cloud(p, c: Ctx):
    """Thousands of distant drips fused into a wash; density breathes slowly."""
    r, sr = c.rng, c.sr
    lo, hi = _bounds(p.get("grains_per_second"), (15, 40))
    kernels = []
    for _ in range(96):
        sub = Ctx(sr, 0, r, 1.0)
        f0 = sample(p.get("grain_pitch_hz", 2500), r)
        kernels.append(drip_leaf_impact({"resonance_hz": f0, "impact_decay_ms": r.uniform(8, 30), "drop_size_mm": r.uniform(2, 5)}, sub))
    period = param(p, "rate_modulation_period_s", r, 40)
    depth = param(p, "rate_modulation_depth", r, 0.5)
    return _norm_rms(_grain_cloud(c, lo, hi, period, depth, kernels))


def water_bubble_stream(p, c: Ctx):
    """Trickle: many Minnaert bubbles (f = 3.26 / r) over a faint turbulent flow noise."""
    r, sr, n = c.rng, c.sr, c.n
    lo, hi = _bounds(p.get("bubbles_per_second"), (20, 60))
    kernels = []
    for _ in range(128):
        rad_mm = sample(p.get("bubble_radius_mm", 3), r)
        f = 3.26 / (rad_mm / 1000)
        d = 0.13 * f + 0.0072 * f ** 1.5         # van den Doel damping
        tau = 1 / d * r.uniform(1.5, 3.0)        # slightly longer than theory reads better at distance
        m = int(sr * tau * 6)
        t = np.arange(m) / sr
        xi = r.uniform(0.05, 0.2)
        kernels.append(_soft_onset(np.exp(-t / tau) * np.sin(2 * np.pi * f * t * (1 + xi * t / tau)), sr, 0.3))
    bubbles = _grain_cloud(c, lo, hi, r.uniform(5, 15), 0.6, kernels, pan_spread=0.4)
    flow = np.stack([_shaped_noise(n, sr, r, -2, lowpass=3000, highpass=300) for _ in range(2)], 1)
    flow *= (1 + 0.5 * smooth_random(n, sr, 0.4, r))[:, None]
    bubbles = _norm_rms(bubbles)
    return _norm_rms(bubbles + 0.35 * _norm_rms(flow))


def rain_membrane_patter(p, c: Ctx):
    """Rain on canvas overhead: dense small thuds with a shared membrane resonance."""
    r, sr = c.rng, c.sr
    lo, hi = _bounds(p.get("drops_per_second"), (60, 140))
    res = param(p, "membrane_resonance_hz", r, 250)
    kernels = []
    for _ in range(96):
        sub = Ctx(sr, 0, r, res / 150)
        kernels.append(drip_membrane_thud({"drop_size_mm": sample(p.get("drop_size_mm", 2.2), r), "thud_decay_ms": r.uniform(15, 45)}, sub))
    return _norm_rms(_grain_cloud(c, lo, hi, r.uniform(30, 90), 0.4, kernels, pan_spread=0.9))


def sea_swell_rumble(p, c: Ctx):
    """Low offshore swell: lowpassed noise breathing at the swell period."""
    r, sr, n = c.rng, c.sr, c.n
    lp = param(p, "lowpass_hz", r, 300)
    t = np.arange(n) / sr
    chans = []
    for k in range(2):
        x = _shaped_noise(n, sr, r, -4, lowpass=lp, highpass=25)
        period = np.full(n, sample(p.get("swell_period_s", 10), r))
        phase = 2 * np.pi * np.cumsum(1 / period) / sr + k * 0.4
        x *= 0.55 + 0.45 * np.sin(phase) ** 2 * (1 + 0.3 * smooth_random(n, sr, 20, r))
        chans.append(x)
    return _norm_rms(np.stack(chans, 1))


def rain_canopy_hiss(p, c: Ctx):
    """Rain on foliage at a distance: a very dense cloud of tiny impacts (thousands per
    second) over a faint fused wash. Grains are scattered as impulse trains and convolved
    with a small kernel bank, so density costs almost nothing."""
    r, sr, n = c.rng, c.sr, c.n
    lo, hi = _bounds(p.get("drops_per_second"), (1500, 4000))
    lp = param(p, "lowpass_hz", r, 7000)
    period = param(p, "intensity_period_s", r, 40)
    kernels = []
    for _ in range(8):
        k = r.standard_normal(int(sr * r.uniform(0.001, 0.004)))
        k = _soft_onset(k * np.exp(-np.linspace(0, 5, len(k))), sr, 0.2)
        f_lo = r.uniform(900, 2500)
        kernels.append(signal.sosfilt(signal.butter(2, [f_lo, min(f_lo * r.uniform(2.5, 4.5), sr * 0.45)], "bp", fs=sr, output="sos"), k))
    chans = []
    for ch in range(2):
        rate = lo + (hi - lo) * (0.5 + 0.5 * smooth_random(n, sr, period, r))
        hits = r.random(n) < rate / sr
        amp = np.where(hits, r.lognormal(0, 0.7, n), 0.0)
        group = r.integers(0, len(kernels), n)
        x = np.zeros(n)
        for g, ker in enumerate(kernels):
            x += signal.oaconvolve(np.where(group == g, amp, 0.0), ker)[:n]
        wash = _shaped_noise(n, sr, r, -1.5, lowpass=lp * 0.8, highpass=300)
        x = _norm_rms(x[:, None])[:, 0] + 0.6 * _norm_rms(wash[:, None])[:, 0]
        chans.append(signal.sosfiltfilt(signal.butter(2, min(lp, sr * 0.45), "lp", fs=sr, output="sos"), x))
    return _norm_rms(np.stack(chans, 1))


CONTINUOUS_MODELS: dict[str, Callable] = {
    "rain.canopy-hiss": rain_canopy_hiss,
    "ambience.pink-noise-bed": ambience_pink_noise_bed,
    "drip.granular-cloud": drip_granular_cloud,
    "water.bubble-stream": water_bubble_stream,
    "rain.membrane-patter": rain_membrane_patter,
    "sea.swell-rumble": sea_swell_rumble,
}

ALL_MODELS = set(EVENT_MODELS) | set(CONTINUOUS_MODELS)
