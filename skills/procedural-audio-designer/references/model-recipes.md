# Model recipes and registry

## Implemented models

| Model | Kind | Technique | Key parameters (units) |
|---|---|---|---|
| `drip.leaf-impact` | event | Band-limited tick + 4 damped inharmonic modes + random splash droplets | `resonance_hz`, `impact_decay_ms`, `drop_size_mm` |
| `drip.resonant-plop` | event | Bubble: rising-pitch damped sine after a soft impact; optional second bubble | `bubble_resonance_hz`, `pitch_glide_ratio`, `decay_ms` |
| `drip.membrane-thud` | event | Low membrane modes + lowpassed impact | `drop_size_mm`, `thud_decay_ms` |
| `wind.canopy-gust` | event | White noise shaped in STFT by a moving spectral peak; dB-shaped swell envelope with turbulence | `gust_attack_s`, `gust_release_s`, `turbulence`, `band_centre_hz` |
| `foliage.rustle` | event | Micro-grains of band-passed noise, density ∝ envelope² (shares the gust envelope) | `grains_per_second_max`, gust envelope params |
| `drip.granular-cloud` | continuous | Grain cloud of short leaf impacts, density on a slow random curve | `grains_per_second`, `grain_pitch_hz`, `rate_modulation_period_s`, `rate_modulation_depth` |
| `water.bubble-stream` | continuous | Minnaert bubble cloud + faint turbulent flow noise | `bubbles_per_second`, `bubble_radius_mm` |
| `rain.membrane-patter` | continuous | Dense membrane thuds with shared resonance | `drops_per_second`, `drop_size_mm`, `membrane_resonance_hz` |
| `sea.swell-rumble` | continuous | Low noise breathing at the swell period | `swell_period_s`, `lowpass_hz` |
| `ambience.pink-noise-bed` | continuous | Tilted pink noise, separate slow motion in low/high bands | `tilt_db_per_octave`, `lowpass_hz`, `highpass_hz`, `slow_modulation_depth_db` |

Range parameters (`grains_per_second: {uniform 15..40}`) are read as bounds for slow modulation in continuous models, and sampled per event in event models.

## Physics cheat-sheet

- **Bubble pitch** (Minnaert): f ≈ 3.26 / r, r in metres. 1 mm → 3.3 kHz, 3 mm → 1.1 kHz, 6 mm → 540 Hz.
- **Bubble damping** (van den Doel): d = 0.13 f + 0.0072 f^1.5 (1/s); τ = 1/d. Slightly longer τ reads better at distance.
- **Rising pitch**: surfacing bubbles rise ~10–20 % over their life.
- **Leaf/membrane modes**: inharmonic ratios (≈ 1, 1.5–1.9, 2.3–3.2, 0.55–0.7); higher modes decay faster.
- **Wind in foliage**: the "shh" sits roughly 0.5–4 kHz and rises in pitch as the gust strengthens; sub-100 Hz rumble is mostly microphone wind, not trees.
- **Drop size → level**: bigger drops are louder and lower; keep the scaling gentle (gain is mostly the arranger's job).

## New-model checklist

1. Function `(p, c: Ctx)`; read params via `param(p, name, c.rng, default)`.
2. Draw all random numbers unconditionally, in a fixed order.
3. `_soft_onset()` on anything that starts abruptly; clamp filters to `0.45 * sr`.
4. Event: `_norm_peak`; continuous: `_norm_rms` (stereo, decorrelated).
5. Register in `EVENT_MODELS` or `CONTINUOUS_MODELS`; tests pick it up automatically.
6. Add a row to the table above.
