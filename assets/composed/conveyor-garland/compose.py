"""The composition script of this piece.  It writes song.json beside it: python compose.py

Conveyor Garland: a 90-bar focus beat at 120 BPM (exactly 180 s) that loops from bar 1, the music of the soundscape
conveyor-garland-endless (a close soundalike of a supplied reference, beats.mp3: its pace, key, darkness, kinds of
sound and its shape, none of its notes).  Three loop layers, each a slider in AURA: pad (the pad, the low bass and the
tune), pings (the low pings and a few high ones), beat (the kick).  Bars and beats count from 1; a beat is a quarter
note.  Revision 2 (2026-12-07) rebuilt the piece against the second reference after the owner's listening notes."""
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
R = {p: random.Random(f'{SEED}-{p}') for p in ('pad', 'ping', 'beat', 'bass', 'high')}
BARS = 90  # 4/4 at 120 BPM: a bar is 2 s, so 90 bars are 180 s

song = Song(TITLE, bars=BARS, tempo=120.0, meter=(4, 4), tail_seconds=4, config=Path.home() / '.music-skill/local-config.studio.json')

SECTIONS = [
    ('escalator', 30, 'the ride up: a punchy kick each bar, low pings tumbling round it, the pad held'),
    ('beehive', 45, 'the busy floor: a held low bass enters, more pings and a few high ones, the harmony moving'),
    ('garland', 15, 'along the rail and back down: the bass leaves, the pings thin, into bar 1'),
]
for ident, bars, intent in SECTIONS:
    song.section(ident, bars, intent=intent)
SEC = {b: ('escalator' if b <= 30 else 'beehive' if b <= 75 else 'garland') for b in range(1, BARS + 1)}

# Harmony: E minor, the reference's key; our own sequence, a change every five bars (10 s) throughout, so the
# pad keeps moving; the bass joins in the beehive.
CHANGES = [(1, 'Em9'), (6, 'Cmaj7'), (11, 'Am9'), (16, 'Em9'), (21, 'Gmaj7'), (26, 'Dadd9'),
           (31, 'Em9'), (36, 'Gmaj7'), (41, 'Am9'), (46, 'Em9'), (51, 'Bm7'), (56, 'Am9'), (61, 'Gmaj7'),
           (66, 'Dadd9'), (71, 'Cmaj7'), (76, 'Em9'), (81, 'Am9'), (86, 'Em9')]
for b0, sym in CHANGES:
    song.harmony(b0, 1, sym)


def chord_at(b):
    return [s for b0, s in CHANGES if b0 <= b][-1]


def end_of(b0):
    return next((c for c, _ in CHANGES if c > b0), BARS + 1)


def tones(sym):
    c = parse(sym)
    return {(c['root'] + i) % 12 for i in QUALITIES[c['quality']]}


# The pad's tone goes slowly in and out of the box: a low-pass between 0.6 and 4.8 kHz on an 18 s cycle (nine bars,
# ten to the loop), eased like a sine; a slight tape drift moves its colour as well.
BOX = []
for k in range(10):
    for j, frac in enumerate((0.0, 0.146, 0.5, 0.854, 1.0, 0.854, 0.5, 0.146)):
        BOX.append([k * 36 + j * 4.5, round(600 * (8 ** frac))])
BOX.append([360, 600])
pad = song.part('pad', 'pad', engine='surge', surge={'preset': 'factory/pads/mks_70_warm_pad'},
                mix={'level_dbfs': -13, 'highpass': 70, 'lowpass': 5000, 'reverb_db': -22, 'width': 0.4,
                     'eq': [{'type': 'peak', 'hz': 300, 'db': 3, 'q': 0.8}, {'type': 'high_shelf', 'hz': 1500, 'db': 6}],
                     'duck': {'by': 'kick', 'keys': [36], 'depth_db': 3, 'attack_ms': 5, 'hold_ms': 40, 'release_ms': 300},
                     'wow_flutter': {'wow_cents': 6, 'wow_hz': 0.2, 'flutter_cents': 0, 'flutter_hz': 6},
                     'filter_sweep': {'type': 'lowpass', 'resonance': 0.15, 'points': BOX}})
