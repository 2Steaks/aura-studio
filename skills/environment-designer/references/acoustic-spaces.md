# Acoustic spaces and distance cues

Starting values. Tune by ear against reference recordings of the real space (the Phase 4 reference library). Don't treat these as measured constants.

## Space types

| Type | RT60 start (s) | Early reflections | Absorption | Character |
|---|---|---|---|---|
| open-field | 0.2–0.5 | none | medium | Nearly free field; space comes from distance, not reverb |
| open-forest | 1.0–2.0 | sparse | high | Diffuse scattering from trunks; long, low, smooth tail; no discrete echoes |
| dense-forest | 0.6–1.2 | sparse | high | Shorter tail, strong high-frequency absorption by foliage |
| coastline | 0.3–0.8 | none | low (water/shingle) | Free field; width from the extended shoreline |
| valley | 1.5–3.0 | sparse | medium | Late, discrete reflections off slopes possible |
| canyon | 2.0–5.0 | dense | low | Clear echoes; flutter between walls |
| semi-enclosed (tent, porch, shelter) | 0.2–0.5 | dense | high | Very close boundary; outside heard filtered through it |
| enclosed-small (room) | 0.3–0.7 | dense | medium | Boxy modes; avoid unless the brief is indoors |
| enclosed-large (hall, church) | 1.5–4.0 | dense | low | Long bright tail |
| urban-street | 0.8–1.8 | dense | low | Hard façade reflections, flutter |
| cave | 2.0–8.0 | dense | low | Dark, long, strong low-mid build-up |
| underwater | n/a | n/a | n/a | Model separately (Phase 2+) |

`pre_delay_ms`: roughly the gap before the first reflection: near 0 for tents/rooms, 10–30 ms for forests, more for valleys/canyons.

## Distance cues (used by the arranger for zones)

A listener judges distance from four cues. The environment designer chooses zones; the arranger sets values; mixing implements. All of them must agree or the source "floats".

1. **Level.** A point source in free field drops ~6 dB per doubling of distance. Real environments deviate (ground effect, foliage), but use it as the sanity check.
2. **High-frequency loss.** Air absorption and foliage take the highs first; the further, the darker. Starting points: near ≈ full band; mid ≈ lowpass 7–10 kHz; far ≈ lowpass 3–6 kHz. Tune by ear and species (high-pitched birdsong survives less far).
3. **Direct-to-reverb ratio.** Near sources are dry; far sources are mostly reverb. Starting `reverb_send`: near 0.05–0.2, mid 0.2–0.4, far 0.4–0.7.
4. **Width and detail.** Near sources can be point-like and detailed (transient attack audible); far sources lose transient sharpness and become slightly wider/smeared.

## Listener height and ground

Low listeners (lying in a tent, 0.3 m) hear ground-level sources louder and closer; overhead sources (canopy, roof) gain elevation. Hard ground (shingle, rock, pavement) adds reflections; soft ground (leaf litter, moss, snow) absorbs them.
