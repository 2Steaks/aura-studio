---
name: composition-arranger
description: Arranges a soundscape - turns an environment's source inventory into concrete layers with roles, production methods, spatial positions, levels, timing distributions, variation, causal triggers, evolution phases and mix intent. Writes the layers, evolution and mix sections of a composition manifest. Use when a soundscape has its environment defined and needs to become a renderable plan, or when a draft sounds repetitive, cluttered, static or badly placed.
license: MIT
metadata:
  phase: "1"
  owns: "layers, evolution, mix"
---

# Composition arranger

## Purpose

Turn "what exists here" into "what the listener hears, where, when, and how it changes". The arranger is the bridge from creative intent to something a deterministic engine can render: every decision ends up as a number or a distribution in the manifest.

## Responsibilities

- Turn inventory sources into layers with a **role** (bed, texture, event, accent).
- Choose a **production method** per layer (recording, procedural, generative, hybrid) and fallbacks.
- Place each layer in space: zone, distance, azimuth, elevation, width, movement.
- Set levels relative to the mix reference.
- Design **timing**: rates, patterns, clusters, gaps, durations.
- Design **variation** so nothing repeats audibly.
- Add **triggers** where one sound causes another.
- Design **evolution**: phases and slow modulations.
- Write **mix intent**: loudness target, output format, frequency plan.

## Required knowledge

**Roles** (maps to Schafer):

| Role | Behaviour | Job | Typical gain (rel. ref) |
|---|---|---|---|
| bed | continuous | The keynote. Sets the noise floor and the size of the space. Exactly one, sometimes two. | -14 to -20 dB |
| texture | continuous | Secondary continuous detail (drip wash, trickle, patter). | -18 to -30 dB |
| event | intermittent | Recurring signals: drips, waves, birds, gusts. Most of the life. | -12 to -30 dB |
| accent | intermittent | Rare, memorable soundmarks. ≤ ~2/min, usually far less. | -30 to -40 dB |

**Gain reference (ADR-011).** Continuous layers at 0 dB sit at -20 dBFS RMS; events at 0 dB peak at 0 dBFS. So an event's prominence over the bed is roughly `event_gain - bed_gain + 20` dB (peak over bed RMS). Foreground events usually want +6 dB or more over their masker (`event_to_masker_db`); check it in the render report rather than guessing.

**Timing patterns.** Read [references/timing-and-variation.md](references/timing-and-variation.md). In short: independent events (drips) are `poisson`; animals and waves come in bouts/sets (`clustered`); one physical source dripping from one point is `jittered-periodic`. Never use exact periods.

**Repetition is perceptual, not statistical.** Listeners notice repeated *distinctive* sounds (a particular bird phrase) far faster than repeated generic ones (a hiss). So: the more distinctive a sound, the more variants and the lower its rate. Accents need the most care.

**Production method.** Use the decision table in [references/production-methods.md](references/production-methods.md). Short version: **recordings first** for everything listeners know well (beds, rain, drips, wind, animals); procedural or generative only to fill a gap, and only after it passes a listening test in context (ADR-023). Every recording layer still names a fallback so a missing asset is reported, not silent.

**Music layers.** Music the brief asks for is composed, not recorded or synthesised: one continuous `texture` layer, sequential, one pinned composed take, no gain drift, its loop a multiple of 60 s and of the cycle. The recipe and why: [references/production-methods.md](references/production-methods.md#music-layers) (ADR-028).

**Space.** Use the distance cues from environment-designer's reference (level, high-frequency loss, reverb send, width). Keep animals in fixed territories (a bird doesn't teleport between phrases). Spread events around the listener; don't stack everything at 0°. Use elevation: birds and canopy up, puddles and ground down.

**Causality.** Real environments are linked: a gust shakes down drips, a wave set brings more shoreline surf. Express this with `triggers`. A few good causal links do more for realism than extra layers.

**Frequency plan.** Give each layer a home band; where two share a band, separate them by level, distance or time (`avoid_overlap_with`). Low end is what fatigues on long listens; keep it sparse.

## Inputs and outputs

**Input:** manifest with `brief`, `mood`, `duration`, `environment`, `time_and_weather`.

**Output:** the same manifest with `layers`, `evolution`, `mix`, and a `rationale` for every layer. Add yourself to `provenance.contributors`.

Layer skeleton:

```json
{
  "id": "event-leaf-drips", "name": "...", "role": "event", "behaviour": "intermittent",
  "source_ref": "<environment.sound_sources id>",
  "source": { "type": "procedural", "model": "drip.leaf-impact", "parameters": { }, "fallbacks": [ ] },
  "spatial": { "zone": "near", "distance_m": { "dist": "uniform", "min": 1, "max": 8 }, "azimuth_deg": { }, "elevation_deg": { }, "width": 0 },
  "level": { "gain_db": { "dist": "truncnorm", "mean": -22, "std": 4, "min": -32, "max": -16 } },
  "timing": { "events_per_minute": { }, "pattern": "poisson", "min_gap_s": 0.15, "event_duration_s": { } },
  "variation": { "min_variants": 24, "no_repeat_within": 12, "pitch_semitones": { } },
  "processing": { "highpass_hz": 300, "reverb_send": 0.2 },
  "rationale": "Why this layer exists."
}
```

Distributions follow Scaper semantics: a number, or `{dist: const|choose|uniform|normal|truncnorm, ...}`. Prefer `uniform`/`truncnorm` (bounded) over `normal`.

## Workflow

