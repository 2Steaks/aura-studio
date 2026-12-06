# Choosing a production method

Default choice per sound type. Override when you have a reason; write it in `rationale`.

| Sound type | Primary | Fallback | Why |
|---|---|---|---|
| Complex natural beds (forest air, distant sea, city hum) | recording | procedural noise bed / generative | Real beds have structure synthesis misses |
| Rain hiss (steady, distant) | recording | generative | Hard to synthesise convincingly at scale |
| Rain on a surface (canvas, roof, leaves) | recording | procedural (only after a listening test) | ab-001: synthesised patter heard as "static and a tiny drum"; two tent recordings fooled a listener (ab-003) |
| Drips, plops, bubbles | recording (a dripping-wood bed, quiet) | procedural | ab-001: synthesised drips heard as rain/static; real drip beds 10 dB under a calm take read as "the occasional droplet" |
| Wind body / gust envelope | recording | procedural | ab-001: synthesised gusts "not at all calm"; recorded canopy wind neutral (ab-002) |
| Leaf rustle, foliage detail | recording (in a hybrid) | generative | Synthesis sounds papery |
| Water flow (trickle, stream) | recording | procedural bubble model | Recordings sound right; procedural for control |
| Waves on a specific substrate (shingle, sand) | recording | generative | Substrate identity is subtle |
| Animal vocalisations | recording | none, or drop the layer | Species accuracy; generated/synthesised calls are rarely convincing |
| Fire crackle | procedural | recording | Classic procedural success |
| Fantastical / non-existent sounds | generative | procedural | Nothing to record |
| Signature sound with no licensable recording | generative (many candidates, strict QA) | procedural | Last resort for realism |
| Music the brief asks for (a beat, a motif, a drone) | composed (music-production skill), rendered to an owned take | none: drop the layer | Every note written and revisable; AURA plays recordings only (ADR-028) |

## Hybrids

Use a hybrid when each component covers the other's weakness. Common shapes:

- `spectral-split`: procedural low end (endless, loop-free) + recorded highs (realistic detail). E.g. sea swell + distant surf; wind body + leaf rustle.
- `sum`: recording for character + procedural for controllable density. E.g. canopy drip wash.
- `crossfade`: alternating sources over time to extend unique material.
- `convolve`: a dry procedural excitation convolved with a recorded response (e.g. impacts through a surface).

## Requirements, not providers

Write what the material must satisfy (`requirements`: licence, sample rate, channels, duration, noise floor), never which vendor must supply it. `provider_hint` is allowed but non-binding. Licences: `CC0`, `CC-BY`, `owned`, `licensed`, `commercial-generated`. NC licences are never acceptable.

## Procedural model names

Engine-neutral, dotted: `family.model` (e.g. `drip.leaf-impact`, `wind.canopy-gust`, `rain.membrane-patter`). The procedural-audio-designer (Phase 2) maintains the registry and implements them; until then, name them clearly and describe parameters in physical units.

## Recordings first (ADR-023)

Listening tests overturned the procedural-first defaults: every synthesised layer in ab-001 was picked out as fake, while recordings-only pieces fooled a listener (ab-003, ab-004, ab-005). Default to recordings; use procedural or generative material only to fill a gap no recording covers, and only after a listening test shows it passes in context. The procedural models stay in the engine for that.

## Music layers

A melodic layer is composed with the music-production skill (`/music-skill`) and played as one owned recording (ADR-028). The engine plays continuous layers in 70 s slices that start every 60 s, so a loop joins on its own start only when its length is a whole multiple of 60 s and the take is the loop followed by its own first 10 s.

1. **Length.** Choose tempo and bars so the loop lasts k × 60 s, and make `cycle_seconds` a multiple of it (72 BPM in 4/4: 270 bars = 900 s; 90 BPM: 225 bars = 600 s). One constant tempo.
2. **Brief the composer** (the music-production skill): the loop's tempo and bars; a `loop` from bar 1, its last bar leading into the first, tails folded; the arrangement per evolution phase, by bar; the bands to leave to the soundmark (whale-beach-lofi kept keys above ~280 Hz and the bass below ~100 Hz for whale song between); master with headroom (true peak ≤ -1 dBTP, little limiting), since the engine sets the level.
3. **Fit and catalogue.** `python -m soundscape music fit <render>/loop.wav -o take.wav`, then `python -m soundscape catalogue add take.wav --id music-<name> --origin composed --licence owned --tags music,... --project assets/composed/<id> --tool "music-production <version>" --bars <n> --bpm <bpm>`. Commit the project folder (compose.py, song.json, brief), never the audio.
4. **The layer:**

```json
{ "id": "texture-music", "role": "texture", "behaviour": "continuous",
  "source": { "type": "recording", "asset_ids": ["music-<name>"], "requirements": { "licence": ["owned"] } },
  "spatial": { "zone": "near", "azimuth_deg": 0, "width": 1 },
  "continuity": { "min_unique_material_s": 900, "crossfade_s": 0, "order": "sequential", "gain_drift_db": 0 } }
```

   Changes over the cycle live in the composition (drums out, chords slower), not in modulations: a `gain_db` ramp on music reads as a mixing fault. A constant `lowpass_hz` is fine.
5. **Check.** `python -m soundscape catalogue check` fails a composed layer that is not sequential, drifts, pins more than one take, or whose file is not loop + head to the frame.
