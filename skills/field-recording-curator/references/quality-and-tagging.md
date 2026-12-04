# Quality and tagging

## Technical screening (what the catalogue tool measures)

| Measure | Bed target | Event target | Notes |
|---|---|---|---|
| Sample rate | ≥ 48 kHz | ≥ 44.1 kHz | `low-sample-rate` issue under 44.1 kHz |
| Noise floor (10th pct of 50 ms RMS) | ≤ -70 dBFS | ≤ -60 dBFS | Hiss accumulates when layers stack |
| True peak | < -0.5 dBTP | < -0.5 dBTP | `clipping` if ≥ 0.001 % samples at full scale |
| Duration | ≥ layer `min_duration_s` (beds ≥ 240 s) | ≥ 5 s, ≥ 5 segments | Short beds loop audibly |
| Low-frequency ratio | | | `wind-noise` when < 80 Hz RMS > half of total RMS |
| Hum share | < 55 % below 150 Hz | | `hum`. Heard as "intense hum" at 68–74 % (ab-003); the 5/5 bed was 7–42 % |
| Traffic residue | 150–400 Hz < ~10 % after a 150 Hz high-pass | | Clean beds 1–8 %; traffic-laden ones 46–53 % (manual check) |
| Machine tone | none | none | `machine-tone`: ≥ 4 of the first 6 harmonics of a 100–2000 Hz fundamental stand 3.5 dB above the local spectrum, whole file or ≥ 3 consecutive 20 s windows (birdsong moves pitch and never qualifies) |
| Stereo correlation | ≥ 0 | | Negative (−0.30) with heavy top end was heard as "static" (ab-003) |
| Loop check | no peak | | Envelope correlation ≥ 0.8 at one lag over minutes = looped upload (`looped-upload`) |

## Listening checklist (the tool can't do these)

- Other species, voices, traffic, aircraft, dogs, footsteps, handling bumps.
- Distinctive one-off sounds inside a bed (they become recognisable on loop).
- Wrong behaviour: alarm calls instead of song; storm surf in a "calm" request.
- Perspective: close-miked when the layer is `far` (too much detail and no room) or vice versa.
- Processing artefacts: noise-reduction "underwater" swirl, MP3-style band-limiting at 16 kHz.

## Usable regions (continuous assets)

On a bed, `segments` mark the stretches the engine may play, not phrases. Use them to skip a gain step (fs-583979 at 80 s), a storm passing (fs-577568 before 240 s), a busier opening scene (fs-414098 before 55 s), a machine tone (fs-583979 at 200–240 s) or later loops of a looped upload. Measure hum and tones inside the regions: fs-690705 was 48 % below 150 Hz overall but 56–74 % in its usable regions.

## Segments

`--segments auto` marks runs of frames ≥ 10 dB above the noise floor, merges gaps under 0.4 s, drops runs under 0.3 s, and pads 0.15 s. Then edit by hand:
- Split segments that contain two different phrases if you want more variants.
- Delete segments with overlapping other sounds.
- The renderer fades segment edges (8 ms), so cut points need not be at zero crossings.

## Tag vocabulary

Use lowercase, hyphenated tags. Always include at least one from each group that applies.

| Group | Tags |
|---|---|
| Content | `rain`, `drips`, `trickle`, `stream`, `waves`, `wind`, `leaves`, `rustle`, `birdsong`, `call`, `ambience` |
| Species | common name + scientific (`robin`, `erithacus-rubecula`) |
| Place | `forest`, `woodland`, `pine`, `coast`, `shingle`, `sand`, `tent`, `canvas` |
| Perspective | `close`, `mid`, `distant`, `stereo`, `mono` |
| Condition | `after-rain`, `calm`, `quiet`, `night` |
| Exclusion helpers | `dawn-chorus`, `multiple-species`, `traffic`, `voices`, `storm`, `thunder` (tag them when present so searches can exclude them) |