bass = song.part('bass', 'bass', engine='synth',
                 synth={'oscillators': [{'wave': 'sine'}, {'wave': 'triangle', 'level': 0.3}],
                        'filter': {'type': 'lowpass', 'slope': 12, 'resonance': 0.05, 'cutoff_hz': 400},
                        'amp': {'attack': 0.03, 'decay': 0.6, 'sustain': 0.8, 'release': 0.4}, 'mono': True},
                 mix={'level_dbfs': -15, 'highpass': 30, 'lowpass': 400, 'width': 0})
# The pings: a sine struck with a fast fall in pitch (an octave in 25 ms) and gone in about a tenth of a second, low
# (E1-E2); and a few high ones (E4-B4), a softer bell-like blip.  Both dry and close.
ping = song.part('ping', 'rhythm', engine='synth',
                 synth={'oscillators': [{'wave': 'sine'}, {'wave': 'triangle', 'level': 0.25}],
                        'pitch_env': {'semitones': 12, 'decay': 0.025},
                        'amp': {'attack': 0.001, 'decay': 0.09, 'sustain': 0.0, 'release': 0.03}},
                 mix={'level_dbfs': -12, 'highpass': 35, 'lowpass': 2500, 'width': 0.2})
high = song.part('high', 'accent', engine='synth',
                 synth={'oscillators': [{'wave': 'sine'}, {'wave': 'sine', 'octave': 1, 'level': 0.15}],
                        'pitch_env': {'semitones': 2, 'decay': 0.015},
                        'amp': {'attack': 0.001, 'decay': 0.14, 'sustain': 0.0, 'release': 0.05}},
                 mix={'level_dbfs': -24, 'highpass': 200, 'lowpass': 5000, 'reverb_db': -24, 'width': 0.5, 'bus': 'rhythm'})
# rev 5: the tune a synth, an octave lower and further back (quieter, darker, a little more room): the vibraphone and
# the triangle synth were both heard as a cheap keyboard; the reference's tune is synthesized, deeper, in the background.
tune = song.part('tune', 'melody', engine='surge', surge={'preset': 'noisegeek/leads/back_to_tyrell'},
                 mix={'level_dbfs': -24, 'highpass': 100, 'lowpass': 2200, 'reverb_db': -14, 'width': 0.4},
                 performance={'bend_range': 12})
kick = song.part('kick', 'drums', engine='drum_synth', drums=True, kit={'style': '909', 'tune': -3, 'decay': 0.9},
                 mix={'level_dbfs': -8, 'highpass': 30, 'lowpass': 3500, 'width': 0,
                      'eq': [{'type': 'high_shelf', 'hz': 3000, 'db': -7}]})

# ---- pad: five voices in A2-G4, voice-led, common tones held over the changes ---------------------------------
# the register rises and falls: each six changes (30 bars) climb a fifth and come back down
LIFT = [0, 2, 5, 7, 5, 2]
pv = []
for k, (_, sym) in enumerate(CHANGES):
    lo = 45 + LIFT[k % 6]
    pv.append(voice_lead([sym], voices=5, low=lo, high=lo + 22)[0] if not pv else
              voice_lead([CHANGES[k - 1][1], sym], voices=5, low=lo, high=lo + 22)[1])
open_ = {}
for (b0, sym), v in zip(CHANGES, pv):
    for p in [p for p in open_ if p not in v]:
        s0, ve = open_.pop(p)
        pad.note(s0, 1, p, (b0 - s0) * 4, velocity=ve)
    for p in v:
        open_.setdefault(p, (b0, 48 + R['pad'].randint(-3, 3)))
