"""The Pulse's recorded hits (ADR 0022), rendered with the music-production skill.

Every hit sounds alone, two seconds from the next, at three strengths (two for the marimba), each voice on its
own part so its stem holds only that voice. `slice.py` then cuts the stems into one file per hit.

    python tools/aura/beat-samples/compose.py            # writes renders/beat-samples/song.json and hits.json
    python tools/aura/beat-samples/compose.py --kit k.json  # one more kit from a spec (see load_kit), the rest kept
    python <skill>/scripts/studio.py render renders/beat-samples/song.json --config <config> \
        --output renders/beat-samples/render
    python tools/aura/beat-samples/slice.py              # writes public/beats/ and src/engine/pulse/beat-bank.json

Needs the skill's configuration with the `vcsl` and `vcsl_world` banks (both CC0 1.0, Versilian Studios);
the drum machine is the skill's own synthesis. Set MUSIC_SKILL and MUSIC_SKILL_CONFIG to override where they are.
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
ROOT = Path(os.environ.get("AURA_ROOT") or Path(__file__).resolve().parents[3].parent / "aura")
OUT = ROOT / 'renders' / 'beat-samples'

# 60 BPM: a beat is a second; a hit every second beat.
TEMPO = 60
SPACING_BEATS = 2
DRUM_VELOCITIES = {'soft': 50, 'mid': 82, 'hard': 112}
TONE_VELOCITIES = {'soft': 58, 'hard': 96}
# AURA's tone voice puts the root in 160-330 Hz and plays its fifth and octave above, so up to ~660 Hz:
# whole tones from E3 to F#5, so no note is moved by more than a semitone.
TONE_NOTES = list(range(52, 79, 2))

WORLD = 'vcsl_world 128:25'
# (sample set id, voice, kit, how the part is made, key)
DRUMS = [
    ('thump-acoustic', 'thump', 'acoustic', ('soundfont', WORLD), 36),   # large frame drum, muted
    ('kick-acoustic', 'kick', 'acoustic', ('soundfont', WORLD), 41),     # cajon bass
    ('shaker-acoustic', 'shaker', 'acoustic', ('soundfont', WORLD), 70), # large shaker
    ('tick-acoustic', 'tick', 'acoustic', ('soundfont', WORLD), 75),     # claves
    ('thump-machine', 'thump', 'machine', ('drum_synth', {'style': '808', 'tune': -4, 'decay': 0.8}), 36),
    ('kick-machine', 'kick', 'machine', ('drum_synth', {'style': '808', 'decay': 0.7}), 36),
    ('shaker-machine', 'shaker', 'machine', ('drum_synth', {'style': '808'}), 70),
    ('tick-machine', 'tick', 'machine', ('drum_synth', {'style': '808'}), 37),  # rim shot
]


def load_kit(path):
    """A kit spec (JSON): {"kit": "real", "voices": {"kick": {"instrument": "rusty 128:0", "key": 36}, ...}}, each
    voice (thump, kick, shaker, tick) on a soundfont preset or a drum machine
    ({"engine": "drum_synth", "kit": {"style": "909"}, "key": 36}). Replaces DRUMS with that kit alone."""
    spec = json.loads(Path(path).read_text())
    drums = []
    for voice, how in spec['voices'].items():
        engine = 'drum_synth' if how.get('engine') == 'drum_synth' else 'soundfont'
        drums.append((f'{voice}-{spec["kit"]}', voice, spec['kit'],
                      (engine, how.get('kit', {}) if engine == 'drum_synth' else how['instrument']), how['key']))
    return drums


def main():
    global DRUMS
    if '--kit' in sys.argv:
        DRUMS = load_kit(sys.argv[sys.argv.index('--kit') + 1])
    hits = []
    count = max(len(DRUM_VELOCITIES), len(TONE_NOTES) * len(TONE_VELOCITIES))
    bars = (count * SPACING_BEATS + 3) // 4 + 1
    song = Song('AURA Pulse hits', bars=bars, tempo=TEMPO, config=CONFIG, tail_seconds=3)
    song.section('hits', bars, 'one hit at a time, for slicing')
    song.project['association'] = {'none': 'sample material for AURA\'s beat, not a piece'}

    def at(index):
        beat = index * SPACING_BEATS
        return 1 + beat // 4, 1 + beat % 4, beat * 60 / TEMPO

    for ident, voice, kit, (engine, how), key in DRUMS:
        part_id = ident.replace('-', '_')
        dry = {'reverb_db': -60}
        if engine == 'soundfont':
            part = song.part(part_id, 'drums', how, mix=dry)
        else:
            part = song.part(part_id, 'drums', engine='drum_synth', kit=how, keys=(35, 75), mix=dry)
        for index, (layer, velocity) in enumerate(DRUM_VELOCITIES.items()):
            bar, beat, seconds = at(index)
            part.note(bar, beat, key, 0.5, velocity=velocity)
            hits.append({'set': ident, 'voice': voice, 'kit': kit, 'part': part_id, 'layer': layer,
                         'seconds': seconds, 'key': key})

    if '--kit' in sys.argv:
        # A kit alone: the tone is shared by every kit and stays as it is.
        OUT.mkdir(parents=True, exist_ok=True)
        print(song.save(OUT / 'song.json'))
        (OUT / 'hits.json').write_text(json.dumps(hits, indent=1))
        return
    marimba = song.part('tone', 'harmony', 'vcsl 0:12', mix={'reverb_db': -60})
    index = 0
    for key in TONE_NOTES:
        for layer, velocity in TONE_VELOCITIES.items():
            bar, beat, seconds = at(index)
            marimba.note(bar, beat, key, 1, velocity=velocity)
            hits.append({'set': 'tone', 'voice': 'tone', 'kit': 'any', 'part': 'tone', 'layer': layer,
                         'seconds': seconds, 'key': key})
            index += 1

    OUT.mkdir(parents=True, exist_ok=True)
    print(song.save(OUT / 'song.json'))
    (OUT / 'hits.json').write_text(json.dumps(hits, indent=1))


if __name__ == '__main__':
    main()
