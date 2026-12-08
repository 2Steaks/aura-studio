# Architecture

## Shape

```
user request
    │
    ▼
aura-studio ──► brief, mood, duration, quality
    │
    ├─► environment-designer ──► environment, time_and_weather
    │
    ├─► composition-arranger ──► layers, evolution, mix
    │
    ▼
composition manifest (JSON, schema-validated)       ◄── Phase 1 ends here
    │
    ▼  Phase 2+
production skills (curator / procedural / generative) fill assets
    │
    ▼
deterministic render engine ──► audio ──► quality engineer ──► director review
```

Creative intelligence produces a **plan**; a deterministic engine executes it. The LLM never schedules playback events.

## Section ownership

The manifest is shared; each section has exactly one owner. Others send notes to the owner rather than editing.

| Section | Owner | May refine later |
|---|---|---|
| brief, mood, duration, seed, quality, status, reviews | aura-studio | preference-learner (inputs only) |
| environment, time_and_weather | environment-designer | none |
| layers (roles, timing, space, variation, triggers) | composition-arranger | generative-audio-engineer (scheduling semantics) |
| layers[].source | composition-arranger (method + requirements) | curator / procedural / generative designers (assets, parameters) |
| layers[].processing, mix | composition-arranger (intent) | audio-mixing-mastering |
| evolution | composition-arranger | none |

## Decisions (ADR-lite)

### ADR-001 One manifest, filled progressively
**Decision:** a single versioned JSON document, sections filled by different skills, rather than separate brief/environment/plan files.
**Why:** one artefact to validate, review, diff and render. Ownership table prevents edit collisions.
**Trade-off:** all sections are required for a complete manifest; `validate --partial` (S01.1) checks an in-progress one: missing sections allowed, present sections fully checked.

### ADR-002 Scaper-compatible distributions
**Decision:** all random parameters are `number | {dist: const|choose|uniform|normal|truncnorm}`.
**Why:** Scaper/dScaper is the strongest existing soundscape-synthesis library and the likely S06 renderer; same semantics means no translation loss. Object form is easier for LLMs to write correctly than tuples.

### ADR-003 Schema for shape, code for meaning
**Decision:** JSON Schema 2020-12 enforces structure; a Python semantic pass enforces cross-references, ranges, ordering and craft heuristics (warnings).
**Why:** schemas can't check "this layer refers to an existing source" or "phases don't overlap". Warnings encode sound-design rules (accent rate, unique material) that should be justified, not forbidden.

### ADR-004 Requirements, not providers
**Decision:** sources declare what material must satisfy (licence, sample rate, duration, noise floor) plus ordered fallbacks; provider names are optional hints.
**Why:** handoff requires interchangeable production methods and no hard dependency on any generative provider.

### ADR-005 Explicit causality (`triggers`)
**Decision:** layers can trigger events in other intermittent layers with probability, delay and count.
**Why:** cause and effect (gust → drips) is a large realism win that independent random layers can't express. Not in Scaper; the S06 renderer must implement it as a pre-pass that expands triggers into events.

### ADR-006 Exclusions are first-class
**Decision:** `environment.exclusions` lists deliberately absent sounds with reasons.
**Why:** most realism failures from generators are plausible-but-wrong additions. Writing them down makes the reasoning reviewable and testable.

### ADR-007 Skills follow the open Agent Skills spec
**Decision:** SKILL.md with `name`/`description` frontmatter, `references/` for depth, body < 500 lines, one CLI as the only tool.
**Why:** portable across Claude Code, other agents and custom orchestrators; no framework lock-in.

### ADR-008 DSP stack: scipy + numpy + pyloudnorm, not pedalboard
**Decision:** filters, EQ (RBJ biquads), convolution reverb, panning and limiting are written on scipy/numpy (BSD); loudness via pyloudnorm (MIT, ITU-R BS.1770). WAV I/O via soundfile (BSD).
**Why:** pedalboard is GPLv3, which would force the whole product open-source if shipped. Everything Phase 2 needs is a few hundred lines on permissive libraries. Revisit if we need VST3 hosting.
**Generative providers:** none wired yet. Stable Audio Open's licence caps commercial use at $1M annual revenue; any provider goes behind `GenerativeProvider` and records its terms in the asset's `licence.terms_note`.

