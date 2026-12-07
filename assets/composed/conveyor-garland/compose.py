"""The composition script of this piece.  It writes song.json beside it: python compose.py

Conveyor Garland: a 90-bar focus pulse at 120 BPM (exactly 180 s) that loops from bar 1, the music of the soundscape
conveyor-garland-endless (a close soundalike of a supplied reference: its pace, darkness, kinds of sound and its
sparse-to-busy shape, none of its notes).  Three loop layers, each a slider in AURA: pad (pad and drone), plucks,
ticks.  Bars and beats count from 1; a beat is a quarter note."""
import os
import random
import sys

HERE = {os.path.normcase(os.path.realpath(d)) for d in (os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.realpath(__file__)))}
sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.realpath(p or os.curdir)) not in HERE]
from pathlib import Path  # noqa: E402

SKILL = Path.home() / '.claude/plugins/cache/music-skill/music-skill/0.11.0/skills/music-production/scripts'
sys.path.insert(0, str(SKILL))
from musiclib import blocks, expression  # noqa: E402
from musiclib.builder import Song  # noqa: E402
from musiclib.voicing import QUALITIES, parse, voice_lead  # noqa: E402

TITLE = 'Conveyor Garland'
SEED = blocks.seed(TITLE)
R = {p: random.Random(f'{SEED}-{p}') for p in ('pad', 'pluck', 'ticks')}
BARS = 90

song = Song(TITLE, bars=BARS, tempo=120.0, meter=(4, 4), tail_seconds=4, config=Path.home() / '.music-skill/local-config.studio.json')

SECTIONS = [
    ('escalator', 30, 'the ride up: pad, drone and the plucked belt, sparse; ticks only now and then'),
    ('beehive', 30, 'the busy floor: the belt fuller, ticks on every eighth with a sprinkle of sixteenths'),
    ('garland', 30, 'along the rail and back down: the belt and ticks thin out again into bar 1'),
]
for ident, bars, intent in SECTIONS:
    song.section(ident, bars, intent=intent)

# One chord every six bars (12 s), over a D drone's colours (D Dorian, lukewarm: neither bright major nor dark minor).
PLAN = {
    'escalator': ['Dm9', 'Bbmaj7', 'Dm9', 'G6', 'Am7'],
    'beehive': ['Dm9', 'Cadd9', 'Bbmaj9', 'Fmaj7', 'G6'],
    'garland': ['Bbmaj7', 'Dm9', 'G6', 'Am7', 'Asus4'],
}
CHANGES = []  # (bar, symbol, section)
bar = 1
for ident, bars, _ in SECTIONS:
    assert len(PLAN[ident]) * 6 == bars, ident
    for sym in PLAN[ident]:
        song.harmony(bar, 1, sym)
        CHANGES.append((bar, sym, ident))
        bar += 6
SEC = {}
for b0, sym, sec in CHANGES:
    for b in range(b0, b0 + 6):
        SEC[b] = sec


def pcs(sym):
    c = parse(sym)
    return [(c['root'] + i) % 12 for i in QUALITIES[c['quality']]]


def chord_at(b):
    return [s for b0, s, _ in CHANGES if b0 <= b][-1]


pad = song.part('pad', 'pad', engine='surge', surge={'preset': 'factory/pads/mks_70_warm_pad'},
                mix={'level_dbfs': -18, 'highpass': 80, 'lowpass': 5000, 'reverb_db': -14, 'width': 0.35,
                     'eq': [{'type': 'low_shelf', 'hz': 200, 'db': 9}, {'type': 'high_shelf', 'hz': 1000, 'db': 4}]})
drone = song.part('drone', 'bass', engine='surge', surge={'preset': 'factory/basses/mellow'},
                  mix={'level_dbfs': -14, 'highpass': 55, 'lowpass': 500, 'width': 0})
pluck = song.part('pluck', 'melody', engine='surge', surge={'preset': 'factory/plucks/gliss_pluck'},
                  mix={'level_dbfs': -19, 'highpass': 120, 'lowpass': 6500, 'reverb_db': -12, 'width': 0.3,
                       'eq': [{'type': 'high_shelf', 'hz': 1200, 'db': 8}]})
ticks = song.part('ticks', 'drums', engine='drum_synth', drums=True,
                  mix={'level_dbfs': -40, 'highpass': 1500, 'lowpass': 5000, 'reverb_db': -16, 'width': 0.3,
                         'eq': [{'type': 'peak', 'hz': 3500, 'db': 9, 'q': 0.8}, {'type': 'high_shelf', 'hz': 6000, 'db': -14}]})

# ---- drone: the beehive's hum, a low root struck every two bars, long and soft ------------------------------------
for b in range(1, BARS + 1, 2):
    r = parse(chord_at(b))['root']
    drone.note(b, 1, 43 + (r - 7) % 12, 7.9, velocity=52)  # G2-F#3, 98-185 Hz: the reference's weight is 125-250 Hz

