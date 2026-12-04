# Timing and variation

## Patterns

| Pattern | Use for | How the renderer reads it |
|---|---|---|
| `poisson` | Independent events: drips, distant surf, gusts, branch drops | Exponential inter-onset times with mean = 60 / rate; `min_gap_s` enforces a refractory period |
| `clustered` | Bouts and sets: birdsong phrases, wave sets, frog choruses | Cluster onsets are Poisson; inside a cluster, `size` events separated by `gap_s` |
| `jittered-periodic` | One physical source repeating: a single dripping branch, a creaking gate in steady wind | Period = 60 / rate, each interval jittered (renderer default ±30%) |

Never use a strict period. The ear locks onto periodicity within a few repetitions.

## Rates from reality

Start from the inventory's `activity` text and real-world observation, then adjust for the use context.

| Source | Realistic starting range |
|---|---|
| Near drips after rain (whole near field) | 6–20 /min, decaying |
| Single overhanging branch drip | 2–6 /min |
| Songbird, one individual, not dawn | 0.5–2 phrases /min in bouts |
| Distant wood pigeon / owl | 0.05–0.3 /min |
| Calm-sea waves on a beach | 5–10 /min, in sets |
| Wind gusts, post-front | 0.3–1 /min |

## Variation budget

| Distinctiveness | Example | min_variants | no_repeat_within | Jitter |
|---|---|---|---|---|
| Generic | drip, patter grain | 12–30 (procedural: unlimited) | 6–15 | pitch ±2–3 st, gain ±3 dB |
| Recognisable | wave break, gust | 8–20 | 4–10 | time-stretch ±8%, lowpass range |
| Distinctive | bird phrase, owl hoot | 4–10 | 3–6 | gain ±2 dB only; **no pitch shift** on animal voices |

Procedural sources get variation by drawing new parameters per event; still set `min_variants` as a floor for the renderer's cache.

## Continuous layers

- `min_unique_material_s`: at least 60 s; for beds ≥ 4 min (5-minute fixed pieces) or ≥ 10 min (endless).
- `crossfade_s`: 4–12 s for recordings (equal-power); 0 for procedural (no loop point).
- `gain_drift_db` + `drift_period_s`: 1–2 dB over 20–180 s breathes life into beds without audible pumping.

## Evolution

- Phase count: 3–4 for 5–10 minutes. Fewer, longer phases for sleep.
- Ramps: sleep ≥ 180 s; relaxation 40–120 s; focus 60 s+ and small; immersion as the story needs.
- Modulate **rates, levels, filters, reverb, width** only. Don't swap sources mid-piece; it reads as an edit.
- Endless: the last phase must ramp everything back to the values at cycle start.
