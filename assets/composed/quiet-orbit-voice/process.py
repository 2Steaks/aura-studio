"""Build the Quiet Orbit voice take from the two official Freesound sources (see README.md).

Usage: python process.py <serbian-choir.wav> <ohm.wav> <out.wav>
"""
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, sosfilt

SR = 48000
TARGET = 240 * SR
XF = 8 * SR


def mono(path: str) -> np.ndarray:
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR),
                        "-c:a", "pcm_s24le", tmp.name], check=True)
        return sf.read(tmp.name, always_2d=True)[0][:, 0].astype(np.float32)


def loop_into(x: np.ndarray, target: int, xf: int) -> np.ndarray:
    out = np.zeros(target + len(x), dtype=np.float32)
    n0 = min(len(x), target)
    out[:n0] = x[:n0]
    if n0 >= target:
        return out[:target]
    pos = len(x) - xf
    while pos < target:
        n1 = min(xf, target - pos)
        t = np.linspace(0, 1, n1, dtype=np.float32)
        out[pos:pos + n1] = out[pos:pos + n1] * np.cos(t * np.pi / 2) + x[:n1] * np.sin(t * np.pi / 2)
        rest = x[n1:]
        take = min(len(rest), target - (pos + n1))
        if take > 0:
            out[pos + n1:pos + n1 + take] = rest[:take]
        pos += len(x) - xf
    return out[:target]


def norm(x: np.ndarray, db: float = -20) -> np.ndarray:
    return x * (10 ** (db / 20) / max(1e-12, float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))))


def slow_compress(x: np.ndarray, strength: float = 0.7) -> np.ndarray:
    """A one-second RMS ride toward -20 dBFS, partially (strength < 1), to calm the choir without flattening it."""
    env = np.sqrt(uniform_filter1d(x.astype(np.float64) ** 2, size=SR, mode="nearest") + 1e-12)
    gain = (0.1 / env) ** strength
    gain = uniform_filter1d(gain, size=int(0.25 * SR), mode="nearest")
    return norm((x * np.clip(gain, 0.05, 20)).astype(np.float32))


def main() -> None:
    serbian, ohm, out = sys.argv[1:4]
    choir = slow_compress(loop_into(mono(serbian), TARGET, XF))
    low = norm(loop_into(mono(ohm), TARGET, XF), -26)  # 6 dB under the choir
    mix = sosfilt(butter(2, 40, "hp", fs=SR, output="sos"), choir + low).astype(np.float32)
    mix = norm(mix)
    t = np.arange(TARGET, dtype=np.float32) / SR
    p = 0.9 * np.sin(2 * np.pi * t / 6.0, dtype=np.float32)  # 3 s each way, width 0.9
    take = np.stack([mix * np.sqrt(1 - p), mix * np.sqrt(1 + p)], axis=1).astype(np.float32)
    take *= 0.1 / max(1e-12, float(np.sqrt(np.mean(take.astype(np.float64) ** 2))))
    sf.write(out, take, SR, subtype="PCM_24")


if __name__ == "__main__":
    main()
