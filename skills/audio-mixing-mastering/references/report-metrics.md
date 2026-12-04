# Render report metrics

`python -m soundscape render <manifest> -o out.wav --report report.json` writes `render` (what rendered, how, what was skipped) and `analysis` (metrics, per-layer data, checks).

## Whole-mix metrics

| Metric | What it measures | Typical fix when failing |
|---|---|---|
| `integrated_lufs`, `integrated_lufs_abs_error` | BS.1770 programme loudness vs target | Automatic; if off, the limiter is working hard: look at true peak |
| `true_peak_dbtp` | 4x-oversampled peak | Reduce the loudest near events; check limiter isn't fighting a single layer |
| `loudness_range_lu` | EBU 3342 LRA from 3 s short-term loudness | Reduce evolution ranges or swell levels |
| `max_short_term_lufs_delta_10s` | Biggest jump between adjacent 10 s windows (fades excluded) | Find what starts/stops at that moment (bursts, swells, phase changes) |
| `max_sustained_level_change_lu_per_s` | Fastest change of the 3 s median of momentary loudness (ignores single transients) | Slower attacks; thinner bursts; lower swell levels. Threshold provisional |
| `max_momentary_minus_short_term_lu` | Biggest transient above the surrounding level | Lower/darken the loudest near events (sleep: ≤ 6 LU) |
| `click_count`, `click_times_s` | Spectrally flat high-band bursts not at planned onsets (incl. early reflections) | Soft onsets in models, segment edge fades, limiter smoothing |
| `short_term_lufs_delta_at_cycle_boundary` | Endless pieces: start vs end level | Final phase must ramp back to start values |
| `bird_active_fraction` | Share of time any rendered biophony layer is sounding | Rates/durations of animal layers (arranger) |

## Per-layer metrics (`analysis.layers`)

| Metric | Meaning | Targets |
|---|---|---|
| `events` | Events planned for the layer | Compare with rate x duration |
| `onset_interval_cv` | Coefficient of variation of inter-onset intervals | ~0 periodic, ~1 random, > 1 clustered. Natural intermittent sounds: ≥ 0.5 (jittered-periodic single-source drips are the exception) |
| `onset_interval_autocorrelation_peak` | Dependence between successive intervals | Informational; noisy with few events |
| `event_to_masker_db` | Event energy vs everything else, 0.5–8 kHz, 30 ms at onset (or whole event if ≥ 0.5 s) | Foreground ≥ +6; accents ≥ 0; swells ≥ −4 |

Checks in `quality.checks` can reference any metric; add `layer` for per-layer ones.
