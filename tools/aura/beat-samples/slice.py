"""Cut the rendered stems into the Pulse's one-shots (ADR 0022): one MP3 per hit in public/beats/, and the
manifest the engine reads, src/engine/pulse/beat-bank.json. See compose.py for the whole pipeline.

Each hit is cut from its known time: it starts 2 ms before its onset (the first sample above 3% of its
peak), ends where its level stays 60 dB under its peak (at most 1.9 s), with a 6 ms fade to exact silence,
then 20 ms of silence (for MP3's coding noise to die away in), and is normalised to a peak of -1 dBFS (the engine sets its level). Its own peak before normalising is kept
in the manifest, so the three strengths keep their relation if ever wanted.
"""
import os
import json
import subprocess
from pathlib import Path

import numpy as np

# The AURA checkout these write into (ADR-033): AURA_ROOT, else ../aura beside this repo.
ROOT = Path(os.environ.get("AURA_ROOT") or Path(__file__).resolve().parents[3].parent / "aura")
RENDER = ROOT / 'renders' / 'beat-samples'
PUBLIC = ROOT / 'public' / 'beats'
MANIFEST = ROOT / 'src' / 'engine' / 'pulse' / 'beat-bank.json'

RATE = 48_000
PRE_ROLL = 0.002
ONSET_SHARE = 0.03
FLOOR_DB = -60
MAX_SECONDS = 1.9
FADE_SECONDS = 0.006
TAIL_SECONDS = 0.02
PEAK = 10 ** (-1 / 20)
BITRATE = '160k'


def read(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', '2', '-ar', str(RATE), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)


def cut(audio, seconds):
    window = audio[max(0, int((seconds - 0.05) * RATE)):int((seconds + MAX_SECONDS + 0.05) * RATE)]
    level = np.abs(window).max(axis=1)
    peak = float(level.max())
    if peak <= 0:
        raise ValueError(f'silent hit at {seconds} s')
    onset = int(np.argmax(level > ONSET_SHARE * peak))
    start = max(0, onset - int(PRE_ROLL * RATE))
    # Where the level, smoothed over 10 ms, last stands above the floor.
    smooth = np.convolve(level, np.ones(480) / 480, mode='same')
    above = np.nonzero(smooth > peak * 10 ** (FLOOR_DB / 20))[0]
    end = min(int(above[-1]) if len(above) else onset, start + int(MAX_SECONDS * RATE))
    hit = window[start:end].astype(np.float64).copy()
    fade = min(len(hit), int(FADE_SECONDS * RATE))
    hit[-fade:] *= np.cos(np.linspace(0, np.pi / 2, fade))[:, None] ** 2
    # Silence after the fade: MP3's coding noise spreads a little past the last sound, and
    # dies away here instead of at the file's end.
    hit = np.concatenate([hit, np.zeros((int(TAIL_SECONDS * RATE), 2))])
    return hit * (PEAK / peak), 20 * np.log10(peak)


def encode(hit, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(RATE), '-ac', '2', '-i', '-',
                    '-c:a', 'libmp3lame', '-b:a', BITRATE, str(path)],
                   input=hit.astype(np.float32).tobytes(), check=True)


def main():
    hits = json.loads((RENDER / 'hits.json').read_text())
    stems = {}
    sets = {}
    for each in hits:
        part = each['part']
        if part not in stems:
            stems[part] = read(RENDER / 'render' / 'stems' / f'{part}.wav')
        audio, peak_db = cut(stems[part], each['seconds'])
        name = f'{each["set"]}-{each["key"]}-{each["layer"]}' if each['voice'] == 'tone' else f'{each["set"]}-{each["layer"]}'
        encode(audio, PUBLIC / f'{name}.mp3')
        entry = sets.setdefault(each['set'], {'voice': each['voice'], 'kit': each['kit'], 'samples': []})
        entry['samples'].append({'file': f'beats/{name}.mp3', 'layer': each['layer'], 'key': each['key'],
                                 'seconds': round(len(audio) / RATE, 3), 'peakDb': round(peak_db, 2)})
    # Kits and levelling gains already measured stay; a new kit is added with gain 1, to be levelled
    # from pulse.test.ts ('is as loud recorded as synthesised' says by how much).
    previous = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {'kits': [], 'sets': {}}
    kits = list(previous.get('kits', []))
    for ident, entry in sets.items():
        entry['gain'] = previous.get('sets', {}).get(ident, {}).get('gain', 1.0)
        if entry['kit'] != 'any' and entry['kit'] not in kits:
            kits.append(entry['kit'])
    merged = {**previous.get('sets', {}), **sets}
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps({'source': 'soundscape-skills tools/aura/beat-samples (AURA ADR 0022)', 'kits': kits, 'sets': merged},
                                   indent=2) + '\n')
    total = sum(p.stat().st_size for p in PUBLIC.glob('*.mp3'))
    print(f'{sum(len(s["samples"]) for s in sets.values())} hits, {total / 1024:.0f} KB in {PUBLIC}')


if __name__ == '__main__':
    main()
