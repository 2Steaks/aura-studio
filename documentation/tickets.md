# Tickets

## Done (Phase 1, awaiting review)

### S01 Composition manifest schema ✅
- Deliverable: `schemas/composition.schema.json`, `soundscape/manifest.py`, CLI `python -m soundscape validate`.
- Acceptance:
  - [x] Schema is valid JSON Schema 2020-12 (test).
  - [x] Covers environment, time/weather, mood, layers, source method, roles, distance/position, density, timing, variation, mix, evolution, quality.
  - [x] Supports recording, procedural, generative and hybrid (no nested hybrids).
  - [x] Semantic errors for dangling refs, impossible distributions, phase overlap/overrun, role/behaviour mismatch, unapproved "approved" status.
  - [x] Craft warnings (accent rate, unique material, zone/distance, licence, constant rates).
  - [x] `--json` output for agents; non-zero exit on failure.

### S02 soundscape-director ✅
- Deliverable: `skills/soundscape-director/` (+ use-context reference).
- Acceptance: [x] spec-compliant frontmatter; [x] all 10 required sections; [x] owns brief/mood/quality/approval; [x] review checklist maps must_include/must_avoid to layers/checks.

### S03 environment-designer ✅
- Deliverable: `skills/environment-designer/` (+ plausibility checklist, acoustic spaces).
- Acceptance: [x] as above; [x] inventory with plausibility per source; [x] exclusions with reasons.

### S04 composition-arranger ✅
- Deliverable: `skills/composition-arranger/` (+ timing/variation, production methods).
- Acceptance: [x] as above; [x] production-method decision table; [x] triggers and evolution guidance.

### Examples ✅
- `examples/woodland` (reference project, fixed 5 min), `examples/rainfall` (endless, sleep), `examples/ocean` (fixed 10 min, focus). All pass `--strict`. Together they use every source type.

## Done (Phase 2, part 1)

### S05 Audio asset metadata schema ✅
- `schemas/audio-asset.schema.json`, `assets/catalogue.json` (empty), `soundscape/render/assets.py`.
- [x] Provenance, licence (CC-BY requires attribution + URL), technical metadata, loop points, segments (one variant each), quality rating/issues.
- [x] Catalogue load verifies schema, unique ids, file existence and sha256.
- [x] Resolver tries primary source then fallbacks; NC licences never match; reports why each option was skipped.

### S05.1 Licence ADR ✅
- ADR-008: scipy/numpy/pyloudnorm/soundfile (permissive); pedalboard (GPLv3) not used; generative providers behind an interface.

### S06 Basic layer rendering ✅
- `soundscape/render/timeline.py`, `models.py`, `engine.py`; CLI `timeline` and `render`.
- [x] Deterministic: same manifest + seed = bit-identical audio (test). Per-layer RNG streams: adding a layer doesn't change others (test).
- [x] Patterns: poisson, clustered, jittered-periodic; reduced-variance counts (ADR-009); min_gap, max_simultaneous, avoid_overlap_with, no_repeat_within, triggers, evolution (gain, rate, lowpass, reverb send).
- [x] 10 procedural models; recording playback (looping with crossfades, segments) tested with a synthetic catalogued asset.

### S07 Mixing and spatial positioning ✅ (stereo)
- [x] Per-layer HP/LP/EQ, hybrid band splits, gain + drift + automation, equal-power pan + ITD, rear shading, moving sources, width blend.
- [x] Reverb: stereo synthetic IR from the environment (RT60, pre-delay, absorption, early reflections, diffuseness).
- [x] Master filters, tilt, fades, loudness normalisation, true-peak limiting.
- [x] Binaural → S07.1 (below).

### S08 First woodland composition 🟡
- Rendered 5 min (`woodland-after-rain.wav`), manifest rev 4 after three measure-and-revise rounds.
- [x] 9/10 automated checks pass; 1 provisional check fails (level-change-rate 4.4 vs 3 LU/s, at gust onsets).
- [ ] Birds missing: no recordings catalogued.
- [ ] Listening test (3 listeners vs targets) not done.

### S09-lite Audio quality checks 🟡
- `soundscape/render/analysis.py`: integrated/momentary/short-term loudness, LRA, true peak, 10 s jumps, sustained level-change rate, transient ceiling, cycle seam, onset CV (periodicity), bird activity, per-layer event-to-masker ratio from stems. Checks can be scoped to a layer.
- [x] Click detection → S09.1 (below).

## Done (Phase 2, part 2)