# ---- pad: four voices, voice-led, common tones held over the changes ----------------------------------------------
pv = voice_lead([s for _, s, _ in CHANGES], voices=4, low=50, high=69)
VEL = {'escalator': 50, 'beehive': 56, 'garland': 52}


def held(part, bars, voicings, vel, span=6):
    open_ = {}
    for b0, v in zip(bars, voicings):
        for p in [p for p in open_ if p not in v]:
            s0, ve = open_.pop(p)
            part.note(s0, 1, p, (b0 - s0) * 4 + 0.25, velocity=ve)
        for p in v:
            open_.setdefault(p, (b0, vel(b0)))
    end = bars[-1] + span
    for p, (s0, ve) in open_.items():
        part.note(s0, 1, p, (end - s0) * 4, velocity=ve)


held(pad, [b0 for b0, _, _ in CHANGES], pv, lambda b: VEL[SEC[b]] + R['pad'].randint(-3, 3))

# ---- plucks: the sushi belt.  Seven dishes (chord tones) go round, one per eighth, against an eight-step bar, so the
# same notes come round on new beats; a density mask (eleven steps) decides which eighths sound.  Each chord change is
# a hurdle: its first beat is left out.  Tinsel: now and then a note an octave up, softly. -------------------------
DENSITY = {'escalator': 0.46, 'beehive': 0.64, 'garland': 0.54}
MASK = [1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1]
step = 0
for b in range(1, BARS + 1):
    sym = chord_at(b)
    tones = sorted({p for p in range(55, 72) if p % 12 in pcs(sym)})
    belt = (tones * 2)[:7]
    sec = SEC[b]
    dens = DENSITY[sec]
    if sec == 'garland' and b > 80:  # thinning into bar 1
        dens = DENSITY['garland'] - (b - 80) * 0.012
    for e in range(8):
        step += 1
        beat = 1 + e * 0.5
        if any(b == b0 for b0, _, _ in CHANGES) and beat < 2:
            continue  # the hurdle
        if not MASK[step % 11] or R['pluck'].random() > dens / 0.64:
            continue
        p = belt[step % 7]
        vel = 46 + (6 if e in (0, 4) else 0) + R['pluck'].randint(-5, 5)
        if R['pluck'].random() < 0.06 and p + 12 <= 79:
            p, vel = p + 12, vel - 8  # tinsel
        pluck.note(b, beat, p, 0.45, velocity=vel)

# ---- ticks: denim and floorboards.  Closed-hat ticks, soft: off-beats now and then on the escalator, every eighth on
# the beehive floor with a sprinkle of sixteenths, then thinning back. ----------------------------------------------
for b in range(1, BARS + 1):
    sec = SEC[b]
    for s in range(16):
        beat = 1 + s * 0.25
        eighth, offbeat = s % 2 == 0, s % 4 == 2
        if sec == 'escalator':
            prob = 0.45 if offbeat else 0.0
        elif sec == 'beehive':
            prob = 0.92 if eighth else 0.16
        else:
            prob = (0.85 if eighth else 0.06) if b <= 78 else (0.45 if offbeat else 0.0) + max(0, (84 - b) / 6) * (0.4 if eighth and not offbeat else 0)
        if R['ticks'].random() < prob:
            vel = (40 if offbeat else 34 if eighth else 26) + R['ticks'].randint(-4, 4)
            ticks.note(b, beat, 42, 0.2, velocity=vel)