### ADR-009 Reduced-variance event counts
**Decision:** intermittent layers draw their event count close to the expected count (std = 0.35 x Poisson) and place onsets randomly along the planned rate curve, rejecting onsets closer than `min_gap_s`.
**Why:** true Poisson at low rates is too erratic for a 5-minute piece: in testing, the reference woodland got 0-1 robin phrases on some seeds against a plan of ~6. Placement stays random; density now matches what the arranger wrote.

### ADR-010 Own event compiler, Scaper-compatible semantics
**Decision:** render from our own timeline compiler rather than calling Scaper.
**Why:** the reference project needs triggers, evolution automation, spatial position/movement, overlap rules and continuous procedural layers; Scaper does none of these and needs files on disk for every event. We keep Scaper's distribution semantics (ADR-002) and the timeline JSON can be exported to Scaper/JAMS later if useful for dataset work.

### ADR-011 Gain reference convention
**Decision:** `level.gain_db` is relative to a fixed reference per kind: continuous material at 0 dB = -20 dBFS RMS; event material at 0 dB = 0 dBFS peak. The master is then loudness-normalised to `mix.target_integrated_lufs`.
**Why:** gives arranger numbers a fixed meaning across sources. Event-vs-bed prominence is roughly `gain_event - gain_bed + 20` dB (peak over bed RMS).

### ADR-012 Render, measure, revise
**Decision:** every render produces a report (which method rendered each layer, what was skipped and why, measured checks). Arranger changes cite measurements in `provenance.reviews`.
**Why:** the woodland went from rev 2 to rev 4 this way; see its review notes.

### ADR-013 Binaural via a structural HRTF model
**Decision:** headphone output uses the Brown & Duda (1998) structural model (head-shadow filter, Woodworth ITD, five pinna echoes) to build HRIRs on the fly, power-normalised per direction. Moving sources use 50 %-overlap Hann blocks with per-block HRIRs.
**Why:** no data download or licence, smooth in angle (no interpolation artefacts for moving gusts), and it makes elevation audible. `hrir()` is the single swap point for a measured SOFA set later (e.g. via `sofar`).
**Trade-off:** generic head, so front/back and elevation cues are weaker than with measured or personalised HRTFs.

### ADR-014 Click detection that tolerates intended transients
**Decision:** a click is a 1 ms bin that is (a) 24 dB above the local 50 ms median in the top band under the master lowpass, (b) above -62 dBFS there, (c) spectrally flat (high-band excess within 24 dB of mid-band excess), and (d) not within 130 ms after a planned event onset (covers early reflections). Not measured below ~9 kHz top band (low sample rates, dark masters).
**Why:** the obvious detectors flag every drip. Tuned on the three fixed examples plus long streams: 0 false positives; 3-sample impulses at -34 dBFS found 20/20, at -40 dBFS 16/20. Building it exposed real defects, all fixed: instant onsets in the models, the limiter's attack, and a full-band reverb tail that turned soft transients into bright splashes (the synthetic IR is now low-passed by absorption: 8/11/14 kHz).

### ADR-015 Stateless windowed rendering
**Decision:** the engine renders any time window [t0, t1) from the manifest, seed and assets alone. Windows render over [t0 − (reverb length + 1 s), t1 + 10 ms] and are sliced; events are found by a lookback; continuous layers are 60 s segments seeded by index and joined by 4 s equal-power crossfades (10 s and eased since ab-003; sample-exact for sequential takes, ADR-024); drift curves live on an absolute time grid.
**Why:** endless playback with bounded memory, exact seek/resume, and one code path for fixed and endless pieces. Verified: windowed output equals one-shot output to ~1e-13; resume is bit-exact.
**Cost:** ~10 % extra work per 30 s window (pre-roll); fixed renders changed slightly because continuous layers are now segmented.

