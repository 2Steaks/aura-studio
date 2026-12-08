# soundscape-skills

AI sound-design system: portable agent skills that turn a natural-language request into a renderable **composition manifest**, plus the tooling that validates it.

**Status:** Phases 1–5 built: manifests and creative skills, asset catalogue of vetted field recordings (recordings first, ADR-023), deterministic renderer, stereo/binaural mixing, endless playback, quality assurance (reference library, blind A/B listening tests, regression benchmarks) and listener preference learning (`prefs`, ADR-025). All 15 skills (soundtrack-analyst replicates a supplied soundtrack without copying it, ADR-029; four research skills ground the use-context defaults in graded evidence, ADR-030). Woodland, endless woodland and rain are signed off by a listener. Audio credits: `CREDITS.md`.

## What's here

| Path | What |
|---|---|
| `schemas/composition.schema.json` | The contract between creative skills and the render engine |
| `schemas/audio-asset.schema.json` | Catalogue format for recordings/generated clips: licence, provenance, technical metadata |
| `soundscape/` | Validator: schema + semantic rules + craft warnings |
| `soundscape/render/` | Timeline compiler, procedural models, mixing engine, quality analysis |
| `skills/aura-studio` | Brief, quality bar, delegation, review; prepares evidence for a person's sign-off |
| `skills/environment-designer` | Acoustic space, plausible sources, exclusions |
| `skills/composition-arranger` | Layers, timing, space, variation, evolution, mix intent |
| `skills/field-recording-curator` | Find, vet, segment and catalogue recordings |
| `skills/procedural-audio-designer` | Synthesis model registry and how to extend it |
| `skills/generative-audio-designer` | Text-to-audio behind a provider interface; screening and licences |
| `skills/generative-audio-engineer` | Scheduling, windowed rendering, streaming, transitions, long-session monitoring |
| `skills/audio-quality-engineer` | Checks, reference comparison, regression benchmarks, blind A/B tests |
| `evaluations/` | Reference library, benchmark baselines, listening tests |
| `skills/audio-mixing-mastering` | Balance, tone, depth, loudness via the render-and-measure loop |
| `skills/focus-research`, `sleep-research`, `relaxation-research`, `meditation-research` | What research says about sound for each use context, graded A-D, as design notes for the director; never claims (ADR-030) |
| `tools/aura/` | Tools that make material for AURA's built-in engine (the beat's hits, recorded sets) and write it into an AURA checkout (ADR-033) |
| `skills/soundscape-preference-learner` | Listener tastes from test results and feedback, stored in `~/.soundscape/preferences`, applied to manifests |
| `schemas/preferences.schema.json` | Listener preferences: statement, rule, evidence for/against, status |
| `examples/` | Woodland after rain (reference), rain on a tent (endless/sleep), shingle beach (focus) |
| `documentation/` | Research, architecture + ADRs, tickets |

## Use

```bash
pip install -e ".[dev]"
python -m soundscape catalogue fetch                    # audio isn't in git: downloads it, checked by sha256 (FREESOUND_API_KEY; FREESOUND_OAUTH_TOKEN for originals)
python -m soundscape freesound login                    # prints `export FREESOUND_OAUTH_TOKEN=...` (needs FREESOUND_CLIENT_ID)
python -m soundscape validate examples/*/manifest.json --strict
python -m soundscape validate my.json --json   # machine-readable, for agents
python -m soundscape timeline examples/woodland/manifest.json --duration 60
python -m soundscape render examples/woodland/manifest.json -o woodland.wav --report report.json [--binaural]
python -m soundscape stream examples/woodland-endless/manifest.json -o hour.wav --seconds 3600 --report r.json
python -m soundscape stream examples/woodland-endless/manifest.json -o demo.wav --seconds 900 --then examples/rainfall/manifest.json --at 570 --transition 90
python -m soundscape benchmark                          # audio regression check
python -m soundscape abtest build evaluations/listening-tests/ab-001/spec.json
FREESOUND_API_KEY=... python -m soundscape freesound fetch examples/woodland/manifest.json --layer event-robin --ids 725323
python -m soundscape validate draft.json --partial      # in-progress manifest
python -m soundscape aura export examples/conveyor-garland/manifest.json   # an approved piece as dist/<id>.aura.zip, for AURA's import (ADR-032)
python -m soundscape catalogue add robin.wav --id robin-01 --tags robin,erithacus-rubecula,birdsong --licence CC0 --segments auto
pytest
```

In Claude Code the skills load by themselves when you work in this repo: `.claude/skills/` links to each one in `skills/`, so they stay in step with it. For another Agent-Skills-compatible agent, copy `skills/*` into its skills folder. Start with `aura-studio`.

## Design in one paragraph

The LLM decides what to create; a deterministic engine will execute it. The director writes the brief, the environment designer decides what can exist in this place (and what can't), the arranger turns that into layers with Scaper-compatible distributions. Each manifest section has one owner. Sources declare requirements and fallbacks, never a mandatory provider, so recordings, synthesis and generative models stay interchangeable. See `documentation/architecture.md`.
