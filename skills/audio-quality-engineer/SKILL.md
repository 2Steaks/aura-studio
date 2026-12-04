---
name: audio-quality-engineer
description: Measures and protects soundscape audio quality - automated checks on renders and long streams, comparison against a library of real recordings, regression benchmarks, and blind A/B listening tests that calibrate thresholds against human ears. Use when approving or shipping a render, after any engine, model or mix change, when choosing between variants, when a threshold looks wrong, or when listeners report something the numbers missed.
license: MIT
metadata:
  phase: "4"
  owns: "soundscape/render/analysis.py, soundscape/benchmark.py, soundscape/abtest.py, evaluations/"
---

# Audio quality engineer

## Purpose

Audio quality is the product's main differentiator, so it needs evidence, not opinion. This skill keeps three kinds of evidence and knows what each can and can't tell you:

| Evidence | Tells you | Can't tell you |
|---|---|---|
| Automated checks | Technical faults (clicks, peaks, loudness, jumps, loops) and plan-vs-sound gaps (audibility, density) | Whether it sounds real or pleasant |
| Reference comparison | Where a render sits outside what real recordings of that place do | What listeners prefer; references vary a lot |
| Blind listening tests | Realism, preference, comfort | Why; needs the other two to diagnose |

## Responsibilities

- Run and interpret render reports, stream reports and regression benchmarks.
- Maintain the reference library (real recordings per scene; never also used as layer sources).
- Design, build and analyse blind A/B tests; turn results into decisions and threshold changes.
- Keep `quality.checks` metrics implemented, meaningful and calibrated; mark provisional ones.
- Find root causes (which layer, which stage) before handing fixes to the owning skill.

## Required knowledge

**Five dimensions** (manifest `dimension_targets`, 1–5 by listeners): fidelity, coherence, spatial realism, temporal realism, listening comfort. Automated checks map onto them only partly; see [references/checks-and-evidence.md](references/checks-and-evidence.md).

**References span a range.** Two real recordings of "a wood after rain" differed by up to 29 dB per octave band (mic, distance, background). Judge a render against the *range* of several references (`compare_to_references`), never against one.

**Blind and level-matched or worthless.** In A/B tests louder wins and labels bias. The builder loudness-matches each pair to the quieter clip (after peak limiting), hides labels behind random file names, randomises order, and keeps the key off the page.

**Small samples.** With few listeners, report counts and exact binomial p-values; treat p > 0.05 as "no evidence", not "no difference". For "which is real?" trials, 50 % identification means indistinguishable: that is the goal.

**References must be independent.** A reference must never be inside the render it judges. When a liked reference becomes a layer source (fs-277466, ADR-024), tag it `retired-reference` and find a new one before the next real-vs-render test; meanwhile test the render against its own raw take. References get the same intake checks as layer sources: rain reference ref-164875 turned out to be a looped upload.

**Not every repeat is a loop.** Reusing a short recorded phrase minutes later is how real birds behave; a passage recurring within ~2 minutes is the tell. The stream check counts *near* repeats (< 120 s).

**Detectors have blind spots, write them down.** Click detection is unmeasurable when the master is darker than ~9 kHz or the sample rate is low; it ignores transients within 130 ms of planned onsets. Found limits go in the reference file, not in your head.

## Inputs and outputs

**Input:** manifests, renders/streams and their reports, the reference library, A/B results pasted back by listeners.

**Output:** pass/fail with evidence, regression reports, reference findings, A/B result summaries, and concrete notes to the owning skill (layer, metric, before/after, suggested direction). Threshold changes go to the director with data.

## Workflow

**Before a render goes to sign-off** (a person approves; see soundscape-director)
1. `python -m soundscape render <m> -o r.wav --report r.json` (and `--binaural` if it will ship that way). All non-provisional checks pass, or each failure has a named owner and decision.
2. Compare against references: `profile()` + `compare_to_references()` for the scene tag; list findings outside the real range.
3. Endless pieces: `stream --seconds 3600 --report` → loudness, peaks, clicks, cycle-seam excess, near repeats.

