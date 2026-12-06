"""The composition script of this piece.  It writes song.json beside it: python compose.py

Cedar Mill Morning: a 60-bar drumless chord bed at 60 BPM (exactly 240 s) that loops from bar 1, the music layer of
the soundscape warm-chords-birdsong-endless (a close soundalike of a supplied reference: its pace and warmth, none
of its chords or notes).  Bars and beats count from 1; a beat is a quarter note."""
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

TITLE = 'Cedar Mill Morning'
SEED = blocks.seed(TITLE)
R = {p: random.Random(f'{SEED}-{p}') for p in ('pad', 'organ', 'marble')}

song = Song(TITLE, bars=60, tempo=60.0, meter=(4, 4), tail_seconds=6, config=Path.home() / '.music-skill/local-config.studio.json')

SECTIONS = [
    ('still', 16, 'the millpond: pad over a held D (the dam), marble notes rare'),
    ('gush', 16, 'the water over the dam: the organ joins under the pad, the bass moves, a little fuller'),
    ('wheat', 16, 'the field turned over (cartwheel): the flat side, B-flat and G minor, organ out, the marble more often'),
    ('return', 12, 'back to the pond: pad, bass and a soft organ, leading into bar 1'),
]
for ident, bars, intent in SECTIONS:
    song.section(ident, bars, intent=intent)

# One chord a bar (about every 4 s, the reference's pace); each four-bar phrase (the ruler) ends open, on a sus or a
# chord away from home (the shrug).
PLAN = {
    'still': ['Dmaj9', 'Gmaj9', 'Dmaj9', 'Asus4', 'Bm11', 'Gmaj7#11', 'Em9', 'A7sus4',
              'Dadd9', 'F#m7', 'Gmaj9', 'Asus4', 'Bm9', 'Em9', 'Gmaj9', 'A13sus4'],
    'gush': ['Gmaj9', 'A6', 'F#m7', 'Bm9', 'Em9', 'F#m11', 'Gmaj7', 'A7sus4',
             'Bm9', 'Gmaj9', 'Dmaj9', 'Asus4', 'Gmaj7#11', 'Em9', 'F#m7', 'A13sus4'],
    'wheat': ['Dmaj9', 'Bbmaj7', 'Gm6', 'Dmaj9', 'Bbmaj9', 'Fmaj7', 'Gm9', 'A7sus4',
              'Dadd9', 'Bm11', 'Bbmaj7#11', 'Asus4', 'Gmaj9', 'Gm6', 'Dmaj9', 'A13sus4'],
    'return': ['Gmaj9', 'A6', 'Dmaj9', 'Bm9', 'Em9', 'Gmaj9', 'F#m7', 'Asus4',
               'Gmaj7#11', 'Em9', 'Gmaj9', 'A13sus4'],
}
CHANGES = []  # (bar, symbol, section)
bar = 1
for ident, bars, _ in SECTIONS:
    assert len(PLAN[ident]) == bars, ident
    for sym in PLAN[ident]:
        song.harmony(bar, 1, sym)
        CHANGES.append((bar, sym, ident))
        bar += 1


def pcs(sym):
    c = parse(sym)
    return [(c['root'] + i) % 12 for i in QUALITIES[c['quality']]]


def bass_pitch(pc):
    return 40 + (pc - 4) % 12  # E2..D#3, 82-156 Hz: the reference's weight is its 125 Hz band, not the sub


pad = song.part('pad', 'pad', engine='surge', surge={'preset': 'factory/pads/mks_70_warm_pad'},
                mix={'level_dbfs': -18, 'highpass': 90, 'lowpass': 10000, 'reverb_db': -14, 'width': 0.6,
                     'eq': [{'type': 'low_shelf', 'hz': 200, 'db': 7}],
                     'surge_fx': [{'type': 'chorus', 'params': {'modulation_rate': 0.25, 'output_mix': 30}}]})
haze = song.part('haze', 'pad', engine='surge', surge={'preset': 'factory/pads/distant'},
                 mix={'level_dbfs': -28, 'highpass': 1500, 'lowpass': 11000, 'reverb_db': -12, 'width': 1})
organ = song.part('organ', 'harmony', engine='surge', surge={'preset': 'factory/keys/organ_1'},
                  mix={'level_dbfs': -24, 'highpass': 80, 'lowpass': 4000, 'reverb_db': -16, 'width': 0.5})
bass = song.part('bass', 'bass', engine='surge', surge={'preset': 'factory/basses/mellow'},
                 mix={'level_dbfs': -15, 'highpass': 40, 'lowpass': 700, 'width': 0})
marble = song.part('marble', 'melody', 'vcsl_world 0:92',
                   mix={'level_dbfs': -26, 'reverb_db': -10})

# ---- bass: the dam holds D under the first eight bars, then roots, long and soft ----------------------------------
for b0, sym, sec in CHANGES:
    if b0 <= 8:
        if b0 % 2:  # the dam: D struck again every two bars, as the Mellow patch fades on a long note
            bass.note(b0, 1, bass_pitch(2), 7.9, velocity=54)
        continue
    r = bass_pitch(parse(sym)['root'])
    if sec == 'gush' and b0 % 2 == 0:  # the water moving: the root, then the fifth below on beat 3
        bass.note(b0, 1, r, 2, velocity=54)
        bass.note(b0, 3, r - 5 if r - 5 >= 38 else r + 7, 1.75, velocity=48)
    else:
        bass.note(b0, 1, r, 3.9, velocity=52 if sec != 'wheat' else 48)

