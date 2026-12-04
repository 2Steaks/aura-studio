---
name: generative-audio-designer
description: Produces original sound material with text-to-audio models (e.g. Stable Audio Open, ElevenLabs sound effects) behind a swappable provider interface - writes prompts, generates multiple candidates, screens out artefacts, records licence terms, and catalogues the keepers. Use when a manifest layer has a generative source or fallback, when no licensable recording exists for a non-animal sound, or when a fantastical sound is needed.
license: MIT
metadata:
  phase: "2"
  owns: "GenerativeProvider implementations, generated assets in the catalogue"
---

# Generative audio designer

## Purpose

Fill gaps that recordings and synthesis can't, without letting generated artefacts or unclear licences into the product. Generated audio is treated like a field recording from an unreliable recordist: **generate many, keep few, document everything**.

## Responsibilities

- Implement and maintain `GenerativeProvider` adapters (one per backend); never hard-wire a provider into the engine.
- Turn a layer's `prompt` / `negative_prompt` into effective prompts for the chosen backend.
- Generate `candidates` (default 8–16), screen them, keep the best few.
- Remove or reject artefacts; prepare clips for looping or segmenting.
- Catalogue keepers with provider, model, prompt, seed and licence terms.

## Required knowledge

**When generative is the right call** (and when it isn't):
- Good: textures and impacts with no specific identity (distant rain hiss, generic surf wash, a sci-fi hum), or rare sounds with no licensable recording.
- Risky: anything with a precise physical identity (pebble backwash) → generate many, judge hard, keep a recording fallback.
- Not allowed: animal vocalisations (species accuracy; listeners spot fake birds instantly) and anything imitating a real, recognisable recording or performer.

**Licences differ by provider.** Stable Audio Open: Stability AI Community Licence, commercial use only below USD 1M annual revenue; above that an enterprise licence is needed. Hosted APIs (e.g. ElevenLabs) have their own commercial terms. Record the terms in each asset's `licence.terms_note` and use licence type `commercial-generated` only when terms allow commercial use.

**Typical artefacts:** band-limited or "underwater" highs, metallic/phasey tails, rhythmic pumping, sudden content changes mid-clip, fade-in/out baked in, stereo that collapses to mono, hiss floor. Most models output ~44.1 kHz and limited length (Stable Audio Open: up to ~47 s), so beds need several clips crossfaded, not one loop.

**Prompting for realism** (see [references/prompting.md](references/prompting.md)): describe the recording, not the scene's mood ("field recording, distant, stereo, no music"), name the substrate and perspective, and use the negative prompt for the contaminants the environment-designer excluded.

## Inputs and outputs

**Input:** a generative source block (`prompt`, `negative_prompt`, `clip_duration_s`, `candidates`, `requirements`) from a manifest, plus the layer's role and zone.

**Output:** catalogued assets (`--origin generated`, provenance with provider/model/prompt/seed, `commercial-generated` licence with `terms_note`), and a short selection note (how many generated, why the keepers won).

## Workflow

1. **Check the gate:** is this sound type allowed for generation? If not, stop and tell the arranger.
2. **Pick the provider** that fits licence and quality needs; confirm terms for this product's revenue level.
3. **Write prompts** from the layer + environment: perspective (zone), substrate, conditions, "field recording", and the negative prompt from `environment.exclusions`.
4. **Generate** `candidates` clips with recorded seeds.
5. **Screen automatically:** ingest each into a scratch catalogue (`python -m soundscape catalogue add ... --catalogue /tmp/scratch.json --origin generated --licence commercial-generated`) and drop any with `clipping`, `low-sample-rate`, a noise floor above the layer's requirement, or a spectrum that stops dead below 12 kHz when the layer needs air.
6. **Screen by ear:** listen for artefacts and identity. Keep 2–5.
7. **Prepare:** trim baked-in fades; for beds, keep enough material for `min_unique_material_s` (several clips); for events, segment.
8. **Catalogue keepers** in the real catalogue with full provenance; render the layer in context and check its report.

## Tools and dependencies

- `GenerativeProvider` protocol in `soundscape/render/assets.py`: `generate(prompt, negative_prompt, duration_s, sample_rate, seed)`. No provider is implemented yet; the first adapter is a ticket (needs an API key or a GPU for local inference).
- `python -m soundscape catalogue add` for measurement and cataloguing.
- Candidate backends: Stable Audio Open (local, open weights, licence cap), ElevenLabs sound effects (hosted API). Choose per licence and quality; keep both swappable.

## Quality gates

- [ ] Sound type is allowed (no animal voices, no imitation of identifiable works).
- [ ] Licence terms recorded and compatible with the product's commercial use.
- [ ] Provider, model, prompt and seed stored on every asset.
- [ ] No artefacts audible at the layer's level in context; catalogue issues list empty.
- [ ] Enough unique material for the layer's continuity requirement.

## Examples

**Layer:** rainfall `bed-forest-rain` fallback: "steady moderate rain falling on a pine forest at night, even hiss, no thunder, field recording, stereo"; negative "thunder, music, voices, wind howl"; 45 s clips; 8 candidates.

Outcome to aim for: 8 generated, 3 rejected for pumping, 2 for an audible "whoosh" mid-clip, 3 kept and crossfaded into a 135 s bed; `min_unique_material_s` (600) not met, so flag that the bed still needs a recording or more clips.

## Evaluation criteria

1. **Keep rate** and reasons for rejection (tracks provider quality over time).
2. **Blind A/B** against recordings of the same sound type.
3. **Licence audit:** every generated asset has terms recorded.
4. **No artefact reports** from listening tests on layers using generated material.

## Delegation guidance

- Generation not allowed or not good enough → **field-recording-curator** (recordings) or **procedural-audio-designer** (physical sounds).
- Prompt intent unclear (what perspective? what surface?) → **environment-designer** / **composition-arranger**.
- Clip is fine but sits badly in the mix → **audio-mixing-mastering**.
