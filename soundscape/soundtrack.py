"""A soundtrack as a reference to replicate without copying (ADR-029).

    python -m soundscape soundtrack analyse track.mp3 --id calm-sea      # profile + spectrogram, kept out of git
    python -m soundscape soundtrack compare render.wav --id calm-sea     # character (close) and copying (far)
    python -m soundscape soundtrack compare fs-123.ogg --id calm-sea --asset   # is this candidate the same recording?

`analyse` measures what can't be owned: loudness and its movement, spectrum, width, event rates, sections,
which kinds of layer each section seems to hold (hints: heuristics, to be checked on the spectrogram), and for
music its tempo, key and mode. It also keeps two fingerprints that are used only to prove the result is NOT a
copy: band envelopes (the same recording reused) and a chroma sequence (the same melody or chords).
The soundtrack's audio is never catalogued, rendered from or kept; profiles live in ~/.soundscape/soundtracks/."""
from __future__ import annotations

import base64
import hashlib
import json
import math
import struct
import zlib
from pathlib import Path

import numpy as np
import soundfile as sf

from .render.analysis import loudness_series, lra, profile

HOME = Path.home() / ".soundscape" / "soundtracks"
SR = 48000
HOP_S = 0.5                     # feature frames
FP_HOP_S = 0.1                  # envelope fingerprint frames
OCT = (31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
PITCH_NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
# Krumhansl-Kessler key profiles
KK_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KK_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
# copy thresholds (provisional, ADR-029): independent material scores well under these
AUDIO_COPY, AUDIO_REVIEW = 0.7, 0.6      # calibrated 2026-12-06: independent takes 0.38-0.55; takes reused under a mix 0.73-0.82
# hint thresholds, calibrated 2026-12-06 on 11 catalogue takes (waves, rain, whales, birds, drips) and a lo-fi render:
# music scored key fit >= 0.77 and stability >= 0.25 (also under rain and surf), nature <= 0.56 and <= 0.14
MUSIC_KEY_FIT, MUSIC_STABILITY, SWELL_DB = 0.68, 0.2, 2.5
CHROMA_COPY, CHROMA_REVIEW = 0.85, 0.7


def _ffmpeg_decode(path, sr: int) -> tuple[np.ndarray, int]:
    """Decode with FFmpeg, which skips damaged frames where libsndfile gives up."""
    import shutil
    import subprocess
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit(f"{path}: libsndfile can't decode it and FFmpeg isn't installed to try")
    raw = subprocess.run([exe, "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy(), sr


def load(path, sr: int = SR) -> np.ndarray:
    from scipy.signal import resample_poly
    try:
        x, fsr = sf.read(str(path), always_2d=True, dtype="float32")
    except (sf.LibsndfileError, RuntimeError):
        x, fsr = _ffmpeg_decode(path, sr)          # files from messengers and phones: trailing junk, odd frames
    if fsr != sr:
        g = math.gcd(fsr, sr)
        x = resample_poly(x, sr // g, fsr // g, axis=0).astype(np.float32)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, 1)
    return x[:, :2]


# ---------- features ----------

def frame_features(x: np.ndarray, sr: int = SR, hop_s: float = HOP_S) -> dict:
    """Per-frame features: octave-band levels (dB), chroma (12, sums to 1), 2-12 kHz flatness, and the
    prominence of the strongest narrow peak in two bands (tonal calls: 150-1000 Hz, 1.5-8 kHz)."""
    mono = x.mean(axis=1).astype(np.float64)
    n, hop = 8192, int(hop_s * sr)
    win = np.hanning(n)
    f = np.fft.rfftfreq(n, 1 / sr)
    edges = [(c / math.sqrt(2), c * math.sqrt(2)) for c in OCT]
    oct_idx = [(f >= lo) & (f < hi) for lo, hi in edges]
    tonal = (f >= 80) & (f <= 5000)
    pc = np.round(12 * np.log2(np.maximum(f[tonal], 1) / 440.0) + 9).astype(int) % 12
    hiss = (f >= 2000) & (f <= 12000)
    low_calls, high_calls = (f >= 150) & (f <= 1000), (f >= 1500) & (f <= 8000)
    frames = max(1, (len(mono) - n) // hop + 1)
    bands = np.zeros((frames, len(OCT)))
    chroma = np.zeros((frames, 12))
    flat = np.zeros(frames)
    peaks = np.zeros((frames, 2))
    from scipy.ndimage import median_filter
    for k in range(frames):
        seg = mono[k * hop:k * hop + n]
        if len(seg) < n:
            seg = np.pad(seg, (0, n - len(seg)))
        p = np.abs(np.fft.rfft(seg * win)) ** 2 + 1e-20
        bands[k] = [10 * np.log10(p[i].sum()) for i in oct_idx]
        ldb = 10 * np.log10(p)
        prom = ldb - median_filter(ldb, size=61)
        # chroma from spectral peaks only (6 dB over their surroundings), so noise beds (rain, surf) don't flatten it
        w = np.where(prom[tonal] > 6, np.sqrt(p[tonal]), 0.0)
        c = np.bincount(pc, weights=w, minlength=12)
        chroma[k] = c / c.sum() if c.sum() > 0 else np.full(12, 1 / 12)
        h = p[hiss]
        flat[k] = float(np.exp(np.mean(np.log(h))) / np.mean(h))
        peaks[k] = (prom[low_calls].max(), prom[high_calls].max())
    return {"hop_s": hop_s, "bands_db": bands, "chroma": chroma, "flatness_2_12k": flat, "peak_prominence_db": peaks}


def onset_envelope(x: np.ndarray, sr: int = SR, hop_s: float = 0.01, chunk_s: float = 30.0) -> np.ndarray:
    """Spectral flux (positive log-magnitude change), computed in chunks to keep memory flat."""
    from scipy import signal
    mono = x.mean(axis=1)
    hop = int(hop_s * sr)
    out = []
    for s in range(0, len(mono), int(chunk_s * sr)):
        seg = mono[s:s + int(chunk_s * sr) + 1024]
        if len(seg) < 2048:
            break
        _, _, Z = signal.stft(seg, sr, nperseg=1024, noverlap=1024 - hop, boundary=None)
        mag = np.log1p(100 * np.abs(Z))
        fl = np.maximum(np.diff(mag, axis=1), 0).sum(axis=0)
        out.append(fl[: int(chunk_s / hop_s)])
    return np.concatenate(out) if out else np.zeros(1)


def tempo(onsets: np.ndarray, hop_s: float = 0.01, lo_bpm: float = 55, hi_bpm: float = 180) -> dict:
    """Beat period from the onset envelope's autocorrelation; strength near 0 for unpulsed material."""
    o = onsets - np.convolve(onsets, np.ones(101) / 101, mode="same")
    o = o - o.mean()
    if len(o) < 1000 or not np.any(o):
        return {"bpm": None, "strength": 0.0}
    ac = np.fft.irfft(np.abs(np.fft.rfft(o, 2 * len(o))) ** 2)[: len(o)]
    ac = ac / (ac[0] + 1e-12)
    lags = np.arange(int(60 / hi_bpm / hop_s), int(60 / lo_bpm / hop_s) + 1)
    k = lags[int(np.argmax(ac[lags]))]
    bpm = 60 / (k * hop_s)
    while bpm < 70:                     # prefer the beat over the bar
        bpm *= 2
    return {"bpm": round(float(bpm), 1), "strength": round(float(ac[k]), 3)}


def key_of(chroma: np.ndarray) -> dict:
    c = chroma.mean(axis=0)
    best = (-2.0, 0, "major")
    for r in range(12):
        for mode, prof in (("major", KK_MAJOR), ("minor", KK_MINOR)):
            v = float(np.corrcoef(c, np.roll(prof, r))[0, 1])
            if v > best[0]:
                best = (v, r, mode)
    return {"key": PITCH_NAMES[best[1]], "mode": best[2], "confidence": round(best[0], 3)}


def sections(feat: dict, min_s: float = 45.0, kernel_s: float = 32.0) -> list[tuple[float, float]]:
    """Section boundaries from Foote novelty on z-scored band levels and chroma."""
    hop = feat["hop_s"]
    F = np.hstack([feat["bands_db"], 20 * feat["chroma"]])
    F = (F - F.mean(0)) / (F.std(0) + 1e-9)
    n = len(F)
    total = n * hop
    if total < 2 * min_s:
        return [(0.0, round(total, 2))]
    from scipy.ndimage import uniform_filter1d
    F = uniform_filter1d(F, size=max(1, int(4 / hop)), axis=0)       # 4 s smoothing: sections, not events
    U = F / (np.linalg.norm(F, axis=1, keepdims=True) + 1e-9)
    S = U @ U.T
    K = int(kernel_s / hop / 2)
    g = np.outer(np.hanning(2 * K), np.hanning(2 * K))
    g[:K, K:] *= -1
    g[K:, :K] *= -1
    nov = np.zeros(n)
    for i in range(K, n - K):
        nov[i] = np.sum(S[i - K:i + K, i - K:i + K] * g)
    from scipy.signal import find_peaks
    pk, props = find_peaks(nov, distance=int(min_s / hop), height=nov.mean() + 1.5 * nov.std())
    cuts = [0.0] + [round(p * hop, 2) for p in pk if min_s <= p * hop <= total - min_s] + [round(total, 2)]
    return [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]


def layer_hints(feat: dict, onsets: np.ndarray, a: float, b: float) -> dict:
    """What kinds of layer a stretch seems to hold. Each hint has its evidence; check them on the spectrogram."""
    hop = feat["hop_s"]
    i0, i1 = int(a / hop), max(int(a / hop) + 2, int(b / hop))
    bands = feat["bands_db"][i0:i1]
    share = 10 ** (bands / 10)
    share = share / share.sum(axis=1, keepdims=True)
    hiss_share = float(share[:, 7:9].sum(axis=1).mean())                       # 4-8 kHz octaves
    hiss_steady = float(np.std(bands[:, 7]))
    flat = float(np.median(feat["flatness_2_12k"][i0:i1]))
    # swells: the 125-2000 Hz level rising and falling over 4-25 s (surf, gusts), in dB of its 0.05-0.25 Hz band
    lm = bands[:, 2:7].mean(axis=1)
    surf = 0.0
    if len(lm) > int(60 / hop):
        from scipy import signal
        sos = signal.butter(2, [0.04, 0.25], "bp", fs=1 / hop, output="sos")
        surf = float(np.std(signal.sosfiltfilt(sos, lm - lm.mean())))
    t = tempo(onsets[int(a / 0.01):int(b / 0.01)])
    ch = feat["chroma"][i0:i1]
    tonalness = float(np.mean(np.sort(ch, axis=1)[:, -3:].sum(axis=1)))       # 3 strongest pitch classes; flat noise ~0.25
    # music vs animal song (both tonal): music fits a key over 8 s windows and holds its chords for seconds
    w = int(8 / hop)
    key_fit = float(np.median([key_of(ch[i:i + w])["confidence"] for i in range(0, max(1, len(ch) - w), w)])) if len(ch) > w else 0.0
    lag = int(2 / hop)
    z = ch - ch.mean(1, keepdims=True)
    stability = float(np.median((z[lag:] * z[:-lag]).sum(1) / (np.linalg.norm(z[lag:], axis=1) * np.linalg.norm(z[:-lag], axis=1) + 1e-9))) if len(z) > lag else 0.0
    prom = feat["peak_prominence_db"][i0:i1]
    calls_low = float(np.mean(prom[:, 0] > 18))
    calls_high = float(np.mean(prom[:, 1] > 18))
    music = key_fit >= MUSIC_KEY_FIT and stability >= MUSIC_STABILITY
    hints = {
        "steady_hiss": {"likely": bool(flat >= 0.25 and hiss_steady <= 6.0 and hiss_share >= 0.05),
                        "what": "rain, surf fizz or wind: tell them apart on the spectrogram",
                        "flatness_2_12k": round(flat, 3), "level_std_4k_db": round(hiss_steady, 2), "share_4_16k": round(hiss_share, 3)},
        "slow_swells": {"likely": bool(surf >= SWELL_DB and flat >= 0.25),
                        "what": "surf or gusts: noisy low-mid level rising and falling over 4-25 s (misses gentle surf: check the spectrogram)",
                        "swell_db": round(surf, 2)},
        "music": {"likely": bool(music), "tempo": t, "key_fit_8s": round(key_fit, 3), "chord_stability_2s": round(stability, 3),
                  "tonalness": round(tonalness, 3)},
        "tonal_calls": {"likely": bool(not music and 0.05 <= max(calls_low, calls_high) <= 0.9),
                        "what": "animal calls (whales low, birds high); under music they can't be told apart from notes",
                        "frames_with_peaks_150_1000Hz": round(calls_low, 3), "frames_with_peaks_1_5_8kHz": round(calls_high, 3)},
    }
    return hints


# ---------- fingerprints (only for proving the result is not a copy) ----------

FP_BANDS = ((60, 150), (150, 600), (600, 2500), (2500, 6000), (6000, 12000))


def envelope_fingerprint(x: np.ndarray, sr: int = SR) -> np.ndarray:
    """5 bands x frames of log envelope (dB) at FP_HOP_S. Narrow bands, so a layer that owns one band in a mix
    (rain above 6 kHz, surf below 600 Hz) is still traced there."""
    from scipy import signal
    mono = x.mean(axis=1).astype(np.float64)
    hop = int(FP_HOP_S * sr)
    out = []
    for lo, hi in FP_BANDS:
        sos = signal.butter(4, [lo, min(hi, sr * 0.45)], "bp", fs=sr, output="sos")
        zi = np.zeros((sos.shape[0], 2))
        frames = []
        for s0 in range(0, len(mono), sr * 30):
            y, zi = signal.sosfilt(sos, mono[s0:s0 + sr * 30], zi=zi)
            n = len(y) // hop
            frames.append(10 * np.log10((y[: n * hop] ** 2).reshape(n, hop).mean(axis=1) + 1e-14))
        out.append(np.concatenate(frames))
    m = min(len(o) for o in out)
    return np.stack([o[:m] for o in out])


def _pack(a: np.ndarray, scale: float, offset: float, dtype) -> dict:
    q = np.clip(np.round((a - offset) * scale), np.iinfo(dtype).min, np.iinfo(dtype).max).astype(dtype)
    return {"shape": list(a.shape), "scale": scale, "offset": offset, "dtype": np.dtype(dtype).name,
            "data": base64.b64encode(q.tobytes()).decode()}


def _unpack(d: dict) -> np.ndarray:
    q = np.frombuffer(base64.b64decode(d["data"]), dtype=d["dtype"]).reshape(d["shape"])
    return q.astype(np.float64) / d["scale"] + d["offset"]


def audio_similarity(env_a: np.ndarray, env_b: np.ndarray, patch_s: float = 20.0, hop_s: float = 5.0) -> dict:
    """Best normalised cross-correlation of A's detrended band envelopes (20 s patches, the best band) anywhere
    in B: high where A reuses B's audio at any gain or under other layers, low for independent material.
    As repetition_scan, across two files."""
    from scipy.ndimage import uniform_filter1d
    from scipy.signal import fftconvolve

    def detrend(E):
        d = E - uniform_filter1d(E, size=int(1.0 / FP_HOP_S), axis=1, mode="nearest")
        return d / (d.std(axis=1, keepdims=True) + 1e-9)
    A, B = detrend(env_a), detrend(env_b)
    P, H = int(patch_s / FP_HOP_S), int(hop_s / FP_HOP_S)
    if A.shape[1] < P or B.shape[1] < P:
        return {"max": None, "matches": []}
    c2 = np.concatenate([np.zeros((B.shape[0], 1)), np.cumsum(B ** 2, axis=1)], axis=1)
    wn = np.sqrt(c2[:, P:] - c2[:, :-P]) + 1e-9
    best, matches = 0.0, []
    for i in range(0, A.shape[1] - P + 1, H):
        q = A[:, i:i + P] - A[:, i:i + P].mean(axis=1, keepdims=True)
        qn = np.sqrt((q ** 2).sum(axis=1)) + 1e-9
        score = np.max([fftconvolve(B[k], q[k][::-1], mode="valid") / (qn[k] * wn[k]) for k in range(len(q))], axis=0)   # any band
        j = int(np.argmax(score))
        s = float(score[j])
        best = max(best, s)
        if s >= AUDIO_REVIEW:
            matches.append({"at_s": round(i * FP_HOP_S, 1), "reference_s": round(j * FP_HOP_S, 1), "score": round(s, 3)})
    return {"max": round(best, 3), "matches": matches}


def chroma_similarity(ch_a: np.ndarray, ch_b: np.ndarray, hop_s: float = HOP_S, patch_s: float = 16.0,
                      step_s: float = 8.0) -> dict:
    """Best match of A's chroma movement (16 s patches, the key's average removed) anywhere in B, in any of the
    12 transpositions: ~1 for the same melody or chord sequence, low for other music in the same key."""
    P, H = int(patch_s / hop_s), int(step_s / hop_s)
    if len(ch_a) < P or len(ch_b) < P:
        return {"max": None, "matches": []}
    best, matches = 0.0, []
    Bm = ch_b - np.array([ch_b[max(0, j - P // 2):j + P // 2].mean(0) for j in range(len(ch_b))])
    for i in range(0, len(ch_a) - P + 1, H):
        q = ch_a[i:i + P] - ch_a[i:i + P].mean(0)
        qn = np.linalg.norm(q)
        if qn < 1e-6:
            continue
        for r in range(12):
            qr = np.roll(q, r, axis=1)
            for j in range(0, len(Bm) - P + 1, 2):
                w = Bm[j:j + P]
                s = float(np.sum(w * qr) / (qn * (np.linalg.norm(w) + 1e-9)))
                if s > best:
                    best = s
                if s >= CHROMA_REVIEW and (not matches or matches[-1]["at_s"] != round(i * hop_s, 1)):
                    matches.append({"at_s": round(i * hop_s, 1), "reference_s": round(j * hop_s, 1),
                                    "transpose": r, "score": round(s, 3)})
    return {"max": round(best, 3), "matches": matches}


# ---------- spectrogram image (no plotting library needed) ----------

def _png(path: Path, rgb: np.ndarray) -> None:
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].astype(np.uint8).tobytes() for y in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def spectrogram_png(x: np.ndarray, path: Path, marks=(), sr: int = SR, width: int = 1600, height: int = 360) -> None:
    """Log-frequency spectrogram (40 Hz-16 kHz, bottom to top), section starts as white lines."""
    mono = x.mean(axis=1)
    n = 4096
    hop = max(1, (len(mono) - n) // width)
    f = np.fft.rfftfreq(n, 1 / sr)
    rows = np.geomspace(40, 16000, height)
    idx = np.clip(np.searchsorted(f, rows), 0, len(f) - 1)
    img = np.zeros((height, width))
    win = np.hanning(n)
    for c in range(width):
        seg = mono[c * hop:c * hop + n]
        if len(seg) < n:
            break
        img[:, c] = 10 * np.log10(np.abs(np.fft.rfft(seg * win))[idx] ** 2 + 1e-14)
    lo, hi = np.percentile(img, 30), np.percentile(img, 99.5)
    v = np.clip((img - lo) / (hi - lo + 1e-9), 0, 1)[::-1]
    rgb = np.stack([255 * np.clip(1.6 * v, 0, 1), 255 * np.clip(1.6 * v - 0.6, 0, 1), 255 * np.clip(0.5 + v - 2 * np.clip(v - 0.6, 0, 1), 0, 1) * v], -1)
    for t in marks:
        c = int(t * sr / hop)
        if 0 < c < width:
            rgb[:, c] = 255
    _png(path, rgb)


# ---------- the profile ----------

def analyse(path, ident: str, out_dir: Path | None = None) -> dict:
    path = Path(path)
    x = load(path)
    out_dir = Path(out_dir or HOME / ident)
    out_dir.mkdir(parents=True, exist_ok=True)
    feat = frame_features(x)
    onsets = onset_envelope(x)
    secs = sections(feat)
    st, _ = loudness_series(x, SR, 3.0, 1.0)
    import pyloudnorm as pyln
    integrated = float(pyln.Meter(SR).integrated_loudness(x.astype(np.float64)))
    out = {
        "id": ident, "file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "duration_s": round(len(x) / SR, 2), "integrated_lufs": round(integrated, 2), "loudness_range_lu": round(lra(st), 2),
        "short_term_lufs_1s": [round(float(v), 1) for v in st],
        "character": profile(x, SR),
        "music": {"tempo": tempo(onsets), **key_of(feat["chroma"])},
        "sections": [],
        "fingerprints": {
            "envelope": _pack(envelope_fingerprint(x), 2.0, -60.0, np.int8),
            "chroma": _pack(feat["chroma"], 250.0, 0.0, np.uint8),
        },
    }
    for a, b in secs:
        seg = x[int(a * SR):int(b * SR)]
        sl = st[int(a):int(b)] if len(st) else np.array([])
        out["sections"].append({
            "start_s": a, "end_s": b,
            "lufs_mean": round(float(10 * np.log10(np.mean(10 ** (sl / 10)))), 2) if len(sl) else None,
            "character": profile(seg, SR) if b - a >= 10 else None,
            "hints": layer_hints(feat, onsets, a, b),
            "music": key_of(feat["chroma"][int(a / HOP_S):int(b / HOP_S)]),
        })
    spectrogram_png(x, out_dir / "spectrogram.png", marks=[s[0] for s in secs[1:]])
    (out_dir / "profile.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


def load_profile(ident: str, base: Path | None = None) -> dict:
    p = Path(base or HOME) / ident / "profile.json"
    if not p.exists():
        raise SystemExit(f"no soundtrack profile '{ident}' ({p}); run `python -m soundscape soundtrack analyse <file> --id {ident}`")
    return json.loads(p.read_text())


def compare(path, prof: dict, asset: bool = False) -> dict:
    """Character (meant to be close) and copying (meant to be far) of a render, or of a candidate recording
    (asset=True: only the copy check matters)."""
    x = load(path)
    env = envelope_fingerprint(x)
    ref_env = _unpack(prof["fingerprints"]["envelope"])
    audio = audio_similarity(env, ref_env)
    out = {"file": Path(path).name, "reference": prof["id"], "audio_similarity": audio}
    verdicts = []
    if audio["max"] is not None and audio["max"] >= AUDIO_COPY:
        verdicts.append("COPY: reuses the soundtrack's audio")
    elif audio["max"] is not None and audio["max"] >= AUDIO_REVIEW:
        verdicts.append("REVIEW: parts resemble the soundtrack's audio closely")
    if not asset:
        from .render.analysis import compare_profiles
        feat = frame_features(x)
        chroma = chroma_similarity(feat["chroma"], _unpack(prof["fingerprints"]["chroma"]))
        out["chroma_similarity"] = chroma
        if chroma["max"] is not None and chroma["max"] >= CHROMA_COPY:
            verdicts.append("COPY: follows the soundtrack's melody or chord movement")
        elif chroma["max"] is not None and chroma["max"] >= CHROMA_REVIEW:
            verdicts.append("REVIEW: some passages move like the soundtrack's harmony")
        out["character"] = compare_profiles(profile(x, SR), prof["character"])
        onsets = onset_envelope(x)
        out["music"] = {"tempo": tempo(onsets), **key_of(feat["chroma"])}
    out["verdict"] = verdicts or ["CLEAR"]
    return out
