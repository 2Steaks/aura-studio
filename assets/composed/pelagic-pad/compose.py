"""The composition script of this piece.  It writes song.json beside it: python compose.py

Pelagic Drift Pad: a 54-bar, 180 s warm chord bed at 72 BPM for the soundscape examples/pelagic-drift.  Six
nine-bar areas (one chord every 30 s), four voices held across the changes, no melody, no bass line and no
beat.  Bars and beats count from 1; a beat is a quarter note; a pitch is a MIDI number or a name (C4 is 60)."""
import os
import sys

HERE = {os.path.normcase(os.path.realpath(d)) for d in (os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.realpath(__file__)))}
sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.realpath(p or os.curdir)) not in HERE]
from pathlib import Path  # noqa: E402

SKILL = Path.home() / '.claude/plugins/cache/music-skill/music-skill/0.11.0/skills/music-production/scripts'
sys.path.insert(0, str(SKILL))
from musiclib.builder import Song  # noqa: E402
from musiclib.voicing import parse, voice_lead  # noqa: E402

song = Song('Pelagic Drift Pad', bars=54, tempo=72.0, meter=(4, 4), tail_seconds=8,
            config=Path.home() / '.music-skill/local-config.json')

SECTIONS = [
    ('boardwalk', 9, 'the surface: a warm Dmaj9 opens, wide and slow'),
    ('blackout', 9, 'the light goes: Bm9, darker, the voices sink a step'),
    ('pour', 9, 'the rain: Gmaj9, the warmest colour, held still'),
    ('climb', 9, 'the swell lifts: Em9, the upper voice reaching'),
    ('cot', 9, 'suspended: Gmaj9 again, softer, the motion inside the patch'),
    ('return', 9, 'back to the loop: A7sus4, open, leaning home to Dmaj9'),
]
for ident, bars, intent in SECTIONS:
    song.section(ident, bars, intent=intent)

PLAN = {
    'boardwalk': ['Dmaj9'],
    'blackout': ['Bm9'],
    'pour': ['Gmaj9'],
    'climb': ['Em9'],
    'cot': ['Gmaj9'],
    'return': ['A7sus4'],
}
CHANGES = []  # (bar, symbol, section)
bar = 1
for ident, bars, _ in SECTIONS:
    for sym in PLAN[ident]:
        song.harmony(bar, 1, sym)
        CHANGES.append((bar, sym, ident))
        bar += bars
assert bar == 55

pad = song.part('pad', 'pad', engine='surge', surge={'preset': 'vospi/pads/stillness_in_time'},
                mix={'level_dbfs': -14, 'highpass': 40, 'lowpass': 2600, 'reverb_db': -18, 'width': 1})

# Four voices, low and close: the pad glues the 100-500 Hz region; the ocean keeps the sub and the rain the air.
pv = voice_lead([s for _, s, _ in CHANGES], voices=4, low=48, high=69)
VEL = {'boardwalk': 54, 'blackout': 52, 'pour': 56, 'climb': 55, 'cot': 52, 'return': 50}


def held(part, bars, voicings, velocity, overlap=0.0):
    """Each voicing from its bar's downbeat; a pitch the next chord keeps is held over the change, not struck again."""
    open_ = {}
    for k, (b0, v) in enumerate(zip(bars, voicings)):
        for p in [p for p in open_ if p not in v]:
            s0, ve = open_.pop(p)
            part.note(s0, 1, p, (b0 - s0) * 4 + (overlap if k < len(bars) - 1 else 0), velocity=ve)
        for p in v:
            open_.setdefault(p, (b0, velocity(b0)))
    end = song.project['clock']['bars'] + 1
    for p, (s0, ve) in open_.items():
        part.note(s0, 1, p, (end - s0) * 4, velocity=ve)


SEC = {b0: sec for b0, _, sec in CHANGES}
held(pad, [b0 for b0, _, _ in CHANGES], pv,
     lambda b: VEL[SEC[b]] + (2 if b <= 9 else 0) + ((b * 7) % 5) - 2)