### ADR-016 Endless cycles and calibrated loudness
**Decision:** an endless manifest's evolution is one cycle; each cycle compiles its own timeline (cycle index in RNG keys). Loudness is calibrated once (first ≤ 300 s) to a constant gain; only the true-peak limiter runs continuously.
**Why:** structure from the arranger, detail never repeating; no AGC pumping. The validator warns when a cycle doesn't end at its start values.

### ADR-017 Role-staggered transitions
**Decision:** handing from piece A to B over D seconds: A's events/accents fade out over the first half, textures in the middle, beds last; B's beds fade in first, textures in the middle, events last. Equal-power, each piece at its own calibrated gain, peak ceiling = the stricter of the two.
**Why:** a plain crossfade sounds like two recordings overlapping; real places change their foreground first and their atmosphere last.

### ADR-018 Repetition scan on band envelopes
**Decision:** detect reused material by normalised cross-correlation of detrended 20 ms log-envelopes in three bands, ≥ 30 s apart, computed incrementally during streaming (no audio kept).
**Why:** spectra of steady textures are always similar (useless for loop detection); the fine temporal pattern of events is what listeners recognise. Independent material scores ~0.3–0.5; reused passages ~0.9+ even with other sounds on top.

### ADR-019 Judge renders against the range of several real recordings
**Decision:** a reference library per scene (≥ 2 real recordings, never used as layer sources); a render is flagged only where a level-independent feature (octave balance, onset rate, envelope modulation, stereo correlation, LRA) falls outside the references' range plus a margin.
**Why:** two real "wood after rain" recordings differed by up to 29 dB per octave band. One reference would make every difference look like an error.

### ADR-020 Blind, level-matched A/B tests as a static page
**Decision:** A/B tests are built from a JSON spec into MP3 clips with opaque names, a self-contained listening page (results copied back as JSON) and a private key. Pairs are matched to the quieter clip after peak limiting. Analysis uses exact binomial tests.
**Why:** no server or accounts needed; works on a phone; "louder is better" and label bias removed by construction.

### ADR-021 Phrase pools and near-repeat policy
**Decision:** recorded event phrases are drawn from each layer's whole pool (all assets × segments), never reusing a phrase until about half the pool has played. Streams fail on reuse within 120 s; reuse further apart is reported.
**Why:** the first real-bird stream showed the engine only ever used 10 phrases per bird. Real birds repeat phrase types; what gives a recording away is hearing the same take again soon.

### ADR-022 Audio regression benchmarks
**Decision:** fixed 120 s renders of each example are measured and compared with committed baselines (tolerances per metric; any check going pass → fail; newly missing layers; reference fit dropping). Intended changes are accepted with `benchmark --update` and reviewed as a diff.
**Why:** model/engine/mix changes are easy to make and hard to hear in review.

### ADR-023 Recordings first; thresholds from references
**Decision:** scenes are built from field recordings (beds, textures, animal voices). Synthesis stays in the engine, tested via a frozen fixture (`tests/fixtures/woodland-synthetic.json`), and is used only to fill gaps that pass a listening test. Quality thresholds that judge "naturalness" (10 s jumps, loudness range) are calibrated from the scene's reference recordings, not set by hand. Click detection on recordings looks only where the engine edits (synthesised layers, phrase cuts, segment joins). Continuous recordings can be limited to curator-marked usable regions.
**Why:** ab-001: the listener identified the real recording in both trials and rated synthesised renders 1/5 although they passed most checks; real recordings fail the hand-set thresholds (10 s jumps 4.4–7.2 LU vs limit 3; LRA 15–18 vs 8; 7–22 natural "clicks"). Rev 7 woodland: 94 % of reference features inside the real range (was 76 %).
### ADR-024 Sequential playback for a single loved take
**Decision:** continuous recording layers can set `continuity.order: "sequential"`: the take plays straight through in back-to-back 70 s slices and wraps only after a full pass. Default stays `random` (regions picked at random, avoiding recent ones).
**Why:** ab-005: the listener singled out one real recording (fs-277466, 285 s) as the sound he wants. As the only bed, random picking produced 38 near repeats in 30 minutes; sequential produces none and halves the loop-point jump (0.52 → 0.26 LU). Using it retires it as a reference (a reference must never be inside the render it judges).
### ADR-025 Listener preferences live outside the skill
**Decision:** each listener's tastes are one JSON file in `~/.soundscape/preferences/` (schema `preferences.schema.json`), never inside the skill folder. Each preference quotes the listener, has one rule from a small vocabulary, evidence for and against, and a status (active / tentative / retired). `prefs apply` turns active rules into manifest changes (ceilings, not offsets, so it is idempotent), reports tentative ones only when they would change something, and sends changed pieces back to `review`.
**Why:** the skill is distributable: installs can be read-only and updates replace the folder. Seven listening rounds on one listener produced tastes ("gentle", "occasional droplet", "no mechanical noise") that took five rounds to learn by hand.

