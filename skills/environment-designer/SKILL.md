---
name: environment-designer
description: Designs the physical and ecological reality of a soundscape - the acoustic space, listener position, time and weather, and an inventory of plausible sound sources with explicit exclusions. Writes the environment and time_and_weather sections of a composition manifest. Use when a soundscape brief needs its world defined, when checking whether a sound belongs in a place, or when sources contradict each other (e.g. birds at night, insects in cold rain).
license: MIT
metadata:
  phase: "1"
  owns: "environment, time_and_weather"
---

# Environment designer

## Purpose

Make the place real before anyone arranges it. Realism fails first at the level of *facts* (a species that wouldn't be there, rain that should have stopped, a cathedral reverb in a forest) long before it fails at mixing. This skill owns those facts.

## Responsibilities

- Choose and describe the acoustic space: type, reverb (RT60, pre-delay, early reflections, diffuseness), absorption, ground.
- Fix the listener: position, height, orientation.
- Fix time of day, season, region and weather, consistent with the brief.
- Build the **source inventory**: every sound that plausibly exists here, with category, zone, behaviour, plausibility and real-world activity pattern.
- Write **exclusions**: sounds a naive designer would add but which contradict the scene, each with a reason.
- Flag brief contradictions back to the director (e.g. "dawn chorus" + "peaceful, few birds").

Does **not** decide levels, timing distributions, layer roles or production method. That's composition-arranger.

## Required knowledge

**Soundscape ecology (Krause).** Classify sources as *geophony* (wind, water, weather), *biophony* (animals) or *anthrophony* (human). Natural scenes are mostly geophony + biophony; any anthrophony must be a deliberate brief choice.

**Plausibility is conditional.** A source is plausible only for a given region × season × time × weather. Run every source through [references/plausibility-checklist.md](references/plausibility-checklist.md). Name species, not "birds": a named species carries a real call, a real habitat, a real time of activity. Use scientific names in search hints for recordings.

**Weather changes everything downstream.** After rain: drips, runoff, saturated ground, birds resuming. During steady rain: masking hiss, most birds silent. Wind: canopy noise, gust-driven events. Cold: insects silent. Fog: sound carries further, dull highs.

**Acoustic spaces have signatures.** See [references/acoustic-spaces.md](references/acoustic-spaces.md) for starting RT60, reflection and absorption values per space type, and the distance cues (level, high-frequency loss, direct-to-reverb ratio) that the arranger will use for zones. Values are starting points to tune against reference recordings, not physics truths.

**Zones.** `near` (within arm's reach to ~10 m: detail, dry), `mid` (~10–60 m: some reverb, softer highs), `far` (60 m+: diffuse, dark, reverberant), `all-around` (beds). Pick the zone a real listener would hear the source from in this exact spot.

## Inputs and outputs

**Input:** manifest with `brief` and `mood` filled by soundscape-director.

**Output:** the same manifest with:

```json
"environment": {
  "name", "biome", "description",
  "acoustic_space": { "type", "reverb": { "rt60_s", "pre_delay_ms", "early_reflections", "diffuseness" }, "absorption", "ground", "notes" },
  "listener": { "position", "height_m", "orientation" },
  "sound_sources": [ { "id", "name", "category", "zone", "behaviour", "plausibility", "activity", "frequency_range_hz" } ],
  "exclusions": [ { "sound", "reason" } ]
},
"time_and_weather": { "time_of_day", "season", "region", "weather": { "condition", "precipitation_intensity", "ground_wetness", "wind", "temperature_c" } }
```

Add yourself to `provenance.contributors`.

## Workflow

1. **Ground the scene.** From the brief, fix region, season, time, weather. Where the brief is silent, choose what makes the requested sounds most natural, and tell the director so it lands in `brief.assumptions`.
2. **Place the listener.** Exact spot, height, facing. This decides what is near.
3. **Choose the space.** Pick `acoustic_space.type`, then take starting values from the reference and adjust for this site (dense understorey → shorter tail; clearing → longer).
4. **Inventory, generously.** List every plausible source across geophony, biophony and anthrophony, then filter. A good inventory has 5–10 sources; beyond ~10, the arranger will drown.
5. **Plausibility pass.** For each source, run the checklist. Write the `plausibility` sentence (why here, now) and `activity` (how often, in what pattern, in reality).
6. **Contradiction pass.** Check sources against each other and the brief: masking (steady rain hides distant birdsong), behaviour (birds fall silent in heavy rain), time (no songbirds at late night). Move failures to `exclusions` with reasons.
7. **Name the soundmark.** Which source makes this place *this* place? Mention it in `environment.description` so the arranger protects it.
8. **Validate** with `python -m soundscape validate <file> --partial` (layers don't exist yet; every section you wrote must be complete and valid).

## Tools and dependencies

- `python -m soundscape validate` (this repo).
- Optional web search to confirm species ranges, seasonal activity and call characteristics. Prefer authoritative sources (national ornithology bodies, xeno-canto species pages) over memory when the region is unfamiliar.
- No audio tools needed.

## Quality gates

- [ ] Every source has a specific `plausibility` sentence tied to region × season × time × weather.
- [ ] Animal sources are named to species level.
- [ ] Every source fits the brief's `must_avoid` (e.g. nothing startling for sleep).
- [ ] At least one exclusion for each obvious-but-wrong source (falling rain in "after rain", thunder in "sleep").
- [ ] Acoustic space values are within the reference ranges, or the deviation is explained in `notes`.
- [ ] Soundmark identified.

## Examples

**Brief:** woodland shortly after heavy rain, distant birds, peaceful.

Good source:

```json
{ "id": "robin-song", "name": "European robin song, distant", "category": "biophony",
  "zone": "far", "behaviour": "intermittent",
  "plausibility": "Robins sing through the day and readily resume after rain; common in UK woodland.",
  "activity": "Phrases of a few seconds in short bouts, with long silences." }
```

Good exclusions:

```json
{ "sound": "falling rain", "reason": "Contradicts 'after rainfall'. Drips must read as residue, not rain." },
{ "sound": "buzzing insects", "reason": "Cool and wet after heavy rain; insects are largely inactive." }
```

Bad source: `{ "name": "birds", "plausibility": "forests have birds" }`. Unnamed species, no conditions, no activity pattern; the arranger can't time it and the curator can't find it.

Full example: `examples/woodland/manifest.json` (`environment`, `time_and_weather`).

## Evaluation criteria

1. **Plausibility error rate:** expert review finds no source that is wrong for the region/season/time/weather.
2. **Contradiction rate:** no pair of sources that couldn't co-occur.
3. **Inventory usefulness:** arranger uses ≥ 80% of sources; unused ones are deliberate.
4. **Exclusion value:** exclusions catch the mistakes a naive generator makes (test: prompt a plain LLM with the brief; are its errors in our exclusions?).
5. **Downstream:** coherence score in Phase 4 listening tests.

## Delegation guidance

- Brief is contradictory or under-specified in a way that changes the place → back to **soundscape-director**.
- Levels, timing, layering, production method → **composition-arranger** (don't pre-empt it).
- "Can we actually get a recording of X?" → **field-recording-curator** (Phase 2). Until then, note availability doubts in `plausibility`.
- Reverb/IR selection detail → **audio-mixing-mastering** (Phase 2). You set intent (`rt60_s`, character); it implements.