# ---- pad: four voices, voice-led through the whole loop, each chord held into the next ----------------------------
pv = voice_lead([s for _, s, _ in CHANGES], voices=4, low=53, high=79)
VEL = {'still': 50, 'gush': 60, 'wheat': 52, 'return': 50}


def held(part, bars, voicings, vel, overlap=0.25):
    """Each voicing from its bar's downbeat; a pitch the next chord keeps is held over the change, not struck again."""
    open_ = {}  # pitch -> (start bar, velocity)
    for k, (b0, v) in enumerate(zip(bars, voicings)):
        for p in [p for p in open_ if p not in v]:
            s0, ve = open_.pop(p)
            part.note(s0, 1, p, (b0 - s0) * 4 + (overlap if b0 < 60 else 0), velocity=ve)
        for p in v:
            open_.setdefault(p, (b0, vel(b0)))
    end = bars[-1] + 1
    for p, (s0, ve) in open_.items():
        part.note(s0, 1, p, (end - s0) * 4, velocity=ve)


SEC = {b0: sec for b0, _, sec in CHANGES}
held(pad, [b0 for b0, _, _ in CHANGES], pv, lambda b: (VEL[SEC[b]] + (3 if b <= 8 else 0) if b < 57 else 44) + R['pad'].randint(-3, 3))
# the haze: the pad's upper two voices on a brighter, wider pad, high-passed, for the reference's 2-4 kHz glow
held(haze, [b0 for b0, _, _ in CHANGES], [sorted(v)[-2:] for v in pv], lambda b: VEL[SEC[b]] - 4 + R['pad'].randint(-3, 3))

# ---- organ: the cedar under the pad, three low voices, in gush and softly in the return ---------------------------
org = [(b0, s, sec) for b0, s, sec in CHANGES if sec == 'gush' or (sec == 'return' and b0 <= 56)]
ov = voice_lead([s for _, s, _ in org], voices=3, low=50, high=64, thin=True,
                against=[pv[b0 - 1] for b0, _, _ in org])
for run in ([o for o in org if o[2] == 'gush'], [o for o in org if o[2] == 'return']):
    vs = [ov[org.index(o)] for o in run]
    held(organ, [b0 for b0, _, _ in run], vs, lambda b: (50 if SEC[b] == 'gush' else 42) + R['organ'].randint(-2, 2), overlap=0)

# ---- marble: single glass notes rolling in, a chord tone a semitone from nothing sounding ------------------------
EVERY = {'still': 4, 'gush': 3, 'wheat': 2, 'return': 4}
for (b0, sym, sec), v in zip(CHANGES, pv):
    if (b0 - 1) % EVERY[sec] != (1 if sec != 'wheat' else 0):
        continue
    near = {(q + d) % 12 for q in v for d in (-1, 1)}
    opts = [p for p in range(74, 87) if p % 12 in pcs(sym) and p % 12 not in near]
    if not opts:
        continue
    p = R['marble'].choice(opts)
    beat = R['marble'].choice((1, 2, 3))
    marble.note(b0, beat, p, min(3, 5 - beat), velocity=44 + R['marble'].randint(-4, 4))