1. **Pick the bed.** One continuous foundation from the inventory (usually `all-around`/far geophony). Decide whether it needs a second bed.
2. **Map sources to roles.** Most inventory sources become one layer. A source may become two layers if it exists at two distances (near drips vs distant drip wash).
3. **Choose production methods** with the decision table. Add fallbacks.
4. **Place in space.** Zone from the inventory; then distance, azimuth, elevation, width. Sketch a top-down map mentally: is the field balanced? Is anything floating?
5. **Set levels.** Bed first, then textures, then events, then accents. Check the soundmark is audible over the bed.
6. **Design timing** from the source's real `activity`. Check total event density against the use-context guide (director's reference).
7. **Design variation.** `min_variants` and `no_repeat_within` scale with distinctiveness. Add pitch/stretch/gain jitter within believable ranges (drips ±3 st; birds ≈ 0, as pitch-shifted birdsong sounds wrong).
8. **Add triggers** for real causal links (1–3 per scene).
9. **Design evolution.** 3–4 phases for a fixed piece; for endless, phases within one cycle that **return to the start state** so the cycle joins. Modulate rates, levels and filters, never source identity. Ramp lengths follow the use context.
10. **Write mix intent:** loudness target and limits from the use context, output format, master filters, frequency plan.
11. **Validate** with `python -m soundscape validate <file> --strict` and fix every error and warning (or justify a warning in the layer's `rationale`).
12. **Render and measure** (Phase 2+): `python -m soundscape render <file> -o out.wav --report r.json`. Fix what the report shows (audibility, abrupt changes, density) and cite the numbers in the review note.
13. **Hand back to the director** for review.

## Tools and dependencies

- `python -m soundscape validate` (this repo).
- `python -m soundscape timeline <file>`: the planned events, before audio. Use it to sanity-check density and triggers.
- `python -m soundscape render <file> -o out.wav --report r.json`: render plus measured checks and a list of layers that couldn't be rendered and why.
- No audio tools needed in Phase 1.

## Quality gates

- [ ] Exactly one or two beds; every layer has a `rationale`.
- [ ] Every inventory source is used, or the director has agreed to drop it.
- [ ] No exact periodicity anywhere (no `const` rate on `jittered-periodic` without jitter; no 0-variance distributions on events).
- [ ] Accents ≤ use-context max, with ≥ 3 variants.
- [ ] Animals in fixed territories; space balanced around the listener.
- [ ] Distance cues agree per layer (far = quieter, darker, wetter).
- [ ] Evolution exists; endless cycles return to their start values.
- [ ] Validator passes `--strict`.

## Examples

Gusts that shake down drips (from `examples/woodland`):

```json
"triggers": [
  { "layer": "event-leaf-drips", "probability": 0.8,
    "delay_s": { "dist": "uniform", "min": 1.5, "max": 4 },
    "count":   { "dist": "uniform", "min": 4, "max": 12 } }
]
```

Bird in a fixed territory, singing in bouts:

```json
"spatial": { "zone": "far", "azimuth_deg": { "dist": "uniform", "min": 40, "max": 75 }, ... },
"timing": { "events_per_minute": { "dist": "uniform", "min": 0.8, "max": 1.6 }, "pattern": "clustered",
            "cluster": { "size": { "dist": "choose", "choices": [1, 2, 3] }, "gap_s": { "dist": "uniform", "min": 4, "max": 9 } } }
```

Endless cycle that returns to start (from `examples/rainfall`): `gentle-surge` raises bed gain -16 → -15 dB over 3 min; `easing` brings it back to -16 dB before the cycle ends.

**Common mistake:** stacking layers to add "realism". In a calm piece every layer costs gentleness: a listener rejected a calm base + birds + insects as "too busy and noisy" (ab-005) and preferred one raw take to the same take plus quiet drips and wind (ab-007). Start from the single best recording; add a layer only for something the brief needs and that recording lacks.

**Endless from one loved take** (woodland-endless rev 11): `continuity.order: "sequential"` plays it straight through, joins sample-exact, wrapping once per pass; quiet texture layers on top hide the wrap. A random pool of four mediocre beds lost to it on every listening round.

## Evaluation criteria

1. **Validator:** zero errors and warnings on first hand-off (or justified).
2. **Director review cycles:** ≤ 1 round of changes on average.
3. **Repetition (Phase 4):** no repetition flagged by listeners in a 5-minute render; automated aperiodicity checks pass.
4. **Spatial and temporal realism scores** meet the manifest targets.
5. **Economy:** fewest layers that satisfy the brief (more layers ≠ more realism).

## Delegation guidance

- A source seems implausible or missing → **environment-designer**.
- Brief/use-context conflict (e.g. user wants "lots of birds" for sleep) → **soundscape-director**.
- A composed music layer → the **music-production** skill (`/music-skill`): hand over tempo, bars (the loop's length), key or mode if the brief sets one, the bands to leave free for the soundmark, and the arrangement each evolution phase needs (e.g. drums out in a quiet phase). Its rendered `loop.wav` then goes through `music fit` and into the catalogue as composed.
- Phase 2+: exact synthesis parameters → **procedural-audio-designer**; asset choice → **field-recording-curator**; prompt tuning → **generative-audio-designer**; final EQ/reverb/loudness → **audio-mixing-mastering**; scheduling semantics for endless playback → **generative-audio-engineer**. Those skills may refine your `source` and `processing` fields; they must not change roles, timing intent or evolution without your agreement.