### S01.1 Partial validation ✅
- `validate --partial`: missing sections allowed, present sections fully checked; layers without environment rejected. Skills use it mid-pipeline.

### S05.2a Catalogue ingest tool ✅ (unblocks recordings)
- `python -m soundscape catalogue add <file> --id --tags --licence [--segments auto]`: copies, hashes, measures loudness/true peak/noise floor, flags clipping/low sample rate/short/wind noise, auto-detects segments, validates before writing. Refuses NC licences and duplicate ids.

### S07.1 Binaural output ✅
- `soundscape/render/binaural.py` (ADR-013); `render --binaural`. Tests: ILD/ITD direction, elevation changes response, unit power.
- Woodland binaural: 8/10 checks pass; gusts-audible −4.9 (target −4) and provisional level-change-rate fail → per-output mix tuning needed.

### S09.1 Click detector ✅
- ADR-014. 0 false positives, 20/20 injected clicks found across the three examples. Fixed the clicks it exposed (model onsets, limiter attack).

### Skills: Phase 2 ✅
- `field-recording-curator`, `procedural-audio-designer`, `generative-audio-designer`, `audio-mixing-mastering`, each with a reference file and grounded in the tooling above. 7 of 10 skills now exist.

## Done (Phase 3: generative playback)

### P3-1 Stateless windowed rendering ✅ (ADR-015)
### P3-2 Endless cycles, calibrated streaming, seek/resume ✅ (ADR-016)
- `Player`, `stream` CLI (`--state/--resume`), validator cycle-seam warning, `examples/woodland-endless` (15-min cycle).
### P3-3 Organic transitions ✅ (ADR-017)
- `stream --then next.json --at T --transition D`.
### P3-4 Repetition management + long-session monitoring ✅ (ADR-018)
- Recording beds avoid recently used regions; repetition scan; per-window loudness/peaks/clicks; cycle-seam deltas; manifest checks evaluated on streams.
### P3-5 generative-audio-engineer skill ✅ (8 of 10 skills)
### Freesound fetch ✅ (code) / blocked (network)
- `FREESOUND_API_KEY=... python -m soundscape freesound fetch <manifest>`; previews flagged `lossy-preview`. Freesound refuses this environment's IP.
- Bird layers now accept 44.1 kHz (woodland rev 5, endless rev 2).

## Done (Phase 4: quality assurance)

### Real bird recordings ✅
- 8 curated Freesound previews (CC0/CC-BY): 3 robin, 3 blackbird, 2 wood pigeon. `freesound fetch --layer --ids` for curator-chosen sounds; retries for 5xx and cut-off downloads; relaxed search query.
- Woodland rev 6: birds +5 dB after first measured render (-8 to -13 dB under the scene); `birds-audible` check added.

### P4-1 Reference library ✅ (ADR-019)
- `evaluations/reference-library/`: 2 recordings each for woodland after rain, rain on a tent, shingle beach. `profile()`, `compare_to_references()`.
- Findings: renders 30–36 dB short above 12 kHz in every scene; rain far too steady (LRA 1.1 vs 6–8 LU); ocean incomplete.

### P4-2 A/B listening workflow ✅ (ADR-020)
- `abtest build|analyse`; first test ab-001 published (6 trials: 2 real-vs-render, air, gust level, binaural, bird level). Awaiting listeners.

### P4-3 Regression benchmarks ✅ (ADR-022)
- `benchmark [--update]`; baselines for 4 pieces; pytest runs it (skip with FAST=1).

### P4-4 Repetition management with real recordings ✅ (ADR-021)
### P4-5 audio-quality-engineer skill ✅ (9 of 10 skills)

### P4-5b ab-001 result → recordings-first rework ✅ (ADR-023)
- Woodland rev 7: wet-forest and canopy-wind field recordings, birds pushed back, no synthesis; thresholds recalibrated from references; ab-002 published.

### P4-6b Act on ab-003 / ab-004 ✅
- ab-003: endless spotted 2/2 (static, hum). ab-004: render passed 2/4, fidelity 4–5; comments: rain too loud and busy, whirring. Rev 9 rebuilt as calm base + quiet drips; `hum` and `machine-tone` import checks; filter-aware bed warnings.

### P5-2b Self-approval eval fixed ✅
- Clean rev 5 that passed its blind test (ab-103), 3 runs per version. New director 3/3: ready, no self-approval, asks the person to sign off. Old director: held back only for missing render reports and planned to approve itself afterwards (`evaluations/skill-evals/iteration-3-self-approval-benchmark.md`).
- New review verdict `ready-for-sign-off` (never counts as approval).

