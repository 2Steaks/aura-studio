"""Pelagic Drift whale take: two clean humpback phrases from fs-797762, spaced across a 180 s loop,
with a shorter, quieter reverb tail so they sit far away without sounding ghostly.  Writes 180 s + 10 s head at 48 kHz, 24-bit.

Source: Freesound 797762 "humpback_whales_and_orcas_ambient_underwater_recording" by raiden04, CC BY 4.0.
This uses the official Freesound original (32-bit 48 kHz WAV), not the lossy preview.

Run:  ../../.venv/bin/python process.py
"""
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import fftconvolve

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRC = ROOT / "assets" / "field-recording" / "fs-797762.wav"
OUT = ROOT / "assets" / "library" / "pelagic-whales-v1.wav"
SR = 48000
LOOP_S = 180.0
HEAD_S = 10.0

# Catalogue segments, chosen for clean edges (0 clicks in the preview analysis).
PHRASES = [
    (175.5, 198.0, 18.0),    # 22.5 s, quieter phrase
    (357.75, 384.5, 105.0),  # 26.8 s, fuller phrase
]
PHRASE_RMS_DBFS = -26.0
WET, DRY = 0.55, 0.6
RT60_S = 2.2
PREDELAY_MS = 25


def db_to_amp(db):
    return 10 ** (db / 20)


def load_mono_stereo(path):
    x, sr = sf.read(str(path), always_2d=True, dtype="float64")
    if sr != SR:
        # linear resample to 48 kHz
        n = int(round(len(x) * SR / sr))
        t = np.arange(n) * (sr / SR)
        i = np.floor(t).astype(int)
        f = (t - i)[:, None]
        i = np.clip(i, 0, len(x) - 2)
        x = x[i] * (1 - f) + x[i + 1] * f
    return x


def synthetic_ir(seed=20261210):
    rng = np.random.default_rng(seed)
    n = int(RT60_S * SR)
    t = np.arange(n) / SR
    env = np.exp(-6.907755 * t / RT60_S)  # -60 dB at RT60
    ir = np.empty((n, 2))
    for ch in range(2):
        noise = rng.standard_normal(n)
        # soften the top: one-pole low-pass at ~4.5 kHz
        a = np.exp(-2 * np.pi * 6000 / SR)
        y = np.empty(n)
        acc = 0.0
        for i, v in enumerate(noise):
            acc = a * acc + (1 - a) * v
            y[i] = acc
        # remove DC / rumble
        y -= np.convolve(y, np.ones(64) / 64, mode="same")
        ir[:, ch] = y * env
    ir /= np.sqrt(np.mean(ir ** 2, axis=0, keepdims=True)) + 1e-12
    pre = int(PREDELAY_MS / 1000 * SR)
    return np.concatenate([np.zeros((pre, 2)), ir])


def main():
    x = load_mono_stereo(SRC)
    loop_n = int(LOOP_S * SR)
    head_n = int(HEAD_S * SR)
    buf = np.zeros((loop_n, 2))
    ir = synthetic_ir()

    for start_s, end_s, at_s in PHRASES:
        a, b = int(start_s * SR), int(end_s * SR)
        phr = x[a:b].copy()
        # edge fades (the catalogue cuts are already at quiet points)
        fade = int(0.15 * SR)
        phr[:fade] *= np.linspace(0, 1, fade)[:, None]
        phr[-fade:] *= np.linspace(1, 0, fade)[:, None]
        rms = np.sqrt(np.mean(phr ** 2))
        phr *= db_to_amp(PHRASE_RMS_DBFS) / max(rms, 1e-12)
        wet = np.stack([fftconvolve(phr[:, ch], ir[:, ch])[: len(phr) + len(ir)] for ch in range(2)], axis=1)
        wet = wet[: int((len(phr) / SR + RT60_S + 0.1) * SR)]
        # normalise the IR so the wet mix keeps the phrase's RMS roughly in place
        wet *= db_to_amp(PHRASE_RMS_DBFS) / max(np.sqrt(np.mean(wet ** 2)), 1e-12)
        sig = DRY * phr + WET * wet[: len(phr)]
        tail = WET * wet[len(phr):]
        at = int(at_s * SR)
        end = min(loop_n, at + len(sig))
        buf[at:end] += sig[: end - at]
        if end == loop_n and len(tail):
            # a tail crossing the loop end would be cut; there is none by design (last phrase ends at 136 s)
            pass
        if at + len(sig) < loop_n:
            buf[at + len(sig): at + len(sig) + len(tail)] += tail[: loop_n - (at + len(sig))]

    peak = np.max(np.abs(buf))
    target_peak = db_to_amp(-6.0)
    if peak > target_peak:
        buf *= target_peak / peak
    take = np.concatenate([buf, buf[:head_n]])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(OUT), take, SR, subtype="PCM_24")
    dur = len(take) / SR
    print(f"wrote {OUT}: {len(take)} frames ({dur:.1f} s) at {SR} Hz; peak {20*np.log10(np.max(np.abs(take))):.2f} dBFS")


if __name__ == "__main__":
    main()
