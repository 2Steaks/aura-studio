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
