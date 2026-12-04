---
name: procedural-audio-designer
description: Designs and implements procedural (synthesised) sound models - drips, rain on surfaces, wind, bubbles, rustle, swells - as engine-neutral, deterministic, parameterised generators in the model registry. Use when a manifest names a procedural model that isn't implemented, when a synthesised layer sounds artificial or repetitive, or when a physical sound needs endless, controllable variation that recordings can't give and a listening test will judge the result. Recordings come first.
license: MIT
metadata:
  phase: "2"
  owns: "soundscape/render/models.py (model registry), layers[].source.parameters for procedural sources"
---

# Procedural audio designer

## Purpose

Some sounds are better made than recorded: they must never repeat, follow a control (intensity, density, wind strength), or exist in quantities no recording covers. This skill builds those models so they **sound physical, stay deterministic, and plug into the renderer without special cases**.

**Gap-filler, not default (ADR-023).** In ab-001 every synthesised layer was picked out as fake ("static and a tiny drum", gusts "not at all calm") although the renders passed almost every automated check. Recordings now come first. A procedural layer ships only when no usable recording exists *and* a blind listening test in context passes it (real vs render, or with vs without the layer). Keep the models working: the frozen synthesised fixtures in `tests/fixtures/` exercise them.

## Responsibilities

- Implement models named in manifests (`family.model`, e.g. `drip.leaf-impact`).
- Define each model's parameters in physical units and their sensible ranges.
- Improve existing models when listening or measurements show artefacts.
- Keep the model contract (below) so every model mixes predictably.
- Tell the arranger which parameters exist and what they do.

## Required knowledge

**Techniques that work for nature sounds** (details in [references/model-recipes.md](references/model-recipes.md)):
- *Modal synthesis*: a few exponentially decaying, slightly inharmonic sines excited by a short noise burst. Impacts on leaves, canvas, wood.
- *Bubble model* (Minnaert; van den Doel): pitch f ≈ 3.26 / radius (m), rising slightly as the bubble surfaces, damping grows with frequency. Drops into water, trickles, streams.
- *Shaped noise*: noise filtered in the STFT domain by a moving spectral envelope. Wind, distant surf, beds.
- *Granular clouds*: thousands of tiny events from a precomputed bank, density driven by a slow random curve. Rain, drip washes, rustle.
- *Slow random modulation* (cosine-interpolated random points) for anything that should "breathe".

**What makes synthesis sound fake:** identical events (no per-event variation), digital steps at onsets (clicks), energy above where the real sound has any (bright fizz), perfectly smooth or perfectly periodic envelopes, and missing secondary detail (splash droplets, second bubbles).

**The model contract** (enforced by tests):
1. Event models: `(params, ctx) -> mono`, peak 1.0. Continuous: `(params, ctx) -> (n, 2)` decorrelated, RMS = -20 dBFS (gain reference, ADR-011).
2. All randomness from `ctx.rng`. Draw random values unconditionally (don't skip a draw inside an `if`), so changing one parameter doesn't reshuffle everything else.
3. Soft onsets (≥ 0.3–0.5 ms raised cosine). Every filter frequency clamped below Nyquist. Modal partials capped (`MAX_MODE_HZ`).
4. Parameters are read with `param()` so they accept numbers, distributions, strings or booleans from the manifest.
5. Hybrid components share `ctx.shared` (e.g. a gust envelope used by both wind body and rustle).

## Inputs and outputs

**Input:** a procedural source in a manifest (`model` + `parameters`), or a render report showing "procedural model 'x' not implemented", plus reference recordings of the real sound when available.

**Output:** a model function registered in `EVENT_MODELS` or `CONTINUOUS_MODELS`, unit-tested, with its parameters documented in the reference; and updated `parameters` suggestions for the arranger.

## Workflow

1. **Study the real sound.** Listen to 3+ recordings; look at spectrograms. Note: onset shape, decay time, spectral peaks, pitch movement, density, what varies event to event.
2. **Pick the technique** from the recipes. Start with the simplest that captures the main cue.
3. **Write the model** to the contract. Name parameters after physical quantities (`drop_size_mm`, `bubble_radius_mm`, `gust_attack_s`).
4. **Test:** `pytest tests/test_render.py -k models` (shape, finiteness, normalisation, decorrelation).
5. **Render in context:** `python -m soundscape render <manifest> -o /tmp/t.wav --duration 60 --report /tmp/r.json`. Check `no-clicks`, the layer's `event_to_masker_db`, and the spectrum (no energy where the real sound has none).
6. **A/B against a recording** of the same sound at the same level (Phase 4 workflow). Iterate on the cue that gives it away.
7. **Document** parameters and ranges in the reference.

## Tools and dependencies

- numpy/scipy only (ADR-008). No real-time engine needed: models render offline, deterministically.
- `soundscape/render/models.py` (`Ctx`, `param`, `smooth_random`, `_soft_onset`, `_grain_cloud` helpers).
- Optional for prototyping: SuperCollider or Pure Data. Port the result to Python so renders stay deterministic and dependency-free.

## Quality gates

- [ ] Contract tests pass; no new click detections in a 60 s in-context render.
- [ ] Same seed → identical output; changing one parameter doesn't change unrelated randomness.
- [ ] Spectrum matches the real sound's range (check against a recording, not memory).
- [ ] 20 consecutive events are audibly different but recognisably the same source.
- [ ] Parameters documented with units and ranges.

## Examples

**Problem found in Phase 2:** drip models started with a random-phase sine, i.e. a step from zero: a digital click on every drip. Visible only once the click detector existed. Fix: raised-cosine onsets (`_soft_onset`), and partials above 11 kHz dropped. Click count went from hundreds to zero with no audible loss of "tick".

**Gust + rustle hybrid:** `wind.canopy-gust` writes its envelope to `ctx.shared["envelope"]`; `foliage.rustle` reads it, so leaf detail swells with the same gust instead of an unrelated one.

## Evaluation criteria

1. **Blind A/B vs recordings:** listeners can't reliably pick the synthetic version (target: ≤ 60 % correct identification).
2. **Artefact checks:** zero clicks; no out-of-range spectral energy.
3. **Variation:** no repetition reported in 5-minute listening tests.
4. **Cost:** a 5-minute render of the model stays within a few seconds of CPU.

## Delegation guidance

- The sound has a strong identity that synthesis can't reach (animal voices, specific waves on shingle) → **field-recording-curator**; tell the **composition-arranger** to switch method.
- Level, EQ, placement of the synthesised layer → **audio-mixing-mastering**.
- Rates, densities and timing of events → **composition-arranger** (the model makes one event; the timeline decides when).
