# Research: what already exists, what we reuse

Date: 2026-11-30. Scope: Phase 1 (creative foundation) plus early notes for Phase 2.

## 1. Existing application

No existing application or repository was supplied. This repo starts from zero.
**Action for Ben:** if an app exists, share it; S01–S04 do not depend on it, but S06 (rendering) will.

## 2. Existing agent skills

| Skill | What it is | Verdict |
|---|---|---|
| `curiositech/some_claude_skills` → `sound-engineer` (MIT) | Game/VR/app audio: HRTF, Ambisonics, procedural footsteps/wind, Wwise/FMOD, ElevenLabs SFX | **Reference for Phase 2** (procedural + spatial). Not a soundscape director. Game-middleware focus. |
| `gamedev-skills/awesome-gamedev-agent-skills` → `audio-design` (Apache-2.0) | Mix buses, ducking, adaptive music layering | **Reference for Phase 3** (vertical layering, transitions). |
| `davila7` / `sickn33` → `game-audio` | General game audio principles | Skip. Too generic. |
| `dannyjpwilliams/ui-sound-design-skill` | Plain-English → Web Audio / Tone.js UI sounds | Skip. UI blips, not environments. |
| `mattpocock/skills` (`grill-me`, `grill-with-docs`, `to-issues`, `tdd`) | Engineering workflow | **Use for building this repo**, not inside runtime skills. `grill-with-docs` → ADRs; `to-issues` → S05+ tickets; `tdd` → S06+. Keeps our skills free of process boilerplate. |
| Agent Skills spec (agentskills.io) | Open SKILL.md format: `name` ≤64 chars matching folder, `description` ≤1024, `references/`, `scripts/`, body < 500 lines | **Adopted.** All skills follow it; a test enforces it. `skills-ref validate` can be run too. |

**Gap:** no existing skill does environment design, soundscape composition, or a manifest contract. S02–S04 are genuinely new.

## 3. Prior art for the architecture

- **WavJourney** (Surrey, TASLP 2025, open source): LLM writes a structured *audio script*, a compiler turns it into calls to audio models and DSP. Same split as our handoff ("creative intelligence vs execution"). Its script targets storytelling (speech + music + SFX in sequence), so we don't reuse its format. We reuse the pattern and the lesson: the script must be inspectable and editable by humans.
- **Scaper** (NYU, BSD-3) and **dScaper** (JSALT25 fork with timeline + library management + REST API): soundscape synthesis from a soundbank of isolated events, with timing/SNR/pitch/stretch drawn from distributions (`const`, `choose`, `uniform`, `normal`, `truncnorm`).
  - **Reused now:** the manifest's distribution vocabulary is Scaper-compatible, so a Phase 2 compiler can map layers to `add_event` calls with no translation loss.
  - **Limits:** built for ML training data (fixed duration, levels as SNR over one background, no spatialisation, no loop crossfades, no endless playback). Candidate for the S06 five-minute render; not for Phase 3 playback.

## 4. Production tools (Phase 2 candidates, not yet adopted)

| Need | Candidate | Notes / risk |
|---|---|---|
| Field recordings | Freesound API + existing Freesound MCP servers (several: Node and Python) | Licence per sound (CC0 / CC-BY / CC-BY-NC). Curator must record licence; reject NC for commercial use. |
| Procedural synthesis | SuperCollider (GPL, server-side) — MCP servers exist (`@makotyo/mcp-supercollider`, `Tok/SuperColliderMCP`) | Best quality/control for drips, wind, rain. Run offline (NRT) for determinism. |
| Generative audio | Stable Audio Open 1.0: ≤47 s, 44.1 kHz stereo, good at SFX/field-recording-like material | **Licence:** Stability Community Licence, commercial use only under $1M annual revenue. Keep behind a provider interface. ElevenLabs SFX is a hosted alternative. |
| DSP / effects | Spotify `pedalboard` (EQ, compression, convolution, reverb, VST3) | **GPLv3.** Fine for an internal render pipeline; a problem if shipped inside a closed-source product. Needs an ADR before S07. |
| Loudness | `pyloudnorm` (ITU-R BS.1770) | Phase 4 checks. |
| Spatial / binaural | `sofar` (SOFA/AES69 files, open licence) + pyfar; HRTF convolution | Phase 2 (S07). Stereo first, binaural later. |
| Container / transcoding | FFmpeg | Utility only. |

## 5. Decisions taken from this research

1. Python for tooling (jsonschema, Scaper, pedalboard, pyloudnorm all Python).
2. Manifest distributions follow Scaper semantics (object form for readability; mapping documented in the schema).
3. Every source declares **requirements, not providers** (licence, sample rate, duration), plus ordered fallbacks. Providers are swappable.
4. Phase 1 skills stay framework-agnostic: they read and write the manifest and call one CLI (`python -m soundscape validate`). No MCP dependency.
5. Licence review (pedalboard GPL, Stable Audio revenue cap) is a gate before S06/S07.
