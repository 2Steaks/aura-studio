# Use-context defaults

Starting points for the brief and quality sections. Override per scene; write down why.
Loudness values are **provisional** until benchmarked against reference recordings and competitor output in S09/S10.

These are craft defaults. The evidence behind (or against) each context's choices is in its research skill, graded A-D: focus-research (focus and ADHD), sleep-research, relaxation-research, meditation-research (ADR-030). Background and immersion have no research skill: they are about listening pleasure, judged by listening tests.

| | sleep | relaxation | meditation | focus | ADHD | background | immersion |
|---|---|---|---|---|---|---|---|
| Target integrated LUFS | -26 | -24 | -25 | -22 | -22 | -24 | -20 |
| Max true peak dBTP | -2 | -1 | -1.5 | -1 | -1 | -1 | -1 |
| Max LRA (LU) | 4 | 8 | 5 | 7 | 7 | 6 | 12 |
| Transient ceiling (momentary minus short-term, LU) | 6 | 8 | 6 | 8 | 10 | 8 | 12 |
| Total events / min (all intermittent layers, guide) | ≤ 12 | ≤ 25 | ≤ 10 | ≤ 25 | ≤ 40 | ≤ 20 | ≤ 40 |
| Animal vocalisations | very rare, far | sparse, far–mid | rare | rare, far | rare, far | sparse | as the scene needs |
| Accents / min (max) | 0.1 | 0.4 | 0.2 | 0.3 | 0.5 | 0.3 | 1 |
| Evolution speed | imperceptible (ramps ≥ 3 min) | slow (ramps 1–2 min) | slow | steady, little change | steady, little change | slow | can be dramatic |
| Spectral intent | dark (tilt ≤ -1 dB/oct, lowpass ~12 kHz) | neutral–warm | warm | neutral | neutral | neutral–warm | full-band |
| Duration mode | endless | either | endless | endless | endless | endless | fixed or endless |
| Priority dimension | listening_comfort | listening_comfort | coherence | temporal_realism (no surprises) | listening_comfort (the listener's own report) | listening_comfort | fidelity, spatial_realism |

## Why these differ

- **Sleep:** the brain keeps monitoring for change. Sudden transients and recognisable "signals" (a call, a crack) cause micro-arousals (sleep-research, A). Keep everything continuous-ish, quiet and dark; accents almost absent. A loud broadband noise bed is not a safe default: continuous pink noise cut REM sleep in a 2026 lab study (sleep-research, D/harm signal); prefer quiet, and a fade or timer.
- **Focus:** predictable pace, unpredictable detail. Regular enough not to draw attention; never metronomic (the brain locks onto periodicity, then notices breaks). Craft, partly at odds with the evidence: varied, distinct detail is a changing-state sound, which costs reading and memory work (focus-research, A); keep such detail optional, on its own layer.
- **ADHD:** more stimulation, never speech. A steady broadband or noise-like bed is the evidence-backed default for ADHD and a small cost for others (focus-research, B), so ADHD is its own context, not focus. Busier detail and a beat are allowed (higher event and transient ceilings, craft, from the owner's own listening: the Deep Pings rounds) but go on their own layers so they can be turned down for reading and memory work (changing-state, A). The listener's report decides.
- **Immersion:** the listener is paying attention. Realism and detail matter most; events can be frequent and spatially active.

## Turning adjectives into checks

| Brief says | Check |
|---|---|
| "no sudden sounds" | `max_momentary_minus_short_term_lu` ≤ context ceiling |
| "no abrupt volume changes" | `max_short_term_lufs_delta_10s` ≤ 3; plus provisional `max_sustained_level_change_lu_per_s` ≤ 3 (3 s median of momentary loudness, ignores single transients) |
| "not repetitive" | `onset_interval_autocorrelation_peak` < 0.3 per event layer; Phase 4 repetition detector |
| "not too busy" | total events/min within table |
| "quiet" | integrated LUFS at the context target |
| "seamless" (endless) | `short_term_lufs_delta_at_cycle_boundary` ≤ 0.5 |

Metric names are placeholders until S09 defines the analysis tools; keep them stable so S09 can implement against them.
