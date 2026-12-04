# Prompting text-to-audio models for ambience

## Prompt shape

`<source> on/in <substrate>, <perspective>, <conditions>, field recording, <channels>, no music`

| Slot | Comes from | Example |
|---|---|---|
| source | layer name / inventory source | "small waves breaking", "steady rain" |
| substrate | environment ground / description | "on a pebble beach", "on pine needles" |
| perspective | layer `spatial.zone` | near → "close-up", mid → "medium distance", far → "distant, faint" |
| conditions | time_and_weather | "calm evening", "at night" |
| recording cues | always | "field recording, natural, stereo, high quality" |

## Negative prompt

Start with: `music, voices, speech, singing, synth, reverb tail, distortion, low quality`. Add the environment's exclusions verbatim ("thunder", "seagulls close", "traffic").

## Settings

- Ask for slightly longer clips than needed and trim the start/end (models often fade in/out).
- Fix seeds and record them; generate in batches across several seeds rather than one long clip.
- Generate at the model's native rate; let the renderer resample.

## Red flags in candidates

- Highs stop abruptly around 11–16 kHz → band-limited training data; reject for near layers.
- Rhythmic pumping or a musical pulse → reject.
- Content changes partway (rain turns into applause) → trim or reject.
- Identical texture repeating within the clip → can't be used for beds.