**After any engine, model or mix change**
4. `python -m soundscape benchmark`. Regression → find the cause. Intended change → `--update`, and the baseline diff goes into review.

**When a decision needs ears**
5. Write a spec in `evaluations/listening-tests/<id>/spec.json` (trials: `identify` real-vs-render, or `prefer` between variants via `overrides` or an archived manifest; 4–8 trials, ~30 s clips, one question each). Aim render clips at the risky moments: recording joins, the cycle seam, the busiest minute. After a fix, re-run the *same* trials with a new seed so results compare.
6. `python -m soundscape abtest build <spec>`; publish the folder's `index.html` + `clips/` (never `key.json`).
7. Save each listener's pasted JSON to `results/<name>.json`; `python -m soundscape abtest analyse <folder>`. Decode comments against `key.json`: listeners often describe the clip they did *not* pick, and "rain", "static", "hum", "whirring" usually name one recording (find it with per-layer stems and a spectrum).
8. Decide, record the decision with counts in the manifest's review notes, and calibrate any threshold the result contradicts.

## Tools and dependencies

- `soundscape/render/analysis.py`: loudness series, LRA, true peak, click detector, event-to-masker, onset CV, EnvelopeTracker + repetition scan, `profile`, `compare_to_references`.
- `python -m soundscape benchmark [--update]` (`evaluations/quality-benchmarks/`).
- `python -m soundscape abtest build|analyse` (`evaluations/listening-tests/`).
- Reference library: `evaluations/reference-library/catalogue.json` (add with `freesound.fetch_reference` or `catalogue add --catalogue ...`). Credits in `CREDITS.md`.
- ffmpeg for listening-test MP3s.

## Quality gates

- [ ] Every shipped manifest: render report with no unexplained failures; endless ones also a 1-hour stream report.
- [ ] Benchmarks green, or baseline updates reviewed with a reason.
- [ ] Each scene has ≥ 2 independent reference recordings (not used in any of its layers, not looped uploads) before reference findings are acted on.
- [ ] Any provisional threshold is labelled provisional until an A/B test or reference data supports it.
- [ ] Listening-test pages never contain labels or the key; pairs are level-matched within 0.1 LU.

## Examples

**Reference finding acted on:** all three scenes' renders sat 30–36 dB below every real recording above 12 kHz ("no air"). That's not a bug a check would catch; it went into listening test ab-001 as an `air` trial instead of being "fixed" blind.

**Root cause, not symptom:** the 1-hour stream flagged 4 clicks. Per-layer stems showed none; dry sum none; the reverb was the cause (full-band IR tail made soft transients bright). Fix: absorption-dependent IR low-pass. A blanket de-clicker would have hidden it.

**Check that measured the wrong thing:** "no jumps > 3 LU between 10 s windows" failed on every audible gust. Kept (it's the director's call), with a provisional rate-of-change check added and the conflict put to listeners (ab-001 `gust-level`).

## Evaluation criteria

1. **Escapes:** problems listeners report that no check or reference finding predicted (should fall over time).
2. **False alarms:** failures that turned out fine on listening (prune or recalibrate).
3. **Decision speed:** time from open question to an A/B-backed decision.
4. **Trend:** identification rate in real-vs-render trials moving toward 50 %.

## Delegation guidance

- Fix belongs to a layer's sound → **procedural-audio-designer**, **field-recording-curator**, **generative-audio-designer**.
- Fix is balance/tone/space/loudness → **audio-mixing-mastering**.
- Fix is timing/density/evolution → **composition-arranger**.
- Engine behaviour (seams, determinism, scheduling) → **generative-audio-engineer**.
- Thresholds or targets should change → **soundscape-director** (owns `quality`), with the evidence.
- Learning one listener's taste (not general quality) → **soundscape-preference-learner** (Phase 5).
