"""The first stem set (ADR 0025): "evening", eight short phrases for solo piano in D, written with the
music-production skill. Each phrase is six bars at 60 BPM (24 s) that start and end softly, so any one may
follow any other; then its last chord rings on. The phrases are spaced ten bars apart so `slice` can cut
each with its own tail and nothing of the next (32 s each, 3 s faded, through `audiolib.write_set`).

    python tools/aura/recorded/sets/evening.py compose   # writes renders/recorded/evening/song.json, phrases.json
    python <skill>/scripts/studio.py render renders/recorded/evening/song.json --config <config> \
        --output renders/recorded/evening/render
    python tools/aura/recorded/sets/evening.py slice     # writes public/recorded/evening/ and the manifest

Harmony: Relax's vocabulary (ninths, sixths, open voicings in the low mids) over D, the bed's drone. No
dominant cadences: every chord is a place to rest. The melody moves by step and small leaps in D major,
mostly within a sixth, and each phrase ends on a chord tone, held.

Needs the skill's configuration with the `vcsl` bank (CC0 1.0, Versilian Studios: the Steinway grand).
"""
import json
import os
import sys
from pathlib import Path

SKILL = Path(os.environ.get(
    'MUSIC_SKILL',
    Path.home() / '.claude/plugins/cache/music-skill/music-skill/0.11.0/skills/music-production'))
CONFIG = os.environ.get('MUSIC_SKILL_CONFIG', str(Path.home() / '.music-skill/local-config.studio.json'))
sys.path.insert(0, str(SKILL / 'scripts'))
from musiclib.builder import Song  # noqa: E402

# The AURA checkout these write into (ADR-033): AURA_ROOT, else ../aura beside this repo.
ROOT = Path(os.environ.get("AURA_ROOT") or Path(__file__).resolve().parents[4].parent / "aura")
SET = 'evening'
OUT = ROOT / 'renders' / 'recorded' / SET

TEMPO = 60
PHRASE_BARS = 6
SPACING_BARS = 10
ROOT_HZ = 73.42  # D2: the bed's drone sounds an octave below, at the Relax register

# Left-hand voicings, low to high (MIDI).
CHORDS = {
    'Dadd9': [38, 45, 54, 64],   # D2 A2 F#3 E4: the ninth above, clear of the low register
    'G69': [43, 50, 59, 64],     # G2 D3 B3 E4
    'Bm7': [47, 54, 57, 62],     # B2 F#3 A3 D4: no C#, which rubbed against the melody's D
    'Em9': [40, 47, 50, 54],     # E2 B2 D3 F#3
    'Asus2': [45, 52, 57, 59],   # A2 E3 A3 B3
    'Gmaj7': [43, 50, 54, 59],   # G2 D3 F#3 B3
    'F#m7': [42, 49, 52, 57],    # F#2 C#3 E3 A3
    'D/F#': [42, 50, 57, 62],    # F#2 D3 A3 D4
}