### ADR-026 Engine decisions are exported as a plan, versioned
**Decision:** `python -m soundscape plan <manifest> --from A --to B` writes every decision the engine makes for that range (`soundscape-plan/1`): segment asset, region, order, offset in frames, contiguity and RMS gain; drift period and points; placement; gain automation; events and their phrases. It calls the renderer's own methods (`_segment_plan`, `_recording_choice`, `_drift_point`, `_placement`, `events_between`, `_phrase_for`); a test instruments `render_window` and checks the plan against what it used. `ENGINE_DECISIONS_VERSION` in `engine.py` goes up with any change to a decision (a draw added, reordered or removed; a constant changed).
**Why:** AURA plays pieces with a TypeScript port of these decisions (its ADR 0027) and holds the port to plan fixtures, value for value. The version makes a change here fail AURA's conformance test until the port follows, instead of drifting unheard. Generate fixtures on arm64, as the renders are: numpy fuses `uniform`'s `low + range * x` into one rounding there and not on x86-64, a last-bit difference that breaks an exact test.

### ADR-027 Audio is never committed; catalogues pin it by hash
**Decision:** git holds what the skills produce (manifests, catalogues, reports), never audio. Each catalogue entry pins its file by sha256 and names its source (`licence.source_url`); `python -m soundscape catalogue fetch` fills the gitignored cache from Freesound (previews with `FREESOUND_API_KEY`, originals with `FREESOUND_OAUTH_TOKEN`) and keeps a download only if its hash matches. Originals are cached exactly as Freesound serves them, untrimmed and unconverted; regions in the catalogue select what is used. Tests that render recordings are marked `needs_audio` and skip when the cache is empty.
**Why:** the repo's job is the manifest; apps import pieces and bring their own encoded audio (AURA does it in a build-time import). Committed audio had grown to 242 MB of previews, and originals run to hundreds of MB each. Pinning by hash keeps renders reproducible without storing the bytes. **Cost:** a fresh clone renders nothing until it fetches; recordings with no Freesound source (a person's own) need a home outside git before they can be shared.

### ADR-028 Composed music plays as one sequential take that wraps on itself
**Decision:** a melodic layer (a beat, a motif, a drone) is composed and rendered with the music-production skill (`/music-skill`), never synthesised by this engine. It enters the catalogue as `origin: "composed"`, licence `owned`, with a `composition` record naming its project folder (compose.py, song.json: text, committed under `assets/composed/<id>/`). Its loop must last a whole multiple of `SEGMENT_S` (60 s; at 72 BPM in 4/4, 270 bars = 900 s), and the endless cycle a multiple of the loop. `python -m soundscape music fit loop.wav -o take.wav` stretches the rendered loop to that exact length (a MIDI tempo is whole microseconds per beat: 72 BPM plays at 72.000029, 17 samples short over 900 s; the stretch is 0.0007 cents) and appends the loop's own first `SEGMENT_XFADE_S` (10 s). The layer is continuous, `order: "sequential"`, one pinned asset, no gain drift. The engine treats such a take's wrap as contiguous (complementary fades, like its interior joins), so the music continues sample-exactly; `ENGINE_DECISIONS_VERSION` 2. `catalogue check` fails a composed layer that breaks any of these rules, its file length read to the frame.
**Why:** sequential slices start every 60 s and are 70 s long, so a take of one loop plus its head ends its last slice on exactly the audio the wrap crossfades into; any other length cuts the music off its bar line once per pass. The wrap had been an equal-power crossfade, right for two different moments of a field recording, but for identical audio it adds 3 dB for 10 s (measured: +3.0 dB at 120-128 s on a 120 s loop). Made for the whale-beach-lofi piece (2026-12-05). **Cost:** the AURA port must follow version 2. Composed audio has no Freesound source, so `catalogue fetch` cannot restore it: render the project again (renders need not be bit-identical across machines, so its hash may change) or copy the file.

