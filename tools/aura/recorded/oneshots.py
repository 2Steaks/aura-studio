"""A one-shot set for an events lane (ADR 0026), made with the music-production skill: pops, drops, plucks,
single hits. A spec names the sound (any part the skill's builder takes) and the notes to play; each sounds
alone, two seconds from the next, the skill renders them, and each is cut at its onset to where it falls 30 dB
under its peak, levelled with the others and written through `audiolib.write_set`.

    python tools/aura/recorded/oneshots.py soundscapes/<id>/<set>.oneshots.json [--dry-run]

The spec (JSON):
    {"set": "pops", "licence": "CC0-1.0",
     "part": {"engine": "surge", "surge": {"preset": "<catalog id>"}}      # or {"instrument": "vcsl_world 128:25"},
                                                                         # or {"engine": "drum_synth", "kit": {...}}
     "notes": [{"key": 72, "velocity": 70, "beats": 0.25}, ...],
     "reverb_db": -30}

Banks the setup installs are CC0 or MIT, Surge XT's factory patches are free to render with, so a set made
here is CC0-1.0 unless a bank you added says otherwise. Needs the skill's configuration (MUSIC_SKILL,
MUSIC_SKILL_CONFIG override where they are).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audiolib  # noqa: E402
from ingest import trim_one_shot  # noqa: E402

SKILL = Path(os.environ.get(
    'MUSIC_SKILL',
    Path.home() / '.claude/plugins/cache/music-skill/music-skill/0.11.0/skills/music-production'))
CONFIG = os.environ.get('MUSIC_SKILL_CONFIG', str(Path.home() / '.music-skill/local-config.studio.json'))
sys.path.insert(0, str(SKILL / 'scripts'))
from musiclib.builder import Song  # noqa: E402

TEMPO = 60
SPACING_BEATS = 2


def main():
    spec_path = Path(sys.argv[1])
    dry = '--dry-run' in sys.argv
    spec = json.loads(spec_path.read_text())
    set_id = spec['set']
    out = audiolib.ROOT / 'renders' / 'recorded' / set_id
    out.mkdir(parents=True, exist_ok=True)
    notes = spec['notes']
    bars = (len(notes) * SPACING_BEATS + 3) // 4 + 1
    song = Song(f'AURA one-shots: {set_id}', bars=bars, tempo=TEMPO, config=CONFIG, tail_seconds=3)
    song.section('hits', bars, 'one sound at a time, for slicing')
    song.project['association'] = {'none': "one-shots for AURA's events lane, not a piece"}
    part_fields = dict(spec['part'])
    instrument = part_fields.pop('instrument', None)
    part = song.part('shot', spec.get('role', 'fx'), instrument,
                     mix={'reverb_db': spec.get('reverb_db', -30)}, **part_fields)
    times = []
    for index, note in enumerate(notes):
        beat = index * SPACING_BEATS
        part.note(1 + beat // 4, 1 + beat % 4, note['key'], note.get('beats', 0.5),
                  velocity=note.get('velocity', 80))
        times.append(beat * 60 / TEMPO)
    print(song.save(out / 'song.json'))
    render = out / 'render'
    if render.exists():
        subprocess.run(['rm', '-rf', str(render)], check=True)
    subprocess.run([sys.executable, str(SKILL / 'scripts' / 'studio.py'), 'render', str(out / 'song.json'),
                    '--config', CONFIG, '--output', str(render)], check=True)
    master = audiolib.read(render / 'stems' / 'shot.wav')
    clips = []
    for seconds in times:
        start = max(0, int((seconds - 0.05) * audiolib.RATE))
        clips.append(trim_one_shot(master[start:start + int(1.9 * audiolib.RATE)], max_seconds=1.8))
    print(f'{len(clips)} one-shots cut')
    if dry:
        return
    audiolib.write_set(set_id, 'one-shots', clips, licence=spec.get('licence', 'CC0-1.0'), credit=spec.get('credit'))


if __name__ == '__main__':
    main()
