"""Binaural rendering with a structural HRTF model (Brown & Duda, 1998).

Why a model, not measured HRTFs: it needs no data download or licence, is smooth
in angle (no interpolation artefacts for moving sources), and covers the cues that
matter most for ambiences: interaural time difference (ITD), head shadow (ILD,
frequency-dependent) and pinna echoes (elevation and front/back colouring).
A measured SOFA set can replace `hrir()` later without touching the engine.

Conventions: azimuth 0 = front, +90 = right, -90 = left, 180 = behind.
Elevation +90 = above.

Reference: C. P. Brown and R. O. Duda, "A structural model for binaural sound
synthesis", IEEE Trans. Speech and Audio Processing 6(5), 1998.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy import signal

HEAD_RADIUS_M = 0.0875
SPEED_OF_SOUND = 343.0
HRIR_LEN = 256
# Pinna echo parameters from Brown & Duda (delays in samples at 44.1 kHz)
PINNA_RHO = [0.5, -1.0, 0.5, -0.25, 0.25]
PINNA_A = [1, 5, 5, 5, 5]
PINNA_B = [2, 4, 7, 11, 13]
PINNA_D = [1.0, 0.5, 0.5, 0.5, 0.5]
ALPHA_MIN, THETA_MIN = 0.1, np.radians(150)


def _incidence(az_deg: float, el_deg: float, ear: int) -> float:
    """Angle between source direction and the ear axis (ear: -1 left, +1 right)."""
    az, el = np.radians(az_deg), np.radians(el_deg)
    src = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])   # x front, y right, z up
    ear_axis = np.array([0.0, float(ear), 0.0])
    return float(np.arccos(np.clip(src @ ear_axis, -1, 1)))


def _head_shadow(theta: float, sr: int):
    """One-pole/one-zero head-shadow filter as (b, a)."""
    w0 = SPEED_OF_SOUND / HEAD_RADIUS_M
    alpha = (1 + ALPHA_MIN / 2) + (1 - ALPHA_MIN / 2) * np.cos(theta / THETA_MIN * np.pi)
    return signal.bilinear([alpha / (2 * w0), 1], [1 / (2 * w0), 1], fs=sr)


def _itd_s(theta: float) -> float:
    """Woodworth-style delay for one ear, relative to the head centre (Brown & Duda eq. 4)."""
    a_c = HEAD_RADIUS_M / SPEED_OF_SOUND
    if theta < np.pi / 2:
        return a_c * (1 - np.cos(theta))
    return a_c * (theta - np.pi / 2 + 1)


def _frac_delay(x: np.ndarray, d: float) -> np.ndarray:
    """Fractional delay via windowed-sinc (d in samples)."""
    n = np.arange(len(x))
    k = np.arange(-16, 17)
    h = np.sinc(k - (d - np.floor(d))) * np.hanning(len(k))
    y = np.convolve(x, h / h.sum(), mode="full")[16:16 + len(x)]
    i = int(np.floor(d))
    return np.concatenate([np.zeros(i), y[: len(x) - i]]) if i else y


@lru_cache(maxsize=4096)
def _hrir_raw(az_deg: float, el_deg: float, sr: int) -> np.ndarray:
    out = np.zeros((HRIR_LEN, 2))
    scale = sr / 44100
    for c, ear in enumerate((-1, 1)):
        theta = _incidence(az_deg, el_deg, ear)
        imp = np.zeros(HRIR_LEN)
        imp[0] = 1.0
        b, a = _head_shadow(theta, sr)
        x = signal.lfilter(b, a, imp)
        # Pinna echoes: azimuth relative to this ear's side, elevation-dependent delays.
        az_ear = np.radians(az_deg * ear)              # ipsilateral-positive
        pin = x.copy()
        for rho, A, B, D in zip(PINNA_RHO, PINNA_A, PINNA_B, PINNA_D):
            tau = (A * np.cos(az_ear / 2) * np.sin(D * (np.pi / 2 - np.radians(el_deg))) + B) * scale
            pin += rho * _frac_delay(x, max(0.0, tau)) * 0.5
        out[:, c] = _frac_delay(pin, _itd_s(theta) * sr + 4)   # +4 keeps the sinc causal
    return out


def hrir(az_deg: float, el_deg: float, sr: int) -> np.ndarray:
    """(HRIR_LEN, 2) pair for a direction, normalised to unit total energy (constant
    power, like the stereo panner) so arranger gains mean the same in both outputs.
    ITD, ILD and spectral cues are kept."""
    h = _hrir_raw(az_deg, el_deg, sr)
    return h / np.sqrt(np.sum(h ** 2))


def _key(az, el):
    return float(round(((az + 180) % 360) - 180)), float(round(np.clip(el, -90, 90)))


def render_static(mono: np.ndarray, az: float, el: float, sr: int) -> np.ndarray:
    h = hrir(*_key(az, el), sr)
    return np.stack([signal.oaconvolve(mono, h[:, c])[: len(mono)] for c in range(2)], 1)


def render_moving(mono: np.ndarray, az0: float, speed_deg_s: float, el: float, sr: int, block: int = 1024) -> np.ndarray:
    """Overlap-add with 50 % Hann blocks; each block uses the HRIR at its centre angle."""
    hop = block // 2
    win = np.hanning(block + 1)[:-1]          # periodic Hann: overlaps sum to 1
    n = len(mono)
    out = np.zeros((n + 2 * block + HRIR_LEN, 2))
    padded = np.concatenate([np.zeros(hop), mono, np.zeros(block)])
    for s in range(0, n + hop, hop):
        seg = padded[s:s + block] * win
        t = s / sr                             # block centre, in input time
        h = hrir(*_key(az0 + speed_deg_s * t, el), sr)
        for c in range(2):
            out[s:s + block + HRIR_LEN - 1, c] += np.convolve(seg, h[:, c])
    return out[hop:hop + n]


def width_blend(stereo: np.ndarray, az: float, el: float, width: float, sr: int) -> np.ndarray:
    """Point-source part through the HRTF; diffuse part keeps its decorrelated stereo."""
    if width >= 0.999:
        return stereo
    return render_static(stereo.mean(axis=1), az, el, sr) * (1 - width) + stereo * width