# ---- the project's other fields ------------------------------------------------------------------------------------
song.project['style'] = {'primary': 'electronic/ambient'}
song.project['loop'] = {'start_bar': 0, 'layers': {'pad': ['pad', 'drone'], 'plucks': ['pluck'], 'ticks': ['ticks']}}
song.project['mix'] = {'chain': 'bus', 'rules': 2, 'target_lufs': -18, 'mono_below_hz': 200}
song.project['association'] = {
    'source': 'draw', 'seed': 2384813637,
    'words': ['lukewarm', 'escalator', 'garland', 'sprinkle', 'hurdle', 'floorboard', 'denim', 'beehive', 'sushi',
              'crayon', 'bob', 'tinsel'],
    'whole': ('A lukewarm Saturday in a department store before the holidays. You ride the escalator up through the '
              'beehive hum of the floor below; garlands and tinsel are strung along the rail; at the sushi bar the '
              'conveyor belt carries its dishes round and round, the same ones coming back in new places. A child\'s '
              'crayon drawing in five colours is taped by the lift, a toy bobs on a shelf, denim brushes denim and the '
              'old floorboards tick underfoot. A sprinkle of busier footsteps in the middle, and at each landing a '
              'small hurdle, one step skipped.'),
    'gives': [
        {'level': 'harmony', 'what': 'lukewarm: D Dorian, neither bright major nor dark minor; crayon: chords that keep to a few plain colours, one every six bars over a low drone', 'where': 'throughout'},
        {'level': 'rhythm', 'what': 'sushi: a seven-note belt over an eight-step bar under an eleven-step mask, so the pattern never lines up the same way twice in a pass; hurdle: each chord change leaves its first beat out; escalator: a steady 120 BPM eighth-note pulse', 'where': 'plucks, ticks'},
        {'level': 'sounds', 'what': 'bob: a gliding pluck whose notes dip; beehive: a warm analogue pad and a low hum; denim and floorboard: soft closed-hat ticks, high-passed and dark; tinsel: a rare pluck an octave up', 'where': 'pad, drone, pluck, ticks'},
        {'level': 'form', 'what': 'escalator, beehive, garland: sparse, busy, thinning, which is the reference\'s shape (sparse ticks, then about four a second) with a way back to the start for the loop', 'where': 'sections'},
    ],
}
song.project['plan'] = {
    'identity': 'A dark, steady 120 BPM pulse of soft gliding plucks over a warm D Dorian pad, ticks rising and falling.',
    'high_point': {'section': 'beehive', 'means': 'the belt at its fullest and ticks on every eighth: the busiest it gets, still soft'},
    'sections': [
        {'section': 'escalator', 'sounds': ['pad', 'drone', 'pluck', 'ticks'], 'leads': 'pluck'},
        {'section': 'beehive', 'sounds': ['pad', 'drone', 'pluck', 'ticks'], 'leads': 'pluck', 'differs': 'ticks on every eighth, the belt fuller'},
        {'section': 'garland', 'sounds': ['pad', 'drone', 'pluck', 'ticks'], 'leads': 'pluck', 'differs': 'thinning back to the escalator\'s density by bar 90'},
    ],
}
song.project['decisions'] = [
    'treatment pad: high-pass 80 Hz, low-pass 5 kHz (the reference falls 22 dB by 8 kHz); width 0.6; reverb send -14 dB.',
    'treatment drone: high-pass 35 Hz, low-pass 500 Hz, centred: the hum under the pad (the reference\'s 63-250 Hz weight).',
    'treatment pluck: high-pass 120 Hz, low-pass 4 kHz, width 0.5, reverb send -12 dB: the reference\'s notes sit at 110-350 Hz and nothing of theirs is bright.',
    'treatment ticks: high-pass 2.5 kHz, low-pass 7 kHz, quiet (-30 dBFS), reverb send -16 dB: the reference\'s ticks are faint streaks up to about 6 kHz.',
    'mix target -18 LUFS with true peak <= -1: the soundscape engine sets the final level.',
    'treatment (r2): ticks low-passed at 5 kHz and 6 dB down, pluck low-pass 6.5 kHz, drone up an octave (G2-F#3) with a 70 Hz high-pass, pad low shelf +5 dB at 180 Hz, widths narrowed (pad 0.35, pluck 0.3, ticks 0.3), the belt a little denser: r1 measured 8-16 kHz 22-24 dB over the reference, 2 kHz 8 dB under, 63 Hz 6.5 dB over and 125 Hz 7.5 dB under (relative to 1 kHz), mids wider (L/R -0.41 against a mono reference) and 0.77 of its onsets.',
    'treatment (r3): ticks 8 dB down and low-passed at 4 kHz; pluck high shelf +8 dB from 1.2 kHz, pad +4 dB from 1 kHz: r2 still had 8-16 kHz 12-13 dB over the reference and 2 kHz 8 dB under (relative to 1 kHz); by stem, the ticks carried the top (their 8 kHz band 10 dB over the mix\'s 1 kHz) and nothing filled 1-2 kHz.',
    'treatment (r4): drone up 5 dB (high-pass 55 Hz), pad low shelf +9 dB at 200 Hz, ticks up 4 dB with a 5 kHz low-pass: r3 had 63-250 Hz 4-8 dB under the reference and 4 kHz 8 dB under (relative to 1 kHz).',
    'treatment (r6): the ticks\' hat reshaped by EQ, +9 dB at 3.5 kHz and -14 dB above 6 kHz (r5 tuned it an octave down, which moved its noise by under 2 dB): r4-r5 had 4 kHz 6 dB under and 8-16 kHz 7 dB over the reference (relative to 1 kHz).',
    'melody_durations:pluck: one length on purpose: the belt is a plucked pattern of equal eighths, like the reference\'s, not a phrased line; its variety is in which steps sound and the hurdles.',
    'widespread_lowpass: the reference falls 9 dB by 4 kHz and 22 by 8 kHz, almost nothing above; a muffled top is the style here (a dark focus pulse).',
    'loop_seam.pitch: Asus4 into Dm9 at the loop point is the V-i the loop leans on; C and F are the D minor chord\'s seventh and third, arriving with it.',
]

expression.apply(song.project, {'pad': None, 'drone': None}, seed=SEED, drift='time')
song.save(Path(__file__).resolve().parent / 'song.json')
