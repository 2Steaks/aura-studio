# Checks, evidence and known limits

## What each check is evidence for

| Metric (check) | Dimension | Measured on | Status |
|---|---|---|---|
| `integrated_lufs_abs_error` | comfort | render, stream | solid |
| `true_peak_dbtp` | technical | render, stream | solid |
| `click_count` | technical / fidelity | render, stream | solid ≥ 44.1 kHz with master ≥ ~12 kHz; misses clicks inside 130 ms after planned onsets |
| `max_short_term_lufs_delta_10s` | comfort | render, stream | solid measure, but penalises any audible swell; threshold under A/B review (ab-001 `gust-level`) |
| `max_sustained_level_change_lu_per_s` | comfort | render | **provisional** threshold (3 LU/s) |
| `max_momentary_minus_short_term_lu` | comfort (sleep) | render | solid measure, thresholds from use-context table |
| `onset_interval_cv` (per layer) | temporal realism | render | solid; needs ≥ 8 events |
| `event_to_masker_db` (per layer) | coherence / audibility | render (stems) | solid measure; targets (+6 foreground, −4 swells/distant birds) are judgement |
| `bird_active_fraction` | coherence | render | plan-based (counts rendered biophony events) |
| `cycle_seam_excess_lu` | temporal realism | stream | relative to ordinary 30 s boundaries; needs ≥ 5 boundaries |
| `near_repeat_count` | temporal realism | stream | catches reuse < 120 s; distant reuse reported as info |
| `loudness-range` (LRA) | comfort / temporal | render | solid; compare also with references |

## Reference comparison features

`profile()` → spectral balance per octave relative to 1 kHz, onset rate, envelope modulation (swell 0.1–1 Hz, burst 1–4 Hz, grain 4–16 Hz), stereo correlation (low/mid/high), LRA.
`compare_to_references()` flags features outside [min, max] of the references ± margin (3 dB balance, 0.5 dB modulation, 0.15 correlation, 0.5 octave onset rate, 1.5 LU LRA).

Known reference caveats: Freesound previews are lossy (some cut highs ~16 kHz); field recordings include mic self-noise and distant traffic that renders deliberately leave out. Treat low-end and top-octave findings with that in mind, but a 30 dB gap is not explained by it.

## A/B test design rules

- One question per trial; ≤ 8 trials; ~30 s clips from the same moment of the piece.
- `identify` only with a real recording on one side; `prefer` for variants.
- Variants differ in one thing (an `overrides` set for one decision).
- Headphone trials flagged on the page.
- Record decisions with counts and p-values in the manifest's review notes.

## Calibration log

| Date | Threshold | Evidence | Change |
|---|---|---|---|
| 2026-12-01 | cycle seam 0.5 LU absolute | 1-hour stream: ordinary 3 s boundaries vary up to 2.8 LU | made relative (`cycle_seam_excess_lu`) |
| 2026-12-01 | repetition max similarity < 0.8 | real bird phrases reused minutes apart score 0.86 | count near repeats (< 120 s) only |
| 2026-12-01 | click floor | drip grains at −65 dBFS in 12–16 kHz flagged | floor −62 dBFS; −34 dBFS clicks 20/20, −40 dBFS 16/20 |
| 2026-12-01 | all automated checks as a proxy for quality | ab-001 (1 listener, BS): picked the real recording in both real-vs-render trials; renders rated 1/5; "only the birds sound real", rain render "static and a tiny drum", drip wash heard as rain, gusts "not at all calm", birds "close" | renders that passed 9-10 of 11 checks were judged not real. Checks stay as fault detectors only; realism is decided by listening and reference recordings. Next: recordings-first rework |
| 2026-12-03 | recordings-first woodland (rev 7) | ab-002 (BS): render fidelity 5/5 in both real-vs-render trials; 'can't tell' once, render picked as real once; ref-554417 judged unnatural (traffic hum) | recordings-first confirmed; ref-554417 rated 2 (weak reference: keep for range, never for identify trials); added birds removed (rev 8) |
| 2026-12-03 | one-shot loudness | rain on tent: limiter on drip transients left the render 1.5 dB under target | normalise → limit → re-measure, up to 3 passes (now 0.1 dB off) |
| 2026-12-03 | catalogue intake | fs-554674 (21 min) is one 216 s clip looped: envelope NCC 0.82 at 216.3 s, ~0.1 elsewhere | check long uploads for loops; use first pass only |
| 2026-12-03 | bed recordings: none | ab-003 (BS): rain render picked as real once (1/2, fidelity 5); endless woodland identified 2/2: "static" after a switch to fs-676859 (68 % >4 kHz, stereo corr −0.30), "intense hum" from fs-676909/690705 (68–74 % <150 Hz in usable regions) | new `hum` issue (>55 % energy <150 Hz); `catalogue check` warns when a bed uses hum/wind/traffic recordings; whole-file averages can hide hum, so measure usable regions |
| 2026-12-03 | recording-switch crossfade 4 s | ab-003: switches between recordings with different character heard | 10 s; ab-004 tests it |
| 2026-12-03 | machine tones: none | ab-004: "a strange whirring" in fs-326444; spectrum shows a 750 Hz harmonic series (5 of 6 harmonics > 3.5 dB above local spectrum); no other catalogue recording, birds included, shows one | `machine-tone` issue at import (>= 4 of the first 6 harmonics of a 100-2000 Hz fundamental) |
| 2026-12-03 | near repeats == 0 (endless woodland) | fs-236954 raw recording has a near repeat (bird song 40 s apart, score > 0.8) | allow 1 per 30 min for this piece; engine-made repeats still fail |
| 2026-12-03 | calm-base direction (rev 9) | ab-005 (BS): rev 9 fooled 2 of 4 + 1 unsure, but preferred rev 8 for an hour ("too busy and noisy"; insect buzz in fs-623011, loud bird in fs-236954); called the real fs-277466 "nice and gentle with the occasional droplet" | fs-277466 becomes the bed (ADR-024); a recording's own events (insects, close birds) count against it as a bed even when its noise profile is clean |
| 2026-12-03 | machine tone: whole-file average only | ab-006 (BS): "slight whirring noise intermittent" in rev 10; drip stem showed a 562 Hz series; fs-583979 holds 600 Hz for 40 s (200-240 s), invisible in its whole-file average | `steady_tone_runs`: same harmonic fundamental (±3 %) in >= 3 consecutive 20 s windows flags `machine-tone`; flags only fs-583979 and fs-326444 in the catalogue (no bird recordings) |
| 2026-12-03 | sequential joins | ab-006: render identified vs its own raw take across a join (fidelity 3); the 10 s blend overlapped two different moments | sequential slices advance 60 s and overlap on identical audio; one gain per take; amplitude-complementary fades: joins are sample-exact (test) |
| 2026-12-03 | fade shape | flagged "click" at a crossfade end | equal-power fades now eased (zero slope at both ends); the flag stayed put, so it was a natural drop within 0.1 s of a join, not the fade |
