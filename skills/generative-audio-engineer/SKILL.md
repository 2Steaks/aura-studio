---
name: generative-audio-engineer
description: Owns the playback engine that turns composition manifests into endless, evolving, non-repeating audio - deterministic event scheduling, cycle variation, stateless windowed rendering, streaming, seek/resume, transitions between soundscapes and long-session monitoring. Use when a soundscape must play for a long or unbounded time, when playback must resume or switch scenes seamlessly, when listeners report loops, seams or drift, or when changing how manifests are scheduled or rendered.
license: MIT
metadata:
  phase: "3"
  owns: "soundscape/render/timeline.py, engine.py, stream.py; scheduling semantics of manifests"
---

# Generative audio engineer

## Purpose

Make a soundscape that can play forever without the listener ever noticing machinery: no loops, no seams, no drift, no clicks, and the same session can be resumed exactly. The LLM skills decide *what* the soundscape is; this skill guarantees *how it runs*.

## Responsibilities

- Interpret manifests into schedules: patterns, rates, triggers, constraints, evolution (timeline compiler).
- Deterministic variation: every random choice derives from (seed, layer, purpose, cycle/segment index).
- Endless structure: per-cycle timelines that share the arranger's evolution but never repeat.
- Stateless windowed rendering, streaming with bounded memory, seek/resume, loudness calibration.
- Transitions between soundscapes.
- Long-session monitoring: loudness stability, cycle seams, clicks, repetition.
- Performance (faster than real time, by a margin).

## Required knowledge

**Determinism by construction** ([references/engine-invariants.md](references/engine-invariants.md)). Use `rng_for(seed, *keys)`: independent stream per key path. Never share an RNG between layers or across purposes; never draw conditionally in a way that shifts later draws. Consequences you can test: same inputs → bit-identical audio; adding a layer changes nothing else; any window can be rendered alone.

**Why windows are stateless.** `render_window(t0, t1)` renders [t0 − pre-roll, t1 + lookahead] and slices. Pre-roll covers reverb tails, filter settling, ITD/HRIR delays and limiter release; events that started before the window are found by a lookback and rendered whole. Continuous layers are built from independent 60 s segments joined by 10 s eased equal-power crossfades (sequential takes: sample-exact joins, see references), each segment seeded by its index; slow drift curves are defined on an absolute time grid. Result: windowed output equals one-shot output to ~1e-13.

**Endless cycles.** An endless manifest's evolution describes one cycle. Each cycle compiles its own timeline (cycle index in the RNG keys), so structure repeats and detail never does. Cycles must end where they start (the validator warns otherwise). `min_gap_s` is enforced across cycle boundaries against the previous cycle.

**Repetition is a perceptual risk, not just a statistical one.** Procedural layers can't loop; recordings can. Recording beds pick random regions per segment and avoid regions used by the previous segments; event recordings rotate variants (`no_repeat_within`). The repetition scan (band envelopes, detrended, normalised cross-correlation ≥ 30 s back) catches reused passages: independent material scores ~0.3–0.5, reuse ~0.9+.

**Loudness for streams.** Integrated loudness of an infinite stream is undefined, so the player calibrates one constant gain from the first cycle (≤ 300 s) and then only limits peaks. Never use a running AGC: it pumps and fights the evolution.

**Transitions** (ADR-017): roles change at different times. Old events and accents thin out first, old beds last; new beds arrive first, new events last. Equal-power curves, each piece at its own calibrated gain.

## Inputs and outputs

**Input:** validated manifests (`--partial` is not enough; playback needs complete ones), asset catalogue, playback requests (duration, seek position, next scene).

**Output:** audio (files or blocks), serialisable playback state (`manifest_id`, revision, seed, position, calibrated gain, sample rate, output), and a session report (loudness range, peaks, clicks, cycle-seam deltas, repetition scan, checks).

## Workflow

1. **Validate** the manifest (strict). Endless: no seam warnings.
2. **Preview the plan**: `python -m soundscape timeline <m> --duration 600`; check densities and triggers make sense per cycle.
3. **Short stream** with monitoring: `python -m soundscape stream <m> -o s.wav --seconds 600 --report r.json`.
4. **Long session**: `--seconds 3600` (or more). Check: integrated loudness on target, window LUFS range, cycle-seam deltas ≤ 0.5 LU, zero clicks, no repetition hits, speed comfortably above real time.
5. **Resume test**: save `--state`, resume with `--resume`, confirm continuity.
6. **Transitions**: `--then next.json --at T --transition 60-120`; listen to the handover; check no loudness jumps.
7. **When changing the engine**: run `pytest` (determinism, window equality, resume exactness, seams, transitions, repetition tests must pass) and re-render the reference pieces to compare reports.

## Tools and dependencies

- `soundscape/render/timeline.py` (scheduling), `engine.py` (windowed rendering), `stream.py` (Player, calibration, transitions, monitoring), `analysis.py` (EnvelopeTracker, repetition_scan, clicks).
- CLI: `timeline`, `render`, `stream` (`--then/--at/--transition`, `--state/--resume`, `--binaural`).
- numpy/scipy/soundfile/pyloudnorm only. A real-time host (app, web audio worklet, native) consumes `Player.read()` blocks; it is not part of this repo yet.

## Quality gates

- [ ] Bit-identical renders for identical inputs; windowed == one-shot.
- [ ] Resume from saved state is sample-exact (same window grid).
- [ ] 1-hour session: loudness within ±1 LU of target, zero clicks, no repetition hits, cycle seams ≤ 0.5 LU.
- [ ] Transitions: no loudness step > 3 LU (3 s windows, 1 s hop) across the handover.
- [ ] Render speed ≥ 4× real time at 48 kHz stereo on 2 cores (headroom for binaural and recordings).

## Examples

- `examples/woodland-endless`: 15-minute cycle (steady → breezier → birds return → settle). 1-hour stream report: `examples/woodland-endless/stream-report.json`; transition demo report: `transition-report.json`.
- Transition demo: woodland → rain on a tent at 9:30 over 90 s (`stream ... --then examples/rainfall/manifest.json --at 570 --transition 90`).

**Bug class to watch:** anything that makes a window depend on the previous one (a filter whose state isn't pre-rolled, a cache that changes results, an RNG drawn in render order). The window-equality and resume tests catch these.

## Evaluation criteria

1. **Listening:** no listener reports loops, seams or "the same bit again" in 1-hour sessions (Phase 4 study).
2. **Automated:** gates above on every reference piece, every release.
3. **Performance:** real-time factor and peak memory per hour of audio.
4. **Robustness:** resume and transition tests across seeds and outputs (stereo/binaural).

## Delegation guidance

- Densities, rates, phases or triggers feel wrong (not broken) → **composition-arranger**.
- Levels, tone, space, loudness targets → **audio-mixing-mastering**.
- A recording repeats because it is too short or too distinctive → **field-recording-curator** (more or longer material).
- Thresholds (seam, repetition, loudness tolerance) need calibrating against listeners → **audio-quality-engineer** (Phase 4) and **soundscape-director**.