### ADR-029 Replicate a soundtrack without copying it
**Decision:** a person can supply a soundtrack (a local file) to replicate. `python -m soundscape soundtrack analyse` measures what can't be owned: loudness and its curve, spectrum, width, event rates, sections (novelty on band levels and chroma), layer hints per section, and the music's tempo, key and mode. The profile lives in `~/.soundscape/soundtracks/<id>/` with a spectrogram; the manifest keeps only `brief.reference` (id, sha256, closeness). The soundtrack's audio is never catalogued, rendered from or committed. The piece is built from different recordings and fresh composition by the usual skills (soundtrack-analyst briefs them), then `soundtrack compare` scores it twice: character against the profile (meant to be close) and copying (meant to be far). Copying is *audio similarity* (20 s patches of detrended envelopes in five bands, the best band, cross-correlated anywhere in the reference; COPY at 0.7, REVIEW at 0.6) and *melody/harmony similarity* (16 s chroma windows with the key's average removed, 12 transpositions; COPY at 0.85, REVIEW at 0.7). Candidate recordings are checked the same way (`--asset`) before they are catalogued for the piece.
**Why:** a close soundalike may follow structure and movement, but not reuse audio, melodies or a recognisable chord sequence. The checks are calibrated (2026-12-06) on a 10-minute test soundtrack (the whale render under the lo-fi draft): the soundtrack, its nature layers alone and the beat all score COPY (audio 0.95-1.0); the beat's first draft, the same chords re-voiced, scores 0.86 on harmony; takes mixed into it score 0.73-0.82 raw; independent takes 0.38-0.55, an independent progression 0.39 harmony. Music is told from animal song by key fit over 8 s (music >= 0.77 even under rain and surf, nature <= 0.56) and chords held over 2 s. **Limits:** one test soundtrack; thresholds provisional. A take used only briefly can be missed (fs-399609: 0.535). A steady pulse near the reference's tempo raises audio similarity (an independent sine progression: 0.58), so same-tempo music may reach REVIEW, which sends it to a person. Hints can't tell rain from surf fizz, miss gentle surf, and can't hear calls under music: the spectrogram is part of the method.

