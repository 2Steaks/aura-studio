---
name: field-recording-curator
description: Finds, vets and catalogues authentic field recordings for soundscapes - checks licence, technical quality and species, cuts usable segments, and adds them to the asset catalogue so recording layers can render. Use when a render report says a recording layer was skipped ("no matching licensed asset"), when someone supplies recordings to add, or when an existing asset needs re-checking for licence or quality.
license: MIT
metadata:
  phase: "2"
  owns: "assets/catalogue.json (recordings), layers[].source.asset_ids"
---

# Field-recording curator

## Purpose

Real recordings carry the realism synthesis can't: birdsong, distant beds, water on a specific surface. This skill makes sure every recording in the catalogue is **legal to use, technically clean, correctly described, and cut into usable pieces**, so the renderer can pick it up by tags without a human in the loop.

## Responsibilities

- Find candidate recordings for a layer's `source.search` (text, tags, exclude_tags, requirements), or close to a target recording a listener liked (rank by `compare_to_references`).
- Verify licence and attribution; reject anything non-commercial.
- Assess quality: noise floor, clipping, wind/handling noise, background voices or traffic, sample rate, length.
- Verify content: species identity for biophony; substrate for water/waves; no contradicting sounds (rain in an "after rain" bed).
- Ingest with measured metadata; cut event files into segments (one variant each).
- Tag consistently so manifest searches match.
- Pin chosen assets on a layer (`asset_ids`) when the arranger wants specific material.

## Required knowledge

**Licences.** Accept `CC0`, `CC-BY` (attribution + source URL recorded), `owned`, `licensed`. Never accept NC (non-commercial) or ND variants; the catalogue tool refuses them. Freesound mixes CC0, CC-BY and CC-BY-NC per sound: check each one. xeno-canto is mostly CC-BY-NC-SA, so usually unusable for a commercial product. Other free sources, and what each licence allows: [references/sources.md](references/sources.md) (ADR-034).

**What "good" means for ambience** (more in [references/quality-and-tagging.md](references/quality-and-tagging.md)):
- Beds: long (≥ 4 min for 5-minute pieces), steady, noise floor ≤ -70 dBFS, no distinctive events that will be recognised on repeat (a dog bark baked into a bed ruins it).
- A bed is heard for minutes, so its *own* events count against it: an insect buzz or one loud bird made a technically clean bed "too busy" (ab-005). Prefer one recording a listener loves over a pool of passable ones; the engine can play one take straight through (`continuity.order: sequential`).
- Events: isolated phrases with clean tails, little background, ≥ 5 distinct segments per asset where possible.
- Low-frequency energy far above the rest usually means mic wind or handling (the tool flags `wind-noise`).

**Intake traps that passed every old check** (each was heard by a listener first; the tool now flags most of them, see the reference):
- **Hum / traffic**: > 55 % of energy below 150 Hz (`hum`), or rumble still filling 150–400 Hz after a 150 Hz high-pass (traffic). Whole-file averages can hide it; measure the usable regions.
- **Machine tone**: a harmonic series (750/1500/2250 Hz…) heard as "whirring", sometimes for only 40 s (`machine-tone`, persistent across 20 s windows).
- **Phasey stereo**: negative left/right correlation (−0.30) plus lots of top end was heard as "static".
- **Looped uploads**: a 21-minute file was one 216 s clip six times (envelope correlation 0.82 at the loop length). Use the first pass only (`looped-upload`); if that pass is shorter than the bed needs, play it sequentially or pair it with another take. `catalogue add` checks loops on the audio (50 ms frames); given only a 10 s loudness profile, compare the profile with itself shifted by each candidate period.
- **Titles and descriptions**: "+distant highway traffic", "hum" were in the uploader's text. Read it before downloading.
- **Gain steps and storms**: mark usable regions (`segments` on a continuous asset) around jumps, thunder and fade-outs.

**Tags are the contract.** The resolver matches when every tag in `search.tags` is on the asset and none of `exclude_tags` are. Use the vocabulary in the reference; add the scientific name as a tag (`erithacus-rubecula`) and in `species`.

## Inputs and outputs

**Input:** a render report listing skipped layers and their `search` blocks, or files supplied by a person, or a Freesound/other library query.

**Output:**
- New entries in `assets/catalogue.json` via the CLI (file copied under `assets/<origin>/`, sha256, measured technical metadata, licence, tags, segments, quality issues).
- Optionally `asset_ids` pinned on a layer (tell the arranger; it owns layers).
- A short note per rejected candidate (why), so nobody re-checks it.

## Workflow

