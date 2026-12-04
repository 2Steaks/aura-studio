"""DSP building blocks: filters, EQ, panning, synthetic room response, loudness, limiting.

All scipy/numpy (BSD) plus pyloudnorm (MIT); see ADR-008 for why not pedalboard.
"""
from __future__ import annotations

import numpy as np
import pyloudnorm as pyln
from scipy import signal

MAX_ITD_S = 0.00063   # interaural time difference at 90 degrees (average adult head)


def _clip_hz(f, sr):
    return float(np.clip(f, 10, sr / 2 * 0.98))


def highpass(x, f, sr, order=2):
    return signal.sosfilt(signal.butter(order, _clip_hz(f, sr), "hp", fs=sr, output="sos"), x, axis=0)


def lowpass(x, f, sr, order=2):
    if f >= sr / 2 * 0.98:
        return x
    return signal.sosfilt(signal.butter(order, _clip_hz(f, sr), "lp", fs=sr, output="sos"), x, axis=0)


def bandpass(x, lo, hi, sr, order=2):
    lo, hi = _clip_hz(lo, sr), _clip_hz(hi, sr)
    if lo <= 15:
        return lowpass(x, hi, sr, order)
    if hi >= sr / 2 * 0.97:
        return highpass(x, lo, sr, order)
    return signal.sosfilt(signal.butter(order, [lo, hi], "bp", fs=sr, output="sos"), x, axis=0)


def biquad(kind, f, gain_db, q, sr):
    """RBJ audio-EQ-cookbook biquad as an SOS row."""
    a = 10 ** (gain_db / 40)
    w = 2 * np.pi * _clip_hz(f, sr) / sr
    cw, sw = np.cos(w), np.sin(w)
    alpha = sw / (2 * q)
    if kind == "peak":
        b = [1 + alpha * a, -2 * cw, 1 - alpha * a]; den = [1 + alpha / a, -2 * cw, 1 - alpha / a]
    elif kind == "notch":
        b = [1, -2 * cw, 1]; den = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind in ("lowshelf", "highshelf"):
        s = 2 * np.sqrt(a) * alpha
        if kind == "lowshelf":
            b = [a * ((a + 1) - (a - 1) * cw + s), 2 * a * ((a - 1) - (a + 1) * cw), a * ((a + 1) - (a - 1) * cw - s)]
            den = [(a + 1) + (a - 1) * cw + s, -2 * ((a - 1) + (a + 1) * cw), (a + 1) + (a - 1) * cw - s]
        else:
            b = [a * ((a + 1) + (a - 1) * cw + s), -2 * a * ((a - 1) + (a + 1) * cw), a * ((a + 1) + (a - 1) * cw - s)]
            den = [(a + 1) - (a - 1) * cw + s, 2 * ((a - 1) - (a + 1) * cw), (a + 1) - (a - 1) * cw - s]
    else:
        raise ValueError(kind)
    b, den = np.array(b) / den[0], np.array(den) / den[0]
    return np.concatenate([b, den])[None, :]


def eq(x, bands, sr):
    for bnd in bands:
        x = signal.sosfilt(biquad(bnd["type"], bnd["freq_hz"], bnd.get("gain_db", 0), bnd.get("q", 0.707), sr), x, axis=0)
    return x


def tilt(x, db_per_oct, sr):
    """Gentle spectral tilt around 1 kHz via opposing shelves (~4 octaves each side)."""
    if db_per_oct == 0:
        return x
    x = signal.sosfilt(biquad("highshelf", 2000, db_per_oct * 3, 0.5, sr), x, axis=0)
    return signal.sosfilt(biquad("lowshelf", 250, -db_per_oct * 2, 0.5, sr), x, axis=0)


# ---------- spatial ----------

def _pan_gains(az_deg):
    """Equal-power stereo gains. Rear sources fold to the front (stereo can't do rear)."""
    p = np.sin(np.radians(az_deg))   # -1 left .. +1 right; 180 deg folds to centre
    th = (p + 1) * np.pi / 4
    return np.cos(th), np.sin(th), p


def pan_static(mono, az_deg, sr):
    gl, gr, p = _pan_gains(az_deg)
    d = int(round(abs(p) * MAX_ITD_S * sr))
    l, r = mono * gl, mono * gr
    if d:  # delay the far ear
        if p > 0:
            l = np.concatenate([np.zeros(d), l[:-d]])
        else:
            r = np.concatenate([np.zeros(d), r[:-d]])
    out = np.stack([l, r], 1)
    rear = max(0.0, (abs(((az_deg + 180) % 360) - 180) - 90) / 90)  # 0 front .. 1 directly behind
    if rear > 0:
        out = signal.sosfilt(biquad("highshelf", 3500, -4 * rear, 0.6, sr), out, axis=0)
    return out