### ADR-030 Use-context defaults name their evidence, graded
**Decision:** each use context with a research base has a research skill (focus-research, which covers ADHD; sleep-research; relaxation-research; meditation-research). Each keeps its findings in `references/evidence.md` with the study, sample, effect, limits, a link and the date checked, graded A (consistent meta-analyses or randomised studies), B (agreement with caveats), C (small, unreplicated or interested-funder), D (inconsistent or null), or Craft (no research found). The director consults the skill for a brief and records its notes as "per <skill> (grade): …" so every evidence-based choice can be traced; craft stays labelled craft. A listener's taste outranks the averages, with any conflict noted once. Nothing in these skills supplies listener-facing claims: the research informs design only (AURA's `CLAIM_WORDS` agree). Background and immersion get none: they are about listening pleasure, judged by listening tests.
**Why:** the use-context table was craft with one-line reasons and no sources (2026-12-08). Checking it found real support (no transients in sleep; no lyrics for focus; music and nature for relaxation), a conflict (focus's "unpredictable detail" is a changing-state sound that costs reading and memory), and a new harm signal (continuous pink noise cut REM sleep, Basner et al. 2026). **Limits:** citations checked against publisher or PubMed pages, not every full text; grades are this repo's judgement; the evidence moves, so each file carries its check date.

### ADR-031 This repo is AURA's studio; the director is aura-studio
**Decision:** everything the AURA app plays is designed, made, checked and signed off here; AURA only imports the result (its `npm run import-piece`, `compare-piece`, `upload-pieces`). The entry skill, formerly soundscape-director, is `aura-studio`: it asks the category first (ADR-030) and ends by handing the approved manifest to AURA's import. Records made before 2026-12-08 keep the name `soundscape-director` (reviews, contributors, listening tests): they say who did what then.
**Why:** the owner (2026-12-08): "the whole point of this repo is to be paired with the Aura app. The Aura app is only meant to ingest what's produced." Two skills called aura-studio, one per repo, had been making pieces in both places.

### ADR-032 A piece reaches AURA as one zip
**Decision:** `python -m soundscape aura export <manifest>` packs an approved piece (or, with `--draft`, one in review, for development only) into `dist/<id>.aura.zip`, format `soundscape-aura-package/1`: `package.json` (piece, revision, status, engine decisions version, sample rate, loudness calibration, the manifest's `aura` block, credits, an index), `manifest.json`, `catalogue.json` (the entries it plays, with `frames`), `recordings/<id>.flac` (each recording whole at the manifest's rate, 24-bit, with the `region` it plays), `plans/*.plan.json` (every engine decision for [0, 3600) s and around the first cycle wrap, at the piece's seed and seed 7) and `reference/*.flac` (this engine's render of 120 s from 1000 s, whole and per layer, calibrated, before any limiter). A Nature grid source (AURA ADR 0029) carries only `{"kind": "nature-source", "source": <grid id>}` and must be called `nature-<source>`: it has no tile, words or sliders. Otherwise the manifest's `aura` block (category, title, description, icon, icon brief, slider labels, bed) is chosen with the owner at sign-off and checked by `validate --profile aura` (lengths, claim words in step with AURA's `CLAIM_WORDS`, labels on continuous layers, category against the use context). The export refuses what AURA can't take: not approved, AURA-profile warnings, lossy previews, unshippable licences, takes shorter than a segment, recordings not cached or not matching their hash. `dist/` is gitignored.
**Why:** AURA only ingests (ADR-031). Its import read this repo's working tree, cache, Python engine and validator, and asked the owner for words at import; a zip makes the hand-over one file, signed off once, with everything AURA's import, conformance fixtures and comparison need, and lets AURA's import be deterministic. AURA's own player format (MP3 chunks, encoder delay) stays in AURA: the package carries lossless audio. **Cost:** packages are large (Conveyor Garland: 54 MB); AURA's import must be rewritten to read them (it waits on that repo's in-progress work).

### ADR-033 Material for AURA's own engine is made here too
**Decision:** the tools that make what AURA's built-in engine plays (the beat's recorded hits, `tools/aura/beat-samples/`; recorded sets for recipes' recorded lanes, `tools/aura/recorded/`) and the nature designs once compiled in AURA (`tools/aura/drafts/`, references only) moved here from AURA's `tools/` and `soundscapes/drafts/` (2026-12-08, AURA ADR 0030). They write into an AURA checkout (`AURA_ROOT`, else `../aura`); what they write is committed there.
**Why:** ADR-031: AURA only imports. These outputs aren't pieces, so they don't travel as packages yet. **Next:** a package kind for them if they change often.

