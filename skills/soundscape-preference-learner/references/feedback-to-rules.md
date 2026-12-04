# Feedback to rules

How listener words from real tests (ab-001 to ab-007, one listener) mapped to rules, faults or nothing. Use it as a phrasebook, not a lookup table: the same word can mean different things in different trials.

## Phrases and what they turned out to be

| Listener said | Turned out to be | Goes to |
|---|---|---|
| "gentle", "occasional droplet", "lower its volume", "a little quieter" | texture level and overall loudness | `texture-under-bed-db`, `max-loudness-lufs` |
| "too busy and noisy", "prefer … for gentleness" | too many layers or busy recordings | `max-layers` (tentative until consistent) |
| "bird is a little too loud", "nicer balance of bird volume" | bird level against the bed | `event-under-bed-db` with `birdsong` |
| "bug buzzing" | insects in a bed recording | `avoid-tags: insects` + curator note on the asset |
| "intense hum" | 70 % of energy under 150 Hz in two recordings | curator (`hum`), plus `no-mechanical-noise` |
| "strange whirring", "intermittent whirring" | 750 Hz / 600 Hz machine tones | curator (`machine-tone`), plus `no-mechanical-noise` |
| "static" | a phasey, hiss-heavy recording after a switch; earlier, synthesised rain | curator / `recorded-not-synthesised` note |
| "only the birds sound real", "tiny drum" | synthesised layers | `note`: recordings first |
| "nice and gentle", "sounds great" about a real clip | a recording to reuse | `prefer-assets` scoped to the scene |
| "can't tell" | success | nothing; record the trial as evidence for the current settings |

## Decoding checklist

1. Which clip is the comment about? Read `choice` and `other`; "Clip 2 is too busy" may name the clip *not* picked.
2. Is it a fault (would bother any listener) or a taste (this listener)? Faults go to the curator first.
3. Does an existing preference already cover it? Add evidence instead of a new rule.
4. Does it contradict one? Add to `against`; if for ≈ against, set `tentative`.
5. Can it be a ceiling or floor? Prefer that to an offset so applying twice is harmless.

## Rule semantics (code: `soundscape/preferences.py`)

- `texture-under-bed-db N`: every `texture` layer ≤ loudest bed gain − N dB, and every evolution `gain_db` modulation of a texture capped the same way.
- `event-under-bed-db N` (+ `tags`): `event`/`accent` layers whose search tags match ≤ bed gain + 20 − N dB (gain reference ADR-011: beds 0 dB = −20 dBFS RMS, events 0 dB = 0 dBFS peak).
- `max-layers N`: removes the quietest non-bed layers until N remain; beds are never removed.
- `max-loudness-lufs X`: target = min(target, X).
- `avoid-tags`: added to `exclude_tags` on searched layers. On layers with pinned `asset_ids`, recordings whose catalogue tags or quality issues match are dropped (`hum`→`hum`, `traffic`→`traffic`, `machinery`→`machine-tone`, `voices`→`background-voices`); if none would remain, reported, not applied.
- `avoid-assets`: removed from pinned `asset_ids`; if none would remain, reported, not applied.
- `prefer-assets`: suggested only when the scene doesn't already use them; the arranger decides.
- `note`: always reported, never applied.