# ---- the project's other fields ------------------------------------------------------------------------------------
song.project['style'] = {'primary': 'electronic/ambient'}
song.project['loop'] = {'start_bar': 0}
song.project['mix'] = {'chain': 'bus', 'rules': 2, 'target_lufs': -18, 'mono_below_hz': 250}
song.project['association'] = {
    'source': 'draw', 'seed': 979250628,
    'words': ['marble', 'screwdriver', 'ruler', 'cartwheel', 'switch', 'slimy', 'shrug', 'pickle', 'dam', 'gush', 'wheat', 'cedar'],
    'whole': ('Morning at an old cedar-boarded mill by a dam. Water gushes steadily over stones slimy with moss; beyond '
              'the millpond the wheat is turning gold. On the bench lie a ruler, a screwdriver and a jar of pickles; a '
              'marble rolls along the sill and catches the sun. A child turns a cartwheel on the bank, the miller shrugs '
              'and throws the switch, and the wheel starts to turn, slowly.'),
    'gives': [
        {'level': 'harmony', 'what': 'D major (wheat-gold); the dam as a held D under the first eight bars; the cartwheel turns the third section over to the flat side (B-flat, F, G minor)', 'where': 'bass bars 1-8; wheat'},
        {'level': 'form', 'what': 'ruler: even four-bar phrases, fifteen of them; shrug: each ends open, on a sus chord or away from home', 'where': 'throughout'},
        {'level': 'sounds', 'what': 'cedar: a warm analogue pad and an organ under it; marble: single glass-harp notes, rare and rolling; slimy: a slow chorus on the pad', 'where': 'pad, organ, marble'},
    ],
}
song.project['plan'] = {
    'identity': 'A warm D-major bed, one chord a bar, that breathes in four-bar phrases and turns briefly to the flat side.',
    'high_point': {'section': 'gush', 'means': 'the organ under the pad and the moving bass: the fullest the bed gets, still soft'},
    'sections': [
        {'section': 'still', 'sounds': ['pad', 'haze', 'bass', 'marble'], 'leads': 'pad'},
        {'section': 'gush', 'sounds': ['pad', 'haze', 'organ', 'bass', 'marble'], 'leads': 'pad', 'differs': 'the organ joins and the bass moves'},
        {'section': 'wheat', 'sounds': ['pad', 'haze', 'bass', 'marble'], 'leads': 'pad', 'differs': 'the flat side; organ out; marble notes more often'},
        {'section': 'return', 'sounds': ['pad', 'haze', 'organ', 'bass', 'marble'], 'leads': 'pad', 'differs': 'back home; thins to the pad, bass and marble in its last four bars, leading into bar 1'},
    ],
}
song.project['decisions'] = [
    'treatment pad: high-pass 90 Hz, low-pass 6.5 kHz (the reference has little above 8 kHz; the birds keep the air); Surge chorus at 30 %, slow, for width in the highs (the reference: highs wide, bass near mono); reverb send -14 dB.',
    'treatment organ: high-pass 80 Hz, low-pass 2.2 kHz: body only, the cedar under the pad; reverb send -16 dB.',
    'treatment bass: high-pass 35 Hz, low-pass 700 Hz, dry and centred: mono low end like the reference.',
    'treatment marble: low-pass 7 kHz, reverb send -10 dB so the glass sits back; dry otherwise.',
    'no drums and no melody line: the reference has neither; the marble notes are single chord tones, not a tune.',
    'treatment (r2): the pad brightened (low-pass 10 kHz, high shelf +5 dB from 2.5 kHz) and the marble left unfiltered: r1 had nothing above 2.5 kHz, where the reference keeps its 2 and 4 kHz bands 6-7 dB under 1 kHz; the mix mono below 200 Hz and the bass at width 0, as the reference (low-band L/R 0.91, highs 0.02); pad width 0.8, organ 0.5.',
    'treatment haze (r3): Surge Distant (15 % of its energy above 2 kHz where the warm pad has 0.07 %) on the pad\'s top two voices, high-passed at 900 Hz, full width: r2 measured 2 kHz 8 dB and 4 kHz 18 dB under the reference relative to 1 kHz, and its highs narrower. The pad: low shelf +4 dB at 180 Hz (r2: 125 Hz band 7 dB under the reference), width 0.5; mono below 250 Hz (the reference stays near mono to 400 Hz).',
    'treatment (r4): the bass moved to E2-D#3 and up 2 dB, the haze high-passed at 1.5 kHz and 3 dB down, the pad\'s high shelf removed (the haze carries the highs, wide): r3 had 125 Hz 12 dB and 250 Hz 6 dB under the reference relative to 1 kHz, and its highs narrower (L/R +0.49 over the reference).',
    'treatment (r5): bass up 3 dB, the pad\'s low shelf +7 dB at 200 Hz: r4 still had 125 Hz 7 dB under the reference relative to 1 kHz.',
    'loop seam (r6): the organ leaves after bar 56 and the pad softens in bars 57-60, so the last phrase comes down to the opening\'s level: r5 ran bars 57-60 at -17.6 LUFS into bars 1-8 at -19.2, a 1.7 LU drop the soundscape\'s cycle-seam check caught (0.94, limit 0.5).',
    'loop seam (r7): r6 still ran bars 57-60 at -18.0 into bars 1-8 at -19.1; the pedal D, one 16-beat note on a fading patch, is now struck every two bars, and the pad opens 3 velocity steps higher.',
    'widespread_lowpass: the reference falls 18 dB by 8 kHz and 33 by 16 kHz; organ and bass keep theirs (body only), the pad keeps a 10 kHz roll-off; the birds in the soundscape supply the air.',
    'low_intervals: the reference\'s weight is at 125-250 Hz (+14.6 dB over 1 kHz): the organ sits there by design, soft and dark; raised to C3 and up from r1 to ease the closest.',
    'stiffness:pad: common tones are held over the changes from r2; the rest move together, as a slow-attack pad does.',
    'stiffness:organ: held over common tones from r2; a block bed under the pad by design.',
    'melody_durations:marble: single glass notes, not a line: the reference has no melody to answer and the brief forbids borrowing one.',
    'loop_seam.pitch: A13sus4 into Dmaj9 at the loop point is the V-I the whole loop leans on; C# and E are the D chord\'s third and fifth.',
    'loop_seam.timbre: the organ ends with the return and the loop opens on the pad alone (the still pond), as the piece does each pass.',
    'mix target -18 LUFS with true peak <= -1: the soundscape engine sets the final level.',
]

expression.apply(song.project, {'pad': None, 'haze': None, 'organ': None, 'bass': None}, seed=SEED, drift='time')
song.save(Path(__file__).resolve().parent / 'song.json')