for p, (s0, ve) in open_.items():
    pad.note(s0, 1, p, (BARS + 1 - s0) * 4, velocity=ve)

# ---- bass: held roots in the beehive (E2-D#3), struck on beat 1, now and then again on beat 3 -------------------
for b0, sym in CHANGES:
    if not 31 <= b0 <= 75:
        continue
    root = 40 + (parse(sym)['root'] - 4) % 12  # E2-D#3: an octave up (AURA's sub ceiling, rev 2)
    for b in range(b0, end_of(b0)):
        if R['bass'].random() < 0.3:
            bass.note(b, 1, root, 1.9, velocity=70)
            bass.note(b, 3, root, 1.9, velocity=58)
        else:
            bass.note(b, 1, root, 3.9, velocity=70 + R['bass'].randint(-4, 4))

# ---- kick: punchy, on beat 1 and its 'and', busier in the beehive ---------
for b in range(1, BARS + 1):
    sec = SEC[b]
    kick.note(b, 1, 36, 0.5, velocity=104 + R['beat'].randint(-5, 5))
    if sec == 'garland' and b >= 88 and R['beat'].random() < 0.5:
        continue
    kick.note(b, 1.5, 36, 0.4, velocity=88 + R['beat'].randint(-8, 6))
    if sec == 'beehive':
        for x, prob, v in ((3, 0.35, 82), (3.5, 0.3, 76), (2.5, 0.15, 70)):
            if R['beat'].random() < prob:
                kick.note(b, x, 36, 0.4, velocity=v + R['beat'].randint(-6, 6))

# ---- pings: the floorboards.  A two-bar cell of sixteenths drawn once per eight bars and varied by a step or two
# each time it comes round, so the ear half-follows it; never on the kick's own steps; pushed or pulled by up to
# 8 ms.  Pitches from the chord's root and fifth, low. ----------------------------------------------------------
WEIGHT = [0, 0.3, 0, 0.35, 0.25, 0.35, 0.2, 0.4, 0.25, 0.3, 0.45, 0.5, 0.35, 0.25, 0.55, 0.45]
DENS = {'escalator': 0.75, 'beehive': 0.9, 'garland': 0.7}
cell = None
for b in range(1, BARS + 1):
    sec = SEC[b]
    if (b - 1) % 8 == 0:
        cell = [[s for s in range(16) if R['ping'].random() < WEIGHT[s] * DENS[sec]] for _ in range(2)]
    steps = set(cell[(b - 1) % 2])
    if R['ping'].random() < 0.5:  # vary by a step: one out, or one in
        if steps and R['ping'].random() < 0.5:
            steps.discard(R['ping'].choice(sorted(steps)))
        else:
            steps.add(R['ping'].choice([s for s in range(16) if WEIGHT[s] > 0]))
    if b > 84:
        steps = {s for s in steps if R['ping'].random() > (b - 84) * 0.1}
    sym = chord_at(b)
    root = parse(sym)['root']
    low = [28 + (root - 4) % 12, 28 + (root + 7 - 4) % 12, 40 + (root - 4) % 12]
    for s in sorted(steps):
        p = low[(s * 7 + b) % 5 % 3] if R['ping'].random() < 0.7 else R['ping'].choice(low)
        vel = 60 + (14 if s in (11, 14) else 0) + R['ping'].randint(-8, 8)
        ping.note(b, 1 + s * 0.25, p, 0.2, velocity=vel, timing_ms=R['ping'].randint(-8, 8))
    if sec == 'beehive' and b % 2 == 0:
        for s in (6, 13):
            if R['high'].random() < 0.35:
                hp = R['high'].choice(sorted(p for p in range(64, 72) if p % 12 in tones(sym)))
                high.note(b, 1 + s * 0.25, hp, 0.3, velocity=56 + R['high'].randint(-8, 8))