song.project['style'] = {'primary': 'electronic/ambient'}
song.project['loop'] = {'start_bar': 0}
song.project['mix'] = {'chain': 'bus', 'rules': 2, 'target_lufs': -18, 'mono_below_hz': 250}
song.project['association'] = {
    'source': 'draw', 'seed': 2958723537,
    'words': ['boardwalk', 'bagel', 'golf', 'stripe', 'pour', 'vest', 'scaffold', 'cot', 'climb', 'blackout', 'cream', 'urchin'],
    'whole': ('At the end of a boardwalk, after the blackout, someone in a striped vest finishes a bagel with cream '
              'and pours coffee from a thermos. A golf ball climbs over the water and disappears; a scaffold creaks '
              'beside a canvas cot. Below, a sea urchin drifts through the dark, its spines turning slowly.'),
    'gives': [
        {'level': 'harmony', 'what': 'cream: Dmaj9, the warmest chord, opens and closes the loop; blackout: Bm9, the darkest area, in the middle', 'where': 'boardwalk/return and blackout'},
        {'level': 'form', 'what': 'the climb and the pour: six 30 s areas, one chord each, rising to Gmaj9/Em9 and settling back; nothing hurries', 'where': 'all 54 bars'},
        {'level': 'sounds', 'what': 'the cot: the Stillness In Time patch, a slow swell with a long tail; the urchin: four low voices turning by step; no bright edge (the blackout)', 'where': 'pad'},
        {'level': 'mix', 'what': 'low and wide, under the rain: high-pass 40 Hz, low-pass 2600 Hz, no lead register', 'where': 'pad'},
    ],
}
song.project['plan'] = {
    'identity': 'A slow warm pad that changes colour every 30 s and never asks for attention.',
    'high_point': {'section': 'pour', 'means': 'Gmaj9 at the loudest velocity: the warmest colour, still under the rain'},
    'sections': [
        {'section': 'boardwalk', 'sounds': ['pad'], 'leads': 'pad'},
        {'section': 'blackout', 'sounds': ['pad'], 'leads': 'pad', 'differs': 'Bm9, darker and a touch softer'},
        {'section': 'pour', 'sounds': ['pad'], 'leads': 'pad', 'differs': 'Gmaj9, the warmest and fullest'},
        {'section': 'climb', 'sounds': ['pad'], 'leads': 'pad', 'differs': 'Em9, the upper voice reaches'},
        {'section': 'cot', 'sounds': ['pad'], 'leads': 'pad', 'differs': 'Gmaj9, softer, suspended'},
        {'section': 'return', 'sounds': ['pad'], 'leads': 'pad', 'differs': 'A7sus4, open, leaning home'},
    ],
}
song.project['decisions'] = [
    'treatment pad: high-pass 40 Hz and low-pass 2600 Hz, reverb send -18 dB, full width. The pad lives under the rain and above the ocean sub; it must not mask the humpback (80-3000 Hz), so its energy stays in the 100-500 Hz body.',
    'patch: Vospi Stillness In Time, chosen for warm, slow swell, long tail, wide and moving; one patch only, no second layer: the recipe asks for one warm pad at 10 %.',
    'voicing: four voices, voice-led, low 48-69 (C3-A4). Common tones are held across the 30 s changes, so the pad breathes rather than restrikes.',
    'no melody, no bass line, no beat: the pad is musical glue, not a part to follow.',
    'loop: the last chord A7sus4 leans into Dmaj9 at bar 1; the pad is the only part, so the seam is the harmony, not a level change.',
    'expression: none; the patch has its own slow movement and the soundscape supplies the evolution.',
    'loop_seam.pitch: A7sus4 (A D E G) resolves to Dmaj9 (D F# A C# E) at the loop; F# and C# are the new colour and A, D and E are held, so the seam is a resolution, not a jump.',
    'low_intervals: notes meet at the chord change with no added overlap; the patch release is the only overlap, so the D3/E3 major second of the earlier draft is gone.',
    'tonal_balance: dark by design. The pad is low-passed at 2600 Hz because it sits at 10 % under rain and ocean; the air in the finished soundscape comes from the rain, not the pad.',
]

expression_apply = None  # no player-like timing on a held pad

song.save(Path(__file__).resolve().parent / 'song.json')