1. **Read the gap.** From the render report (`missing_layers`, `skipped` reasons), list each layer's `search.text`, `tags`, `exclude_tags`, `requirements`.
2. **Search.** For Freesound, `FREESOUND_API_KEY=... python -m soundscape freesound fetch <manifest> --dry-run` lists usable candidates per gap (CC0/CC-BY, sample rate, duration, by rating); automatic picks favour well-rated *soundscapes*, so for event layers listen first and catalogue chosen sounds with `--layer <id> --ids 123,456`. Drop `--dry-run` to download and catalogue automatic picks (previews unless `FREESOUND_OAUTH_TOKEN` is set; previews are tagged `freesound-preview` and flagged `lossy-preview`). Freesound refuses some cloud IPs and rate-limits busy keys (403 after many calls in a session); space requests out, prefer one long good recording over many downloads, and record rejected IDs so nobody fetches them twice. For animal calls, `python -m soundscape inaturalist fetch <manifest> --dry-run` (no key) searches research-grade iNaturalist observations of the species named by a `genus-species` tag, keeping CC0/CC-BY sounds; pick with `--layer <id> --ids <observation ids>`. Mostly phone recordings: expect to reject many. For people's own recordings, ask for provenance and licence.
3. **Screen** each candidate by its metadata and preview: licence, length, sample rate, obvious contamination. Keep 3–5 per layer.
4. **Ingest:**
   ```bash
   python -m soundscape catalogue add robin_01.wav --id robin-01 \
     --tags robin,erithacus-rubecula,birdsong,distant --licence CC-BY \
     --attribution "Name (Freesound user)" --source-url https://freesound.org/s/12345/ \
     --species "Erithacus rubecula" --segments auto
   ```
5. **Review the measurements** printed back: noise floor, true peak, issues (`hum`, `machine-tone`, `wind-noise`, `looped-upload`), segment count. For beds also check stereo correlation and the 10 s loudness profile; mark usable regions around jumps. Write findings into `quality.notes` and flags into `quality.issues`, with the evidence (numbers, test id). Remove segments that contain other species or handling noise (edit the entry; keep `sha256` unchanged since the file is unchanged).
6. **Check resolution:** `python -m soundscape render <manifest> -o /tmp/t.wav --duration 60`; the layer should no longer be in "not rendered".
7. **Listen** to the rendered layer in context (or ask a human to). Technical checks don't catch "that's a blackbird alarm call, not song".

## Tools and dependencies

- `python -m soundscape catalogue add|check` (this repo): copies, hashes, measures (loudness, true peak, noise floor, clipping, low-frequency wind, hum, machine tones), detects segments. `catalogue check --strict` fails when a bed in an example uses a recording flagged for hum, machine tone, wind, traffic or voices (hum is ignored when the layer high-passes at ≥ 150 Hz).
- `python -m soundscape freesound fetch` (needs `FREESOUND_API_KEY` in the environment, never in files). Not required: the skill works with any supplied files.
- Audio files are never committed: the catalogue pins each one by sha256 and `python -m soundscape catalogue fetch` re-downloads it. Freesound and iNaturalist assets re-download automatically; nothing else does, so don't catalogue recordings from other sites (people's own recordings excepted: say they can't be fetched).
- `python -m soundscape render ... --report` to confirm a layer now resolves.

## Quality gates

- [ ] Licence is CC0/CC-BY/owned/licensed; CC-BY has attribution and URL.
- [ ] `catalogue check` passes (schema, files present, hashes match).
- [ ] No `clipping`; `wind-noise` and `handling-noise` only if the use is masked (explain in description).
- [ ] Beds: no `hum` (unless high-passed ≥ 150 Hz with traffic ruled out), no `machine-tone` in the usable regions, stereo correlation not negative, not a looped upload (or only its first pass), uploader text read.
- [ ] Meets the layer's `requirements` (sample rate, duration, noise floor).
- [ ] With a reference soundtrack (`brief.reference`): `python -m soundscape soundtrack compare <file> --id <id> --asset` is not COPY. Find the same kind of sound, never the soundtrack's own recording (ADR-029).
- [ ] Species/content verified by listening, not by the uploader's title alone.
- [ ] Event assets have segments; each segment is one clean phrase or event.
- [ ] Tags include every tag the target layer searches for.

## Examples

**Gap:** woodland render skipped `event-robin` (search tags `robin, erithacus-rubecula, birdsong`; excludes `dawn-chorus, multiple-species`; requires CC0/CC-BY/owned, ≥ 48 kHz, noise floor ≤ -60 dBFS).

**Good candidate:** 90 s CC0 recording of one robin, 48 kHz, noise floor -68 dBFS, auto-segmented into 11 phrases. Tags `robin, erithacus-rubecula, birdsong, distant, woodland`.

**Rejected:** a 3-minute "robin" recording that's actually a dawn chorus with a robin in it (fails `exclude_tags` intent, and a wren is louder than the robin); a CC-BY-NC robin (licence).

## Evaluation criteria

1. **Resolution rate:** share of recording layers that render from catalogue assets.
2. **Licence error rate:** zero assets with unusable or unrecorded licences (audit).
3. **Rejection precision:** listener review finds no contaminated segments in accepted assets, and no listener complaint (hum, whirring, static, buzz) traces back to an accepted bed.
4. **Downstream:** fidelity scores for recording-backed layers in Phase 4 listening tests.

## Delegation guidance

- Nothing usable exists or can be licensed → **generative-audio-designer** (if the sound type allows it; never for animal voices) or **procedural-audio-designer** (for physical sounds). Tell the **composition-arranger**, who may change the layer's method or drop it.
- Asset is fine but sits wrong in the mix (too bright, too loud) → **audio-mixing-mastering**, not a different recording.
- Species/plausibility doubts (is this bird right for the region?) → **environment-designer**.