### ADR-034 iNaturalist for animal calls; no hand-downloaded sources
**Decision:** `inaturalist fetch` searches research-grade observations of the species a layer's `genus-species` tag names (resolved to a taxon id first), keeps CC0/CC-BY sounds, and `catalogue fetch` re-downloads them by observation; AAC uploads are decoded to WAV with FFmpeg (the WAV is what the hash pins) and flagged `lossy-original`. Every source must download automatically: nothing is fetched by hand. Sources and their limits: `skills/field-recording-curator/references/sources.md`.
**Why:** Freesound is thin for clean single-species calls and rate-limits busy keys; iNaturalist has an API, a licence filter and community-checked species. The owner (2026-12-08): "i dont want anything by hand", which rules out BigSoundBank (CC0, but robots.txt forbids automated audio downloads) and Sonniss GDC bundles (bundle downloads; also no standalone redistribution, no AI training). BBC Sound Effects (non-commercial), xeno-canto (mostly NC) and creator-licensed libraries (Epidemic, Artlist) were ruled out on licence.

## Known limitations

- **Recordings:** woodland, endless woodland and rain are recordings-only. Every recording the three signed-off pieces use is now a Freesound original (2026-12-04; fs-583979's upload is itself an MP3, `lossy-original`); the rest of the catalogue is still previews (lossy). Audio is fetched, not committed (ADR-027). Ocean still renders only its synthesised swell. Rain is 2 dB darker at 4 kHz and narrower than the tent references (71 % of features inside range); awaiting ab-003.
- **Woodland reference gap:** fs-277466 moved from reference to bed (ADR-024); the remaining woodland reference (ref-554417) is weak (traffic). Find a new independent after-rain reference before the next real-vs-render test.
- **Looped uploads:** fs-554674 is a 216 s clip looped six times; only its first pass is used (`looped-upload` issue, 0-216 s region). Check long uploads for loops before cataloguing.
- **Review sign-off:** woodland, endless woodland and rain now carry Ben's approval. Ocean (and older revisions) carry approvals written by the agent in the director role; new revisions go to `review` until a person signs off.
- **Stereo:** azimuth via equal-power pan + ITD; rear sources fold forward (slightly darkened); elevation ignored. **Binaural** (`--binaural` or `channels: binaural`) uses a generic structural HRTF (ADR-013); mixes need tuning per output (woodland binaural: gusts 2 dB less audible).
- Implemented procedural models: `drip.leaf-impact`, `drip.resonant-plop`, `drip.membrane-thud`, `drip.granular-cloud`, `wind.canopy-gust`, `foliage.rustle`, `water.bubble-stream`, `rain.membrane-patter`, `sea.swell-rumble`, `ambience.pink-noise-bed`.
- `width` evolution and `random-walk` movement are parsed but rendered as static.
- Loudness targets and the 3 LU/s level-change-rate limit are provisional until calibrated on reference recordings (S10).
- No generative provider adapter yet (interface only).
- Rendering is single-threaded, ~8–10x real time at 48 kHz stereo on 2 cores. A real-time host (app/audio worklet) that consumes `Player.read()` blocks isn't built yet.
- **iNaturalist (ADR-034):** mostly phone recordings (the first live picks were all flagged wind-noise or hum); AAC ones are pinned as FFmpeg's decode, so a different FFmpeg could change the hash.
- Freesound previews only: lossy, some band-limited. Swap for originals before release (`freesound login` gets the OAuth token originals need).
- **Soundtrack references (ADR-029):** thresholds calibrated on one test soundtrack; confirm on a real one before relying on CLEAR. Layer hints are evidence for a person or agent reading the spectrogram, not a classifier.
- **Composed music (ADR-028):** one piece uses it, `warm-chords-birdsong` (cedar-mill-morning, a 240 s loop; draft, not listened to yet). A loop whose last phrase is louder than its first fails the stream's `cycle_seam_excess_lu` once the other layers are quiet: balance the loop's ends in the composition, not in the manifest. Intake skips hum, wind, machine-tone and looped-upload on composed takes (a held chord is a steady harmonic series). `music_join_off_grid_ms` in a manifest is not measured by `analyse`; `catalogue check` enforces the rules that keep joins on the loop's start instead. Composed audio can't be fetched: re-render its project or copy the file.
- Open listening decision: in the sparser endless woodland, audible gust swells move 10 s loudness by ~4 LU (limit 3). See its review notes.