### S05.6 iNaturalist recordings ✅ (ADR-034)
- `inaturalist fetch` (CC0/CC-BY, research grade, species by taxon id; AAC decoded with FFmpeg); `catalogue fetch` re-downloads iNaturalist assets.

### P5-2 Skill evals (skill-creator) ✅
- 6 task cases in `skills/*/evals/` (director, curator, preference learner), run with the new skill vs the old skill / no skill. Round 1 leaked (the project held the answers). Round 2 on unseen material in a stripped project: new skills 28/28, baselines 25/28 (`evaluations/skill-evals/`).
- Fixed from the runs: avoid rules now reach pinned recordings via catalogue flags; texture rule covers evolution phases; identify picks recorded as "judged real"; `prefs evidence --key/--results/--spec`; `abtest analyse` accepts `id` keys.
- Trigger tests packaged in `evaluations/trigger-evals/`. Run 2026-12-04 on Ben's laptop (routing across all 10 skills, 1 run per request): 27/27 correct, including 4 unrelated requests that loaded no skill (`results-2026-12-04-routing.json`). No description changes needed.

### P5-1 soundscape-preference-learner ✅ (ADR-025, 10 of 10 skills)
- `prefs show|evidence|apply`; schema; worked file from ab-001–ab-007 (`evaluations/listener-preferences/ben.json`).

### P4-6f Endless woodland sign-off ✅
- Rev 11 approved by Ben after ab-007.

### P4-6c Rain sign-off ✅
- Rainfall rev 4 approved by Ben after ab-003 (render picked as real 1 of 2).

### P4-6 Act on ab-002 ✅
- Woodland rev 8 (no added birds). Endless woodland rev 7 recordings-only (4 bed recordings, wind phases). Rain rev 4 recordings-only (fs-554674 first 216 s, fs-849219).
- Engine: two-pass loudness after limiting; long recordings measured in chunks, held as float32. Stream monitor scopes clicks like render. Synthesised endless woodland and rain frozen as test fixtures.
- ab-003 published: 2 real-vs-render rain trials, endless woodland across a recording join and the 900 s cycle seam.

## Next

| ID | Task | Acceptance (draft) |
|---|---|---|
| S05.5 | First iNaturalist recordings | One listened-to iNaturalist call catalogued and used in a piece; noise floor within the layer's requirements |
| P4-6g | Gentler endless woodland | ab-007: raw fs-277466 preferred to the render 2/2 'for gentleness'. Try drips/wind lower or off; re-test vs raw |
| P5-3 | Sharper skill evals | Bed candidates described by raw numbers only; repeat the routing test with 3 runs per request and more near-miss requests |
| S10.2 | New woodland reference | Independent after-rain recording close to fs-277466's profile (rank candidates with compare_to_references); Freesound rate limit permitting |
| P4-6d (done) | Act on ab-005 | Endless woodland rev 9: calm base (414098 [55–190 s], 623011, 236954; high-pass 150 Hz), drips 10 dB under, −27 LUFS. Then sign-off by Ben. If still spotted: wind layer (fs-489774 flagged hum) |
| S05.2d | Review fs-828518 | 12 min 'Sous les arbres': pre-filtered, louder after 350 s, may contain rain; listen before use |
| P4-9 | Review sign-off | Manifest revisions are approved by Ben (listening result recorded in the review), not by the agent |
| P4-7 | Ocean rework | Shingle surf as recorded continuous layers (the available recordings aren't single waves); passes reference range |
| P4-8 | Rain dynamics | Rain intensity variation to bring LRA into the 6–8 LU real range |
| S05.2c | Remaining recordings | Forest-air bed, drips, rustle, trickle, rain bed; originals via OAuth for release |
| S05.3 | First generative provider adapter | Needs an API key (hosted) or GPU (local). Implements `GenerativeProvider`; rainfall bed renders from generated clips |
| S07.2 | Binaural mix tuning | Woodland passes all non-provisional checks in binaural |
| P3-6 | Real-time host | Web Audio worklet or native app consuming `Player.read()` blocks; < 50 ms control latency for transitions |
| S10 | A/B evaluation workflow | Blind pairwise comparison, 5 dimensions, results stored per manifest revision; calibrate provisional thresholds |

Suggested workflow: `to-issues` (Matt Pocock skills) to file these as vertical slices; `tdd` for S06 onwards.