# Each phrase: its chords (each two bars, the last ringing on) and its melody as
# (bar, beat, pitch, beats, velocity), bars counted from 1 within the phrase.
PHRASES = [
    (['Dadd9', 'G69', 'Dadd9'],
     [(1, 2, 66, 2, 40), (1, 4, 69, 1, 38), (2, 1, 71, 3, 42), (3, 1, 69, 2, 40), (3, 3, 64, 2, 36),
      (4, 1, 66, 4, 38), (5, 2, 62, 7, 34)]),
    (['Bm7', 'G69', 'Asus2'],
     [(1, 1, 74, 3, 40), (1, 4, 73, 1, 36), (2, 1, 71, 4, 40), (3, 2, 66, 2, 36), (3, 4, 69, 1, 36),
      (4, 1, 71, 3, 38), (5, 1, 69, 2, 36), (5, 3, 64, 6, 32)]),
    (['Gmaj7', 'Dadd9', 'Em9'],
     [(1, 3, 71, 2, 38), (2, 1, 74, 2, 42), (2, 3, 71, 2, 38), (3, 1, 69, 4, 40), (4, 2, 66, 2, 36),
      (5, 1, 64, 3, 36), (5, 4, 66, 6, 32)]),
    (['Em9', 'Asus2', 'Dadd9'],
     [(1, 2, 64, 2, 36), (1, 4, 66, 1, 36), (2, 1, 69, 3, 40), (3, 1, 71, 2, 40), (3, 3, 69, 2, 36),
      (4, 1, 64, 4, 36), (5, 1, 66, 2, 34), (5, 3, 62, 7, 30)]),
    (['F#m7', 'Bm7', 'G69'],
     [(1, 1, 69, 2, 38), (1, 3, 73, 2, 40), (2, 1, 76, 4, 42), (3, 2, 74, 2, 38), (3, 4, 73, 1, 34),
      (4, 1, 71, 4, 38), (5, 2, 74, 1, 34), (5, 3, 71, 7, 30)]),
    (['Dadd9', 'D/F#', 'Gmaj7'],
     [(1, 3, 78, 2, 34), (2, 1, 76, 2, 36), (2, 3, 74, 2, 34), (3, 1, 73, 3, 36), (3, 4, 69, 1, 32),
      (4, 1, 71, 4, 36), (5, 1, 74, 2, 32), (5, 3, 71, 7, 30)]),
    (['Asus2', 'G69', 'Dadd9'],
     [(1, 2, 71, 3, 36), (2, 1, 69, 2, 38), (2, 3, 64, 2, 34), (3, 1, 66, 3, 38), (3, 4, 64, 1, 32),
      (4, 1, 62, 4, 36), (5, 2, 69, 2, 32), (5, 4, 66, 6, 30)]),
    (['Bm7', 'Bm7', 'Gmaj7'],
     [(1, 3, 66, 3, 34), (2, 3, 69, 2, 34), (3, 2, 71, 4, 36), (5, 1, 74, 2, 32), (5, 3, 71, 7, 28)]),
]

CHORD_VELOCITY = 32
# Each chord rolled gently from the bottom, a few tens of milliseconds a note.
ROLL_MS = 30
# The last chord rings on past the phrase into its tail.
LAST_CHORD_BEATS = 14


def main():
    bars = SPACING_BARS * len(PHRASES)
    song = Song('AURA stems: evening', bars=bars, tempo=TEMPO, config=CONFIG, tail_seconds=6)
    song.section('phrases', bars, 'eight phrases for AURA to re-sequence, ten bars apart, for slicing')
    song.project['association'] = {'none': 'stem material for AURA to re-sequence, not a piece'}
    # The CC0 Steinway grand; a little room of its own, as the engine adds none to stems.
    piano = song.part('piano', 'harmony', 'vcsl 0:0', mix={'level_dbfs': -18, 'reverb_db': -14})

    phrases = []
    for index, (chords, melody) in enumerate(PHRASES):
        first = 1 + index * SPACING_BARS
        for slot, name in enumerate(chords):
            last = slot == len(chords) - 1
            for order, pitch in enumerate(CHORDS[name]):
                piano.note(first + 2 * slot, 1, pitch, LAST_CHORD_BEATS if last else 8,
                           velocity=CHORD_VELOCITY - order, timing_ms=order * ROLL_MS)
        for bar, beat, pitch, beats, velocity in melody:
            piano.note(first + bar - 1, beat, pitch, beats, velocity=velocity)
        phrases.append({'index': index, 'seconds': (first - 1) * 4 * 60 / TEMPO, 'chords': chords})

    OUT.mkdir(parents=True, exist_ok=True)
    print(song.save(OUT / 'song.json'))
    (OUT / 'phrases.json').write_text(json.dumps(
        {'set': SET, 'rootHz': ROOT_HZ, 'phraseSeconds': PHRASE_BARS * 4 * 60 / TEMPO, 'phrases': phrases},
        indent=1))


CUT_SECONDS = 32
FADE_SECONDS = 3


def slice_set():
    sys.path.insert(0, str(ROOT / 'tools' / 'recorded'))
    import audiolib
    meta = json.loads((OUT / 'phrases.json').read_text())
    master = audiolib.read(OUT / 'render' / 'master.wav')
    clips = []
    for each in meta['phrases']:
        start = max(0, int((each['seconds'] - 0.01) * audiolib.RATE))
        clips.append(audiolib.fade(master[start:start + CUT_SECONDS * audiolib.RATE], 0.01, FADE_SECONDS))
    audiolib.write_set(SET, 'phrases', clips, licence='CC0-1.0', root_hz=meta['rootHz'])


if __name__ == '__main__':
    {'compose': main, 'slice': slice_set}[sys.argv[1] if len(sys.argv) > 1 else 'compose']()
