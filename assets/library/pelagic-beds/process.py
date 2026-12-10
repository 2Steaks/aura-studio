"""Pelagic Drift beds: a low underwater swell and a gentle shore-wash take, each a 180 s loop plus its
first 10 s head.

Ocean: Freesound 352058 "North Sea at Night at Farnoe/Denmark" by pulswelle, CC BY 4.0 (original WAV).
Shore: Freesound 511009 "Waves in the sea in the Gulf of Mexico", CC0 (original WAV).

The ocean is low-passed to an underwater swell and given a slow 8-10 s breathing envelope; the shore wash
is high-passed to leave the ocean the lows, and keeps its own in-and-out wave cycle.  Both loop by an
equal-power 10 s crossfade.

Run:  ../../.venv/bin/python process.py
"""
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SR = 48000
LOOP_S = 180.0
HEAD_S = 10.0
XF_S = 10.0


def resample(x, sr_in):
    if sr_in == SR:
        return x
    n = int(round(len(x) * SR / sr_in))
    t = np.arange(n) * (sr_in / SR)
    i = np.floor(t).astype(int)
    f = (t - i)[:, None]
    i = np.clip(i, 0, len(x) - 2)
    return x[i] * (1 - f) + x[i + 1] * f


def band(x, lo=None, hi=None, order=2):
    if lo:
        x = sosfilt(butter(order, lo / (SR / 2), btype="highpass", output="sos"), x, axis=0)
    if hi:
        x = sosfilt(butter(order, hi / (SR / 2), btype="lowpass", output="sos"), x, axis=0)
    return x


def loop_take(x):
    """x is 190 s: crossfade its last 10 s into its first 10 s, then append the new first 10 s."""
    n_loop, n_xf, n_head = int(LOOP_S * SR), int(XF_S * SR), int(HEAD_S * SR)
    assert len(x) >= n_loop + n_xf
    y = x[:n_loop].copy()
    tail = x[n_loop:n_loop + n_xf]
    t = np.arange(n_xf) / n_xf
    # equal power: the head fades up as the tail fades down
    y[:n_xf] = y[:n_xf] * np.sin(t * np.pi / 2)[:, None] + tail * np.cos(t * np.pi / 2)[:, None]
    take = np.concatenate([y, y[:n_head]])
    peak = np.max(np.abs(take))
    if peak > 0:
        take *= 10 ** (-6 / 20) / peak
    return take


def ocean():
    x, sr = sf.read(str(ROOT / "assets" / "field-recording" / "fs-352058.wav"), always_2d=True, dtype="float64")
    x = resample(x, sr)
    a = int(100 * SR)  # a steady stretch, away from the louder events near 360-400 s
    x = x[a:a + int((LOOP_S + XF_S) * SR)]
    x = band(x, lo=20, hi=400)
    n = len(x)
    t = np.arange(n) / SR
    # two incommensurate slow swells: about 8.6 and 10.4 s, together breathing every few cycles
    lfo = 1 + 0.15 * (0.6 * np.sin(2 * np.pi * t / 8.6 + 0.7) + 0.4 * np.sin(2 * np.pi * t / 10.4 + 2.1))
    x *= lfo[:, None]
    sf.write(str(ROOT / "assets" / "library" / "pelagic-ocean-v1.wav"), loop_take(x), SR, subtype="PCM_24")
    print("wrote pelagic-ocean-v1.wav")


def shore():
    x, sr = sf.read(str(ROOT / "assets" / "field-recording" / "fs-511009.wav"), always_2d=True, dtype="float64")
    x = resample(x, sr)
    a = int(340 * SR)  # a steady 190 s stretch with regular 7 s swash
    x = x[a:a + int((LOOP_S + XF_S) * SR)]
    x = band(x, lo=250, hi=12000)
    sf.write(str(ROOT / "assets" / "library" / "pelagic-shore-v1.wav"), loop_take(x), SR, subtype="PCM_24")
    print("wrote pelagic-shore-v1.wav")


if __name__ == "__main__":
    ocean()
    shore()