# ---- tune: sentences of four bars, three of them sung and one of breath; each sentence ends on its odd word, a
# note that falls away (a fourth or an octave) or a high blip a seventh up.  Chord tones on the strong beats, steps
# between; the escalator gives two sentences in eight bars, the beehive one in four, the garland lets it go. ----
RH = [[1, 1, 0.5, 0.5, 1], [1.5, 0.5, 1, 1], [0.5, 0.5, 1, 2], [2, 1, 1], [1, 0.5, 0.5, 2]]
bends = [[0, 0]]
SCALE_T = [52, 54, 55, 57, 59, 60, 62, 64, 66, 67]  # E3-G4, E minor with its F#
cur = 59
for b0 in range(5, BARS - 3, 4):
    sec = SEC[b0]
    if sec == 'escalator' and (b0 - 5) % 8 == 4:
        continue
    if sec == 'garland' and b0 > 80:
        continue
    pos = 0.0
    notes = []
    for bar in range(3):
        rh = R['high'].choice(RH)
        x = 0.0
        for d in rh:
            if x >= 4:
                break
            bb = b0 + bar
            tc = tones(chord_at(bb))
            free = [p for p in SCALE_T if not any((p - t) % 12 in (1, 11) for t in tc)]  # nothing a semitone from the pad
            ct = sorted(p for p in free if p % 12 in tc) or free
            if x in (0, 2):
                cur = min(ct, key=lambda p: abs(p - cur) + R['high'].random() * 3)
            else:
                i = free.index(min(free, key=lambda p: abs(p - cur)))
                cur = free[max(0, min(len(free) - 1, i + R['high'].choice([-1, 1, 1, -2])))]
            if R['high'].random() < 0.15 and x > 0:
                x += d
                continue
            notes.append((bb, 1 + x, cur, min(d, 4 - x) * 0.9))
            x += d
    for bb, xx, p, d in notes:
        tune.note(bb, xx, p, round(d, 3), velocity=58 + (6 if xx == 1 else 0) + R['high'].randint(-5, 5))
    # the odd word: on beat 1 of the fourth bar
    bb = b0 + 3
    t0 = (bb - 1) * 4
    tc = tones(chord_at(bb))
    if any((cur - t) % 12 in (1, 11) for t in tc):  # the chord changed under the odd word: take its nearest safe tone
        cur = min((p for p in SCALE_T if not any((p - t) % 12 in (1, 11) for t in tc)), key=lambda p: abs(p - cur))
    if R['high'].random() < 0.6:
        tune.note(bb, 1, cur, 1.4, velocity=60)
        bends += [[t0 + 0.6, 0], [t0 + 1.3, R['high'].choice([-5, -12])], [t0 + 1.45, 0]]
    else:
        tc = tones(chord_at(bb))
        tune.note(bb, 1.5, max(p for p in SCALE_T if p % 12 in tc and not any((p - t) % 12 in (1, 11) for t in tc)), 0.3, velocity=52)
song.project['tracks'][[t['id'] for t in song.project['tracks']].index('tune')]['performance']['bend'] = bends