def pan_moving(mono, az_start, speed_deg_s, sr):
    t = np.arange(len(mono)) / sr
    az = ((az_start + speed_deg_s * t + 180) % 360) - 180
    gl, gr, _ = _pan_gains(az)
    return np.stack([mono * gl, mono * gr], 1)


def apply_width(stereo, mono_az, width, sr):
    """Blend a point-source pan of the mid signal with the native stereo image."""
    mid = stereo.mean(axis=1)
    if width >= 0.999:
        return stereo
    return pan_static(mid, mono_az, sr) * (1 - width) + stereo * width


# ---------- room ----------

def synth_ir(env: dict, sr: int, rng) -> np.ndarray:
    """Stereo, decorrelated, frequency-dependent exponential decay built from the environment spec."""
    space = env["acoustic_space"]
    rv = space["reverb"]
    rt60 = max(0.05, rv["rt60_s"])
    pre = int(sr * rv.get("pre_delay_ms", 10) / 1000)
    hf_factor = {"high": 0.45, "medium": 0.65, "low": 0.85}[space["absorption"]]
    n = int(sr * rt60 * 1.6) + pre
    t = np.arange(n - pre) / sr
    chans = []
    for _ in range(2):
        noise = rng.standard_normal(len(t))
        bands = [(None, 500, 1.15), (500, 4000, 1.0), (4000, None, hf_factor)]
        tail = np.zeros(len(t))
        for lo, hi, k in bands:
            b = noise
            if lo:
                b = highpass(b, lo, sr, 4)
            if hi:
                b = lowpass(b, hi, sr, 4)
            tail += b * np.exp(-6.91 * t / (rt60 * k))
        build = 0.05 + 0.95 * (1 - np.exp(-t / (0.004 + 0.03 * rv.get("diffuseness", 0.7))))
        tail *= build
        er = rv.get("early_reflections", "sparse")
        if er != "none":
            for _ in range({"sparse": 4, "dense": 14}[er]):
                k = int(rng.uniform(0.002, 0.06) * sr)
                if k < len(tail):
                    tail[k] += rng.uniform(-1, 1) * (0.5 if er == "sparse" else 0.3)
        # Reverberant energy above ~8-14 kHz is absorbed by air and surfaces long before
        # it returns; a full-band noise IR would turn every soft transient into a bright splash.
        tail = lowpass(tail, {"high": 8000, "medium": 11000, "low": 14000}[space["absorption"]], sr, 2)
        chans.append(np.concatenate([np.zeros(pre), tail]))
    ir = np.stack(chans, 1)
    return ir / np.sqrt(np.sum(ir ** 2) / 2)


# ---------- loudness ----------

def integrated_lufs(x, sr):
    return float(pyln.Meter(sr).integrated_loudness(x))


def short_term_lufs(x, sr, win_s=3.0, hop_s=1.0):
    meter = pyln.Meter(sr, block_size=0.4)
    w, h = int(win_s * sr), int(hop_s * sr)
    vals = []
    for s in range(0, max(1, len(x) - w + 1), h):
        vals.append(meter.integrated_loudness(x[s:s + w]))
    return np.array(vals)


def true_peak_dbtp(x, oversample=4):
    up = signal.resample_poly(x, oversample, 1, axis=0)
    p = np.max(np.abs(up))
    return float(20 * np.log10(p)) if p > 0 else -np.inf


def limit(x, sr, ceiling_dbtp, lookahead_s=0.005, release_s=0.15):
    """Lookahead peak limiter on 4x-oversampled peaks (approximate true-peak control)."""
    ceil = 10 ** (ceiling_dbtp / 20)
    peak = np.max(np.abs(signal.resample_poly(x, 4, 1, axis=0)).reshape(-1, 4, x.shape[1]), axis=(1, 2))[: len(x)]
    need = np.minimum(1.0, ceil / np.maximum(peak, 1e-12))
    la = int(lookahead_s * sr)
    # min over lookahead window so gain is already down when the peak arrives
    from scipy.ndimage import minimum_filter1d
    g = minimum_filter1d(need, size=2 * la + 1, mode="nearest")
    a = np.exp(-1 / (release_s * sr))
    sm = signal.lfilter([1 - a], [1, -a], g - 1) + 1     # smooth release
    gain = np.minimum(g, sm)
    # smooth the attack too: averaging over la stays <= need because g was widened by la each side
    win = np.hanning(la + 2)[1:-1]
    gain = np.convolve(gain, win / win.sum(), mode="same")
    return x * gain[:, None]
