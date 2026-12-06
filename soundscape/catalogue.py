"""Catalogue ingest: add a local audio file to the asset catalogue with measured metadata.

  python -m soundscape catalogue add <file> --id robin-01 --tags robin,birdsong --licence CC0 \
      [--species "Erithacus rubecula"] [--attribution ... --source-url ...] [--segments auto]
  python -m soundscape catalogue check [--catalogue assets/catalogue.json]

Measures what a curator would otherwise eyeball: loudness, true peak, noise floor,
clipping, sample rate, and (optionally) the usable events inside the file.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import welch
import soundfile as sf

from .render import dsp
from .render.assets import DEFAULT_CATALOGUE, Catalogue

FRAME_S = 0.05


def frame_db(mono: np.ndarray, sr: int, frame_s: float = FRAME_S) -> np.ndarray:
    n = int(frame_s * sr)
    k = len(mono) // n
    if k == 0:
        return np.array([20 * np.log10(max(1e-10, np.sqrt(np.mean(mono ** 2))))])
    rms = np.sqrt(np.mean(mono[: k * n].reshape(k, n) ** 2, axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-10))


def noise_floor_dbfs(mono, sr) -> float:
    """10th percentile of 50 ms RMS frames: the quiet between events."""
    return float(np.percentile(frame_db(mono, sr), 10))


def detect_segments(mono, sr, threshold_db=10.0, min_len_s=0.3, merge_gap_s=0.4, pad_s=0.15):
    """Find events (e.g. bird phrases) as runs of frames > noise floor + threshold."""
    db = frame_db(mono, sr)
    active = db > np.percentile(db, 10) + threshold_db
    segs, start = [], None
    for i, a in enumerate(np.append(active, False)):
        if a and start is None:
            start = i
        elif not a and start is not None:
            segs.append([start * FRAME_S, i * FRAME_S])
            start = None
    merged = []
    for s in segs:
        if merged and s[0] - merged[-1][1] < merge_gap_s:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    dur = len(mono) / sr
    return [{"start_s": round(max(0, a - pad_s), 3), "end_s": round(min(dur, b + pad_s), 3)}
            for a, b in merged if b - a >= min_len_s]


HUM_SHARE = 0.55   # ab-003: beds at 68-69 % sub-150 Hz heard as hum; the 5/5 bed (fs-583979) is 42 %


def measure(path: Path, chunk_s: float = 60.0) -> tuple[dict, list[str]]:
    """Measure in chunks so long recordings (20+ minutes) don't need gigabytes of memory."""
    info = sf.info(str(path))
    sr = info.samplerate
    peak_db, clip_samples, total = -np.inf, 0, 0
    frames_db, low_rms, rumble_rms, all_rms = [], [], [], []
    psd_sum = None
    window_f0: list = []
    loud_blocks = []
    with sf.SoundFile(str(path)) as f:
        while True:
            x = f.read(int(chunk_s * sr), dtype="float32", always_2d=True)
            if not len(x):
                break
            total += len(x)
            peak_db = max(peak_db, dsp.true_peak_dbtp(x.astype(np.float64)))
            clip_samples += int(np.sum(np.abs(x) >= 0.999))
            mono = x.mean(axis=1).astype(np.float64)
            frames_db.append(frame_db(mono, sr))
            low_rms.append(np.mean(dsp.lowpass(mono, 80, sr, 4) ** 2))
            rumble_rms.append(np.mean(dsp.lowpass(mono, 150, sr, 4) ** 2))
            if len(mono) >= sr:
                psd_sum = welch(mono, sr, nperseg=sr)[1] + (psd_sum if psd_sum is not None else 0)
            for w0 in range(0, len(mono) - 20 * sr + 1, 10 * sr):   # 20 s windows, 10 s hop
                hit = harmonic_whine(welch(mono[w0:w0 + 20 * sr], sr, nperseg=sr)[1], sr)
                window_f0.append(hit[0] if hit else None)
            all_rms.append(np.mean(mono ** 2))
            if len(x) >= sr:
                loud_blocks.append((dsp.integrated_lufs(x.astype(np.float64), sr), len(x)))
    fdb = np.concatenate(frames_db)
    tech = {
        "duration_s": round(info.duration, 3),
        "sample_rate": sr,
        "channels": info.channels,
        "channel_layout": {1: "mono", 2: "stereo", 4: "ambisonic-foa"}.get(info.channels, "other"),
        "bit_depth": {"PCM_16": 16, "PCM_24": 24, "PCM_32": 32, "FLOAT": 32, "DOUBLE": 32}.get(info.subtype, 24),
        "true_peak_dbtp": round(float(peak_db), 2),
        "noise_floor_dbfs": round(float(np.percentile(fdb, 10)), 1),
    }
    if loud_blocks and info.duration >= 0.5:   # energy-weighted mean of per-chunk loudness (close to integrated)
        w = np.array([n for _, n in loud_blocks], float)
        l = np.array([v for v, _ in loud_blocks])
        tech["integrated_lufs"] = round(float(10 * np.log10(np.sum(w * 10 ** (l / 10)) / w.sum())), 1)
    issues = []
    if clip_samples / max(1, total) > 1e-5:
        issues.append("clipping")
    if sr < 44100:
        issues.append("low-sample-rate")
    if info.duration < 2:
        issues.append("short")
    if np.sqrt(np.mean(low_rms)) > 0.5 * np.sqrt(np.mean(all_rms)) + 1e-12:
        issues.append("wind-noise")   # heavy sub-80 Hz energy: mic wind, handling, or distant rumble
    if np.mean(rumble_rms) > HUM_SHARE * np.mean(all_rms):
        issues.append("hum")   # most energy below 150 Hz: traffic or machinery hum (ab-003: heard as "intense hum")
    if (psd_sum is not None and harmonic_whine(psd_sum, sr)) or steady_tone_runs(window_f0):
        issues.append("machine-tone")
    if loop_period(fdb):
        issues.append("looped-upload")
    return tech, issues


