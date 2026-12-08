"""Shared helpers for AURA's recorded sets (ADR 0025, ADR 0026): read any audio FFmpeg can, cut with
click-free fades, match loudness, encode to MP3 under the budget, and record the set in the manifest the
engine reads (src/engine/recorded/recorded-sets.json). Every tool in tools/recorded/ writes through here,
so every set the app gets has the same shape.
"""
import os
import json
import subprocess
from pathlib import Path

import numpy as np

# The AURA checkout these write into (ADR-033): AURA_ROOT, else ../aura beside this repo.
ROOT = Path(os.environ.get("AURA_ROOT") or Path(__file__).resolve().parents[3].parent / "aura")
PUBLIC = ROOT / 'public'
MANIFEST = ROOT / 'src' / 'engine' / 'recorded' / 'recorded-sets.json'

RATE = 48_000
PEAK = 10 ** (-1 / 20)
#: Per Soundscape (ADR 0025); a set counts against the Soundscape that plays it.
MAX_BYTES = 5 * 1024 * 1024
KINDS = ('phrases', 'one-shots', 'bed')
#: Licences a set may carry (the owner's rule: CC0, public domain, CC BY; never NC or ND).
LICENCES = ('CC0-1.0', 'public-domain', 'CC-BY-4.0', 'CC-BY-3.0', 'own-recording')


def read(path, channels=2):
    """Any file FFmpeg reads, as float64 frames x channels at RATE."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', str(channels),
                          '-ar', str(RATE), '-'], check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, channels).astype(np.float64)


def is_mono(audio, tolerance_db=-40):
    """True when the channels are (nearly) the same: a hydrophone, a single microphone."""
    if audio.shape[1] < 2:
        return True
    side = audio[:, 0] - audio[:, 1]
    return rms_db(side) - rms_db(audio) < tolerance_db


def rms_db(audio):
    return 10 * np.log10(np.mean(np.asarray(audio) ** 2) + 1e-20)


def fade(audio, rise_s, fall_s):
    """Equal-power-shaped fades in and out (sin² and cos²), to exact silence at the ends."""
    audio = audio.copy()
    rise = min(len(audio) // 2, int(rise_s * RATE))
    fall = min(len(audio) // 2, int(fall_s * RATE))
    if rise:
        audio[:rise] *= (np.sin(np.linspace(0, np.pi / 2, rise)) ** 2)[:, None]
    if fall:
        audio[-fall:] *= (np.cos(np.linspace(0, np.pi / 2, fall)) ** 2)[:, None]
    return audio


def match_and_normalise(clips):
    """Every clip to the set's mean RMS (none jumps out), then the set to a −1 dBFS peak."""
    levels = [rms_db(each) for each in clips]
    target = float(np.mean(levels))
    clips = [each * 10 ** ((target - level) / 20) for each, level in zip(clips, levels)]
    peak = max(float(np.abs(each).max()) for each in clips) or 1.0
    return [each * (PEAK / peak) for each in clips], levels


def encode(audio, path, bitrate='160k', mono=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if mono and audio.shape[1] > 1:
        audio = audio.mean(axis=1, keepdims=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(RATE), '-ac', str(audio.shape[1]),
                    '-i', '-', '-codec:a', 'libmp3lame', '-b:a', bitrate, str(path)],
                   input=audio.astype(np.float32).tobytes(), check=True)


def write_set(set_id, kind, clips, licence, credit=None, root_hz=None, mono=False, bitrate=None):
    """Match, encode and list a set: public/recorded/<set>/NN.mp3 and its manifest entry. Refuses a
    set over the budget, an unknown kind, or a licence AURA can't use, and a CC BY set without a credit."""
    if kind not in KINDS:
        raise SystemExit(f'kind {kind!r} is not one of {KINDS}')
    if licence not in LICENCES:
        raise SystemExit(f'licence {licence!r} is not one of {LICENCES} (no NC or ND material)')
    if licence.startswith('CC-BY') and not credit:
        raise SystemExit(f'{licence} needs a credit line (who made it, where it came from)')
    if not clips:
        raise SystemExit('no clips to write')
    clips, levels = match_and_normalise(clips)
    bitrate = bitrate or ('96k' if mono else '160k')
    folder = PUBLIC / 'recorded' / set_id
    for old in folder.glob('*.mp3'):
        old.unlink()
    files = []
    for index, clip in enumerate(clips):
        name = f'recorded/{set_id}/{index + 1:02d}.mp3'
        encode(clip, PUBLIC / name, bitrate=bitrate, mono=mono)
        files.append(name)
    size = sum((PUBLIC / name).stat().st_size for name in files)
    print(f'{set_id}: {len(files)} {kind}, {size / 1024 / 1024:.2f} MB '
          f'(RMS before matching {min(levels):+.1f} to {max(levels):+.1f} dB)')
    if size > MAX_BYTES:
        raise SystemExit(f'{set_id} is over the {MAX_BYTES // 1024 // 1024} MB budget (ADR 0025): '
                         'fewer or shorter clips, or mono')
    manifest = json.loads(MANIFEST.read_text())
    entry = {'kind': kind, **({'rootHz': root_hz} if root_hz else {}), 'files': files, 'licence': licence,
             **({'credit': credit} if credit else {})}
    manifest['sets'][set_id] = entry
    MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n')
    subprocess.run(['npx', 'prettier', '--write', '--log-level=warn', str(MANIFEST)], cwd=ROOT)
    return files
