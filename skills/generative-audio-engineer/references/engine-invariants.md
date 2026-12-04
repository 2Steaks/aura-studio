# Engine invariants

Each invariant has a test. Breaking one is a bug, even if the audio "sounds fine".

| Invariant | How it's achieved | Test |
|---|---|---|
| Same manifest + seed + assets → bit-identical audio | All randomness via `rng_for(seed, *keys)`; no global RNG, no time/thread-dependent order | `test_render_bit_identical` |
| Adding/removing a layer doesn't change other layers | RNG keys include the layer id; no shared streams | `test_adding_a_layer_does_not_change_others` |
| Any window renders alone, equal to one-shot | Pre-roll (reverb + 1 s settle), event lookback, segment-based continuous layers, absolute-time drift | `test_windows_join_exactly` |
| Resume is sample-exact | Player state = position + calibrated gain; windows are stateless | `test_player_resume_is_sample_exact` |
| Cycles share structure, never detail | Cycle index in timeline RNG keys; evolution evaluated at `t mod cycle` | `test_endless_cycles_vary_but_keep_structure` |
| Constraints hold across cycle boundaries | `min_gap_s` checked against previous cycle's raw timeline | `test_min_gap_across_cycle_boundary` |
| Cycles join | Validator warns when a cycle ends away from its start values; seam deltas monitored | `test_endless_seam_validator`, `test_player_long_session_stays_stable` |
| No reused passages | Recording regions avoid recent segments; repetition scan | `test_repetition_scan_separates_reuse_from_randomness` |
| Transitions are gradual | Role-staggered equal-power fades, per-piece calibration | `test_transition_is_gradual_and_completes` |

## Key constants

| Constant | Value | Why |
|---|---|---|
| `SEGMENT_S` / `SEGMENT_XFADE_S` | 60 s / 10 s | Long enough that model-internal modulation reads naturally; 10 s (was 4 s) because switches between recordings of different character were heard (ab-003) |
| `FILTER_SETTLE_S` | 1 s | IIR and limiter release settle well inside this |
| Event lookback | longest event + 12 s | Covers model tails (gust release) |
| `WINDOW_S` (player) | 30 s | Overhead of pre-roll ≈ 10 %; memory per window ≈ 30 MB at 48 kHz |
| `CALIBRATION_S` | 300 s (≤ one cycle) | Long enough for a stable integrated loudness |

## Adding a feature safely

1. Give every new random decision its own key path.
2. Make anything time-varying a pure function of absolute time (or of cycle-local time).
3. If it has memory (filters, envelopes), make sure pre-roll covers it or move it inside a segment.
4. Run `pytest tests/test_stream.py tests/test_render.py`.

## Joins and levels (learned by listening)

- **Fades are eased equal-power:** phase follows a raised cosine, so gain has zero slope where a fade starts and stops; sin² + cos² = 1 throughout.
- **Sequential takes** (`continuity.order: sequential`): slices advance by `SEGMENT_S`, overlap on identical audio, share one gain per take (`_take_rms`), and use amplitude-complementary (squared) fades, so a consecutive join reproduces the take sample-exactly (`test_sequential_joins_reproduce_the_take`). Only the wrap is a true crossfade. Blending two different moments of one take for 10 s was heard (ab-006).
- **One-shot loudness is two-pass:** normalise, limit, re-measure, top up (≤ 3 passes). Limiting transient-rich beds (rain on canvas) otherwise leaves the piece 1.5 dB under target.
- **Long recordings:** audio held as float32 and measured in chunks; a 21-minute bed at float64 plus stems exhausted 8 GB.
- **Tests of the synthesis engine pin `Catalogue([], ROOT)`**, so catalogue edits (usable regions, new assets) can't change their audio.
