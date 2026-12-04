---
name: audio-mixing-mastering
description: Mixes and masters rendered soundscapes - balances layers, shapes EQ and distance cues, sets reverb, spatial placement (stereo and binaural), loudness and peaks, and keeps long listens comfortable - using the render-and-measure loop. Use when a render report shows failed audibility, loudness, abrupt-change or click checks, when a soundscape sounds muddy, harsh, flat or crowded, or before approving a render for listening tests.
license: MIT
metadata:
  phase: "2"
  owns: "mix, layers[].processing, layers[].level (refinement), layers[].spatial values (refinement)"
---

# Audio mixing and mastering

## Purpose

Turn a correct arrangement into a mix that sounds like one place, heard from one spot, comfortable for an hour. The arranger decides *what plays when*; this skill decides *how it sits*: level, tone, depth, width, loudness.

## Responsibilities

- Balance layers against each other and against the bed (gain staging, ADR-011).
- Shape tone: high/low-pass, EQ, master tilt; enforce the frequency plan.
- Make distance believable: level, high-frequency loss, reverb send and width must agree per layer.
- Set and tune spatial placement for stereo and binaural outputs.
- Hit loudness and true-peak targets; keep loudness range and level-change rates within the use context.
- Fix clicks and artefacts introduced by mixing (edges, limiter, crossfades).
- Record every change and the measurement that motivated it in `provenance.reviews`.

## Required knowledge

**Gain reference (ADR-011).** Continuous layers at 0 dB = -20 dBFS RMS; events at 0 dB = 0 dBFS peak. Prominence of an event over the bed ≈ `event_gain − bed_gain + 20` dB. The master is normalised to `mix.target_integrated_lufs` afterwards, so only relative levels matter in layers.

**Measured, not guessed.** The render report gives, per layer, `event_to_masker_db` (how far an event stands above everything else in 0.5–8 kHz at its onset) and overall loudness, LRA, true peak, 10 s jumps, sustained level-change rate, transient ceiling and click count. Read [references/report-metrics.md](references/report-metrics.md) for what each means and what to change.

**Masking is spectral and temporal.** A drip at +3 dB over a drip wash in the same band disappears; move the wash down, darker or wider before pushing the drip up. Beds should own the low-mids sparsely; foreground detail lives 0.5–6 kHz.

**Distance cues must agree** (environment-designer reference): far = quieter, darker (lowpass 3–6 kHz), wetter (reverb send 0.4–0.7), slightly wider and softer-edged. One disagreeing cue makes a source float.

**Long-listen comfort:** low end and harsh highs fatigue first. Keep sub-100 Hz sparse (it's usually rumble, not information), tilt the master down gently (−0.5 to −1.5 dB/oct for relaxation/sleep), avoid sustained 2–5 kHz build-ups, keep LRA within the use-context limit.

**Reverb brightness.** Reverberant energy above ~8–14 kHz is absorbed in real spaces; the synthetic IR is low-passed by `absorption`. If a space sounds splashy, raise absorption before touching layers.

**Endless vs fixed.** An endless version of a piece usually needs its own balance: fixed pieces can lean on a dense opening or closing phase to mask swells; endless ones sit at baseline most of the time (woodland-endless: drip wash +2 dB).

**Stereo vs binaural.** Binaural (HRTF) changes tone and level by direction: in the woodland test, gusts dropped ~2 dB in audibility and level-change rate rose. Tune per output, and don't assume a stereo-approved mix passes binaurally.

## Inputs and outputs

**Input:** a manifest (approved arrangement), its render and report (`python -m soundscape render <m> -o out.wav --report r.json [--binaural]`).

**Output:** an updated manifest (`mix`, `processing`, refined `level`/`spatial` values) with a review note citing before/after numbers; a final render + report where every non-provisional check passes.

## Workflow

1. **Render 60–120 s** with `--report`. Fix structural issues first (missing layers, clicks).
2. **Audibility:** for each foreground event layer, `event_to_masker_db` ≥ +6 dB (accents ≥ 0, swells like gusts ≥ −4). Lower or darken maskers before raising events.
3. **Tone:** check octave balance (the report's spectrum or a quick Welch plot). Bring low end down until 63 Hz sits clearly under 250 Hz–1 kHz; tame anything above the real sounds' range.
4. **Depth:** walk the layers from near to far; check gain, lowpass and reverb send rise/fall together.
5. **Dynamics:** fix `no-abrupt-level`/`level-change-rate` failures by finding the cause (usually a dense event burst or a fast swell), not by compressing the whole mix.
6. **Master:** loudness target and peak ceiling are automatic; verify `true-peak` and `loudness-range`.
7. **Render the full length**, both outputs if binaural matters; re-check everything.
8. **Write the review note** with numbers (e.g. "drips +3 → +8.9 dB over masker after −3 dB on wash").

## Tools and dependencies

- `python -m soundscape render ... --report` (stereo or `--binaural`); `python -m soundscape timeline` to see what happens when.
- Engine DSP (ADR-008): Butterworth filters, RBJ EQ, synthetic room IR from the environment, equal-power pan + ITD (stereo), Brown–Duda HRTF model (binaural), lookahead true-peak limiter, BS.1770 loudness.
- Human listening for final judgement (Phase 4 A/B workflow).

## Quality gates

- [ ] All non-provisional checks pass; provisional failures explained in the review note.
- [ ] Every foreground layer meets its audibility target; nothing unintended dominates.
- [ ] Distance cues consistent per layer.
- [ ] No clicks; true peak ≤ target; LRA within limit.
- [ ] Checked in each output format that will ship.
- [ ] Every change has a measurement behind it in `provenance.reviews`.

## Examples

Woodland rev 2 → rev 4 (see its review notes):

| Problem (measured) | Change | Result |
|---|---|---|
| Drips +3 dB over masker | drips +4 dB, wash −3 dB | +8.9 dB |
| Equal energy per octave down to 63 Hz (rumble) | procedural bed highpass 120 Hz, bed −2 dB | 63 Hz ~15 dB under the mids |
| 10 s jumps > 3 LU at gusts | traced to dense gust-triggered drip showers; showers 4–12 → 3–7 drips, decaying | 2.5 LU |
| Gust onsets rising 4–6 LU/s | slower dB-shaped attack; gusts set under the scene | 4.3 LU/s (provisional limit 3; needs ears) |

## Evaluation criteria

1. **Checks:** pass rate of non-provisional checks on first full render after mixing.
2. **Listening:** spatial realism and listening comfort scores meet manifest targets (Phase 4).
3. **Stability:** a mix tuned on one seed passes on 3 other seeds (no seed-specific luck).
4. **Economy:** fewer processing moves per layer for the same scores.

## Delegation guidance

- An event is inaudible because there are too many things at once → **composition-arranger** (density/timing), not more gain.
- A layer sounds fake at any level → **procedural-audio-designer** / **field-recording-curator** / **generative-audio-designer**, depending on its source.
- The space itself is wrong (forest sounds like a hall) → **environment-designer** (acoustic_space values).
- Thresholds themselves look wrong after listening → **soundscape-director** (it owns `quality`).
