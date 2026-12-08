# Integrating soundscape-skills into an app (start here)

For a Claude Code session opened in the app's repository (e.g. Aura). Read this, then read the app's code, then propose a plan before changing anything.

## What this repo is

- **AURA's studio** (ADR-031): AURA plays what is made and signed off here, and only imports it. The hand-over is one zip per piece, `python -m soundscape aura export <manifest>` (ADR-032): manifest, lossless recordings, catalogue entries, engine plans, a reference render and the `aura` block (category, title, description, icon, slider labels).
- **15 skills** (`skills/`) that design, produce, check and personalise soundscapes. Start with `aura-studio`.
- **A Python engine** (`soundscape/`): manifests in, audio out. One-shot render, endless streaming player (stateless windows, resume, transitions), quality analysis, blind listening tests, listener preferences.
- **Pieces signed off by a person:** `examples/woodland`, `examples/woodland-endless`, `examples/rainfall` (after blind tests), `examples/warm-chords-birdsong`, `examples/conveyor-garland`. `examples/ocean` is not reworked yet (still synthesised).
- **Decisions and limits:** `documentation/architecture.md` (ADRs 001-032, known limitations). **Open work:** `documentation/tickets.md`.

```bash
pip install -e .                       # dependencies from pyproject.toml
python -m soundscape catalogue fetch   # audio isn't in git (ADR-027): needs FREESOUND_API_KEY, and FREESOUND_OAUTH_TOKEN for originals
python -m pytest -q                    # FAST=1 skips the slow benchmark test
python -m soundscape render examples/woodland/manifest.json --duration 120 -o out.wav --report out.json
python -m soundscape stream examples/woodland-endless/manifest.json --seconds 600 -o out.wav --report out.json
```

## First question: how will the app play audio?

| Option | What the app does | What it needs from here | Effort |
|---|---|---|---|
| **A. Pre-rendered** | Plays files (e.g. 60-min loops or long renders) | `render` / `stream` to files in a build step | Low |
| **B. Server streaming** | Streams endless, never-repeating audio | A small service around `stream.Player` (it already renders by absolute time, resumes from state, and transitions between pieces) | Medium |
| **C. On-device generation** | Generates live on the phone/browser | Port the player (timeline compiler + windowed renderer + recordings) to Swift/Kotlin/Web Audio | High |

Pick by reading the app: its platform, how it plays audio today, whether it has a backend, offline needs.

**Option C ports decisions, not audio.** `python -m soundscape plan <manifest> --from 0 --to 3600 [--seed N] -o plan.json` exports every decision the engine makes for a time range; hold the port to it value for value, and fail when the plan's `engine_decisions_version` differs from the port's (ADR-026). Generate plans on arm64. `validate --profile aura` lists what AURA's port can't play yet. Version 2 (ADR-028): a sequential take with `origin: "composed"` whose length is its slices plus the 10 s head wraps as a contiguous join (complementary fades), so composed music loops sample-exactly; the port must do the same.

## Gaps before shipping (any option)

1. **Audio quality and licences.** The three signed-off pieces use Freesound originals; the rest of the catalogue is still lossy previews (`quality.issues: lossy-preview`). Swap in the rest. Audio is never committed here: the app's import brings its own encoded copies. Every CC-BY asset needs credit in the app: see `CREDITS.md` and each asset's `licence.attribution`. NC licences are never used.
2. **Preferences per user.** `soundscape/preferences.py` stores `~/.soundscape/preferences/<listener>.json` on one machine. An app needs per-user storage (server or device) behind the same schema (`schemas/preferences.schema.json`).
3. **Content.** Three signed-off pieces. More need the same loop: curate recordings, arrange, blind test, sign-off by a person (see `aura-studio`).
4. **Evidence.** Listening tests so far had one listener. Run `abtest` with several before launch.
5. **Hygiene.** CI for the test suite; the Freesound API key must come from the environment (`FREESOUND_API_KEY`), never the repo.

## Rules that must survive integration

- **A person signs off** every piece. Agents record `ready-for-sign-off`, never `approved` (validator-enforced).
- **Recordings first** (ADR-023). Synthesis only fills gaps, and only after a blind test passes it.
- **Determinism:** same manifest and seed give the same audio at the same absolute time. Don't break it with wall-clock randomness.
- **Loudness:** pieces are mastered to their manifest target (calm contexts around -24 to -27 LUFS). Don't add app-side normalisation on top without checking.