# ---- the project's other fields ------------------------------------------------------------------------------------
song.project['style'] = {'primary': 'electronic/ambient'}
song.project['loop'] = {'start_bar': 0, 'layers': {'pad': ['pad', 'bass', 'tune'], 'pings': ['ping', 'high'], 'beat': ['kick']}}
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
        {'level': 'harmony', 'what': 'lukewarm: E minor ninths and major sevenths, neither bright nor dark; crayon: a few plain colours, one every five bars', 'where': 'throughout'},
        {'level': 'rhythm', 'what': 'floorboard and sprinkle: low pings on sixteenths in a two-bar cell that changes by a step each time round (the sushi belt: the same dishes back in new places); hurdle: the kick\'s steps are left free of pings', 'where': 'pings, kick'},
        {'level': 'melody', 'what': 'bob: each four-bar sentence of the tune ends on a note that falls away, or a blip', 'where': 'tune'},
        {'level': 'sounds', 'what': 'beehive: the pad going in and out of a box (its low-pass opening and closing every 18 s); escalator: its register climbing a fifth and back each minute; tinsel: the few high pings', 'where': 'pad, high'},
        {'level': 'form', 'what': 'escalator, beehive, garland: kick and pings over the pad, then the bass and busier kicks, then back, which is the reference\'s shape with a way back to the start for the loop', 'where': 'sections'},
    ],
}
song.project['plan'] = {
    'identity': 'A punchy, dark 120 BPM focus beat: a kick pair each bar, low pings tumbling round it, a pad that breathes in and out of a box, a quiet synth tune in sentences.',
    'high_point': {'section': 'beehive', 'means': 'the low bass under the pad, kicks on beats three and four, the high pings: the fullest it gets'},
    'sections': [
        {'section': 'escalator', 'sounds': ['pad', 'kick', 'ping', 'tune'], 'leads': 'ping'},
        {'section': 'beehive', 'sounds': ['pad', 'bass', 'kick', 'ping', 'high', 'tune'], 'leads': 'ping', 'differs': 'the bass enters, the kicks busier, high pings'},
        {'section': 'garland', 'sounds': ['pad', 'kick', 'ping', 'tune'], 'leads': 'ping', 'differs': 'the bass leaves, the pings thin out into bar 1'},
    ],
}
song.project['decisions'] = [
    'rev 2 against the second reference (beats.mp3, owner unknown, not Endel): the owner heard rev 1 as nothing like the first reference and supplied this one; rebuilt in five listening rounds with the owner.',
    'treatment pad: high-pass 70 Hz, a low-pass sweep from 0.6 to 4.8 kHz every 18 s (the owner: in and out of a box, gently), a high shelf +6 dB from 1.5 kHz so the opening is heard, slight tape wow (6 cents at 0.2 Hz) for its colour to move, ducked 3 dB by the kick, reverb send -22 dB, width 0.4: the owner found it too spacey, then too monotonous.',
    'treatment bass: sine and triangle, low-pass 400 Hz, centred; an octave up (E2-D#3) and the piece high-passed (pad 60, pings 60, kick 90 Hz in the manifest) after AURA measured 43% of its energy below 60 Hz against a 15% ceiling (the reference has 12%).',
    'treatment ping: dry, high-pass 35 Hz, low-pass 2.5 kHz, width 0.2: a sine struck an octave high that falls in 25 ms and is gone in a tenth of a second, the reference\'s pinging.',
    'treatment high: soft sine blips, reverb send -24 dB, on the rhythm bus with the pings.',
    'treatment tune: Surge XT noisegeek/leads/back_to_tyrell, an octave low (E3-G4), -24 dBFS, low-pass 2.2 kHz, reverb send -14 dB: deeper and in the background, as the owner asked; a triangle synth and then a sampled vibraphone were heard as a cheap keyboard.',
    'treatment kick: 909, tuned down 3, high shelf -7 dB from 3 kHz, low-pass 3.5 kHz: punchy without a bright click.',
    'mix target -18 LUFS with true peak <= -1: the soundscape engine sets the final level.',
    'bend:tune: the falls are the odd word at each sentence\'s end, meant to leave the pitch.',
    'outside_chord.melody: steps of E minor pentatonic over the pad, chosen so no tune note sits a semitone from the pad.',
    'low_intervals: the bass under the pad in the beehive is a soft sine under a dark pad: the weight the reference has at 63-250 Hz.',
    'loop_seam.timbre: the pings thin out into bar 90 and come back at bar 1 with the kick, as at every section start.',
    'widespread_lowpass: the reference falls 25 dB from 1 to 4 kHz; a muffled top is the style here.',
]

expression.apply(song.project, {'pad': None, 'bass': None, 'kick': None}, seed=SEED, drift='time')
song.save(Path(__file__).resolve().parent / 'song.json')