def loop_period(fdb: np.ndarray, frame_s: float = FRAME_S, window_s: float = 60.0,
                min_lag_s: float = 60.0, threshold: float = 0.6):
    """A looped upload: a one-minute stretch of the level envelope (5 s detrend) turns up again
    later in the file. Copies need not be evenly spaced, so this searches for matches of a
    template rather than a single period. fs-554674 (21 min) is a 216 s clip six times:
    NCC 0.82 at 216.3 s; whole-file autocorrelation only reaches 0.18. Returns (lag_s, ncc) or None."""
    e = np.where(np.isfinite(fdb), fdb, np.nanmin(fdb[np.isfinite(fdb)]) if np.isfinite(fdb).any() else 0)
    k = max(1, int(5.0 / frame_s))
    d = e - np.convolve(e, np.ones(k) / k, "same")
    W, lo = int(window_s / frame_s), int(min_lag_s / frame_s)
    best = None
    for t0 in (int(10 / frame_s), len(d) // 3):           # two templates: near the start, a third in
        if t0 + W + lo + W > len(d):
            continue
        tpl = d[t0:t0 + W] - d[t0:t0 + W].mean()
        tpl /= np.linalg.norm(tpl) + 1e-12
        seg = d[t0 + lo:]
        m = len(seg) - W + 1
        nfft = 1 << int(np.ceil(np.log2(len(seg) + W)))
        num = np.fft.irfft(np.fft.rfft(seg, nfft) * np.conj(np.fft.rfft(tpl, nfft)), nfft)[:m]
        c1 = np.concatenate([[0], np.cumsum(seg)])
        c2 = np.concatenate([[0], np.cumsum(seg ** 2)])
        s1, s2 = c1[W:W + m] - c1[:m], c2[W:W + m] - c2[:m]
        den = np.sqrt(np.maximum(s2 - s1 ** 2 / W, 1e-12))
        ncc = num / den
        i = int(np.argmax(ncc))
        if ncc[i] >= threshold and (best is None or ncc[i] > best[1]):
            best = (round((lo + i) * frame_s, 1), round(float(ncc[i]), 2))
    return best


def steady_tone_runs(f0s: list, min_windows: int = 3, tol: float = 0.03) -> list[tuple[int, int, float]]:
    """Runs of >= 3 consecutive 20 s windows (10 s hop) sharing one harmonic fundamental
    within 3 %: an intermittent machine whine. Birdsong changes pitch between windows.
    ab-006: fs-583979 holds 600 Hz from 200-240 s, heard as "slight whirring, intermittent".
    Returns (first window, last window, f0) per run; windows are 10 s apart."""
    runs, i = [], 0
    while i < len(f0s):
        if f0s[i] is None:
            i += 1
            continue
        j = i
        while j + 1 < len(f0s) and f0s[j + 1] is not None and abs(f0s[j + 1] - f0s[i]) <= tol * f0s[i]:
            j += 1
        if j - i + 1 >= min_windows:
            runs.append((i, j, float(f0s[i])))
        i = j + 1
    return runs


def harmonic_whine(psd: np.ndarray, sr: int, min_harmonics: int = 4, prom_db: float = 3.5):
    """A steady machine whine: a fundamental (100-2000 Hz) with >= 4 of its first 6 harmonics standing
    above the local spectrum. ab-004: fs-326444's 750 Hz series was heard as "a strange whirring";
    birdsong moves in pitch, so it never lines up in a long average. Returns (f0, count) or None."""
    db = 10 * np.log10(psd + 1e-20)
    prom = db - median_filter(db, 31)
    best = None
    for f0 in range(100, 2001):
        n = sum(prom[k * f0 - 1:k * f0 + 2].max() > prom_db for k in range(1, 7) if k * f0 < sr / 2 - 2)
        if n >= min_harmonics and (best is None or n > best[1]):
            best = (f0, n)
    return best


def add(file: str, asset_id: str, tags: list[str], licence: str, catalogue_path=DEFAULT_CATALOGUE,
        origin="field-recording", description="", species=None, attribution=None, source_url=None,
        segments: str | None = None, copy=True, composition: dict | None = None) -> dict:
    allowed = {"CC0", "CC-BY", "owned", "licensed", "commercial-generated"}
    if licence not in allowed:
        raise ValueError(f"licence '{licence}' not accepted; use one of {sorted(allowed)} (non-commercial licences are never accepted)")
    catalogue_path = Path(catalogue_path)
    src = Path(file)
    dest_dir = catalogue_path.parent / origin
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{asset_id}{src.suffix.lower()}"
    if copy and src.resolve() != dest.resolve():
        shutil.copy2(src, dest)
    tech, issues = measure(dest)
    if origin == "composed":
        # these look for a field recording's contamination; music is built of held tones, bass and its own repeats
        issues = [i for i in issues if i not in ("wind-noise", "hum", "machine-tone", "looped-upload")]
    asset = {
        "id": asset_id,
        "path": str(dest.relative_to(catalogue_path.parent)),
        "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(),
        "origin": origin,
        "description": description or src.stem,
        "tags": tags,
        "licence": {"type": licence},
        "technical": tech,
        "quality": {"issues": issues},
    }
    if composition:
        asset["composition"] = composition
    if species:
        asset["species"] = species
    if attribution:
        asset["licence"]["attribution"] = attribution
    if source_url:
        asset["licence"]["source_url"] = source_url
    if segments == "auto":
        x, sr = sf.read(str(dest), always_2d=True, dtype="float32")
        segs = detect_segments(x.mean(axis=1), sr)
        if segs:
            asset["segments"] = segs
    data = json.loads(catalogue_path.read_text())
    if any(a["id"] == asset_id for a in data["assets"]):
        raise ValueError(f"asset id '{asset_id}' already exists")
    data["assets"].append(asset)
    tmp = catalogue_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    try:
        Catalogue.load(tmp)          # validate before replacing the real catalogue
    except Exception:
        tmp.unlink()
        raise
    tmp.replace(catalogue_path)
    return asset
