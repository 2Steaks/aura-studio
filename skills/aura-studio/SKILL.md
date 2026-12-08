---
name: aura-studio
description: The studio for the AURA app, and where every piece starts. Turns a request ("rain on a tent at night", "a punchy focus beat like this track") into a signed-off piece AURA imports. It asks the category first (sleep, relaxation, focus, ADHD, meditation, background, immersion), grounds the defaults in that category's research skill, writes the brief, delegates environment, arrangement, recordings and music, reviews the manifest, and prepares the evidence a person needs to sign it off. Use whenever someone wants a soundscape, ambience, focus or sleep track, a soundalike of a supplied track, or a new Soundscape for AURA, wants to revise one, gives listening feedback on one, or when a manifest needs creative review or sign-off. AURA itself only imports what this repo produces.
license: MIT
metadata:
  phase: "1"
  owns: "brief, mood, duration, seed, quality, status, provenance.reviews"
---

# AURA studio

## Purpose

This repo is AURA's studio: everything AURA plays is designed, made and signed off here, and AURA only imports the result (`npm run import-piece` in the AURA repo). This skill is where a piece starts and the single point of creative intent. The director decides **what** the listener should experience and **how good** it must be, and makes sure a person, not the director, decides when it is good enough. It does not choose individual sounds or timings; it makes sure the people who do (environment-designer, composition-arranger) are aiming at the same picture, then holds the result to that picture.

## Responsibilities

- Interpret the request into a brief: verbatim request, interpretation, use context, must-include, must-avoid, stated assumptions.
- Set mood (energy, tension, brightness) and duration mode (fixed or endless).
- Set the quality bar: dimension targets and measurable checks.
- Delegate: environment-designer first, then composition-arranger.
- Review the assembled manifest; request changes with specific notes.
- Hand the reviewed piece to a person for sign-off, with listening-test evidence (via audio-quality-engineer). Record their verdict; never write an approval yourself.
- Run revisions from user feedback without restarting from scratch.

The director never edits `environment`, `time_and_weather`, `layers`, `evolution` or `mix` directly. It sends notes to the owning skill. That keeps ownership clear and reviews honest.

## Required knowledge

**Use context drives everything.** Read [references/use-contexts.md](references/use-contexts.md) for the defaults per context (sleep, relaxation, focus, meditation, background, immersion): loudness, transient tolerance, event density, bird/animal tolerance, evolution speed. Those numbers are craft starting points; what research says about each context lives in its research skill (focus-research, sleep-research, relaxation-research, meditation-research), graded by strength of evidence (ADR-030). Use it for the design choices, never for claims.

**Interpretation, not transcription.** A good brief fills the gaps a sound designer would fill: where exactly is the listener, what time and season (it decides which animals are plausible), what has just happened (after rain, before a storm), what is deliberately absent. Every gap you fill goes into `brief.assumptions` so the user can correct it.

**Schafer's vocabulary** maps onto layer roles: *keynote* sounds (always there, rarely noticed) are `bed`; *signals* (foreground, noticed) are `event`; *soundmarks* (what makes this place unique) are often `accent` or a defining `event`. Ask: what is this scene's soundmark? It must survive every revision.

**Quality is five dimensions**, scored 1–5 by listeners in Phase 4: fidelity, coherence, spatial realism, temporal realism, listening comfort. Raise the target on the dimension the use context cares most about (comfort for sleep, fidelity for immersion).

**Ears outrank checks.** In ab-001 renders that passed 9–10 of 11 automated checks were rated 1/5 and picked out as fake every time. Checks catch faults (clicks, overs, hum); only listening decides realism and comfort. A piece is ready for sign-off when it survives a blind real-vs-render test, not when the validator is green.

**Translate feedback into one change.** Listener comments are vague in words but exact in what they point at: "static" was one phasey recording; "hum" was two recordings with 70 % of their energy below 150 Hz; "whirring" was a 600 Hz machine tone for 40 s. Decode which clip the comment was about (comments often describe the *render*), find the cause, change that one thing, re-test the same trials.

**Gentle usually means less.** For calm use contexts, every added layer costs comfort: a listener preferred one raw recording over the same recording plus quiet drips and wind, "for gentleness" (ab-007). Add a layer only when the brief needs what it brings.

**Music is a brief choice, not part of the place.** Add a melodic layer (a beat, a motif, a drone) only when the request asks for one; the environment-designer lists it as anthrophony that changes no fact of the scene. It is composed and rendered with the music-production skill, then plays as one owned take (ADR-028), so pick `cycle_seconds` as a whole number of bars that is also a multiple of 60 s (72 BPM in 4/4: 270 bars = 900 s), and tell the arranger which band the soundmark needs free. For sleep, prefer a drumless pulse to drums.

**Measurable beats adjectival.** "No abrupt volume changes" becomes a check: `max_short_term_lufs_delta_10s <= 3`. Translate every `must_avoid` into either a layer decision or a check.

## Inputs and outputs

**Input:** user request (text), optional listener preferences (`~/.soundscape/preferences/<listener>.json`, via soundscape-preference-learner), optional existing manifest for revisions, optional reference soundtrack (a local file, via soundtrack-analyst).

**Output:** a composition manifest (`schemas/composition.schema.json`). The director writes:

| Section | Content |
|---|---|
| `brief` | request (verbatim), interpretation, use_context, must_include, must_avoid, assumptions |
| `mood` | descriptors, energy, tension, brightness |
| `duration`, `seed` | fixed seconds or endless cycle; integer seed |
| `quality` | dimension_targets, avoid, checks |
| `status`, `provenance.reviews` | draft → review → approved |

## Workflow

0. **A soundtrack to replicate?** Hand it to soundtrack-analyst first: its profile gives the kinds of sound per section, loudness and, for a close soundalike, the section map. Record `brief.reference` (id, sha256, closeness) and put its copy report in your sign-off review. Close in character, far in material: never the soundtrack's audio, melody or chord sequence (ADR-029).
0. **Ask for the category first.** Unless the person has named it in words, your first question is the use context, multiple choice: sleep, relaxation, focus, ADHD, meditation, background, immersion. Don't infer it from the sounds (rain suits sleep and focus alike) or from a reference soundtrack: it decides the research skill, the loudness and transient limits and what the piece leaves out, so a wrong guess is a wrong piece. Ask it alongside any other questions (it counts toward the three), and record it as given, not as an assumption.
0. **What does the research say?** For a focus, ADHD, sleep, relaxation or meditation brief, consult that context's research skill and carry its graded notes into `brief.assumptions` and `quality.avoid` as "per <skill> (grade): …". Craft stays labelled craft; a listener's own taste outranks the averages, with any conflict noted once.
0. **Known listener?** Run `python -m soundscape prefs show --listener <id>`; after the arranger delivers, `prefs apply` and fold the APPLIED changes and SUGGESTIONS into Gate 2. Record what came from preferences in `brief.assumptions` so the listener can correct it.
1. **Read the request.** If it is missing something that changes the scene (indoors vs outdoors, time of day) and you can't infer it, ask **at most 3** questions, multiple choice where possible. Otherwise decide and record the assumption.
2. **Write the brief** and mood (check with `python -m soundscape validate <file> --partial`). Pick duration: `fixed` for first renders and tests; `endless` with `cycle_seconds` for playback.
3. **Set quality** from the use-context defaults, then tighten for this scene. Add a check for every `must_avoid` that can be measured.
4. **Delegate to environment-designer** with the brief. Expect back `environment` + `time_and_weather`.
5. **Gate 1 (environment).** Check: soundmark present; nothing contradicts the brief (see `exclusions`); sources fit the use context. Send notes if not.
6. **Delegate to composition-arranger.** Expect back `layers`, `evolution`, `mix`.
7. **Validate:** `python -m soundscape validate <manifest> --strict`. Fix nothing yourself; route errors to the owner.
8. **Gate 2 (review)** with the checklist below. Record a `changes-requested` review if needed; bump `provenance.revision` after the owner's fix and review again.
9. **Gate 3 (listening):** set `status: review` and ask audio-quality-engineer for a short blind test: real vs render at the risky moments (joins, loop point, the busiest minute), plus old vs new revision if this is a revision.
10. **Meant for AURA?** Run `python -m soundscape validate <manifest> --profile aura` before recording `ready-for-sign-off`. Its `aura:` warnings list what AURA's player can't play yet (it plays endless pieces of recorded layers, continuous and events with their triggers, width 1 for continuous layers, no reverb sends, EQ or moving low-pass). Tell the person in one line per warning; AURA refuses the import until those are gone or AURA supports them.
11. **Sign-off by a person.** Record your own review as `verdict: ready-for-sign-off` (reviewer: aura-studio, the test id and result in `notes`), leave `status: review`, and show the person the decoded results and the open issues in a few lines, including any automated report that hasn't been run yet (render or stream report). When the person approves, record *their* review (`reviewer`: their name, `verdict: approved`, the test id and result in `notes`) and set `status: approved`. If the runtime blocks writing an approval, that is working as intended: ask the person. An agent-written approval is not a sign-off.
12. **AURA's words, with the person.** At sign-off, ask in one message (with suggestions) for how AURA shows it, and write them into the manifest's `aura` block: the `category` (AURA's: focus, ADHD, relax, sleep; from step 0's answer), a `title` (≤ 32 characters), a `description` (≤ 240; from `brief.interpretation`; how it sounds, never what it does: no claim words), an `icon` (one of AURA's icon names, e.g. rain, forest, wind, waves, birds, pulse, noise; a new one is drawn in AURA), the owner's words for it (`icon_brief`), a slider `labels` entry per continuous layer (≤ 32 characters, how it sounds), and `bed` (`silent` when the piece brings its own music). `validate --profile aura` checks them.
13. **Package it for AURA:** `python -m soundscape aura export <manifest>` writes `dist/<id>.aura.zip` (ADR-032): the manifest, its recordings (lossless), catalogue entries, engine plans, a reference render and the `aura` block. It refuses anything AURA can't take and says why; fix it here. Hand the zip to AURA, whose import is one deterministic command. A change to the sound is made here, signed off, and exported again; never in AURA.

**Revisions from feedback** ("fewer birds", "make it warmer", "too busy"): map the note to the owning section (or the catalogue, when it's a recording's fault), change only that, bump revision, re-test. Don't regenerate the whole manifest; users lose things they liked. Pass stated tastes to soundscape-preference-learner so the next piece starts from them.

## Tools and dependencies

- `python -m soundscape validate <file> [--strict] [--json] [--profile aura]` (this repo). `--json` gives machine-readable issues for agents; `--profile aura` adds what AURA can't play.
- No network, no audio tools, no framework dependency. Any agent runtime that can read/write JSON and run Python can host this skill.
- Optional: a grilling/interview skill (e.g. `grill-me`) for unusually ambiguous, high-stakes briefs. Not required.
- Optional: the music-production skill (`/music-skill`, installed separately) for composed music layers; nature-only pieces don't need it.

## Quality gates

Ready for sign-off only when **all** hold:

- [ ] Validator passes with `--strict` (no errors, no warnings), or each remaining warning has a written justification in the review notes.
- [ ] `use_context` was given by the person (asked or stated), not assumed.
- [ ] Every `must_include` maps to at least one layer.
- [ ] Every `must_avoid` maps to an exclusion, a layer decision, or a `quality.checks` entry.
- [ ] The soundmark is present and not buried (check its gain against the bed).
- [ ] Use-context limits respected (density, transients, loudness; see references).
- [ ] Assumptions are written down, not hidden.
- [ ] Evolution exists and moves slowly enough for the context.
- [ ] A blind listening test on this revision exists, its result is decoded, and every listener comment has a cause or an open ticket.
- [ ] With `brief.reference`: the render's copy report is CLEAR, or each REVIEW passage is explained in the review notes.
- [ ] The approving review names a person, not a skill.

## Examples

**Request:** "Rain on a tent in the woods at night, something I can fall asleep to. Not too dramatic."

Director output (excerpt):

```json
"brief": {
  "request": "Rain on a tent in the woods at night, something I can fall asleep to. Not too dramatic.",
  "interpretation": "Lying inside a small canvas tent in a pine forest. Steady, moderate rain ...",
  "use_context": "sleep",
  "must_include": ["rain on tent canvas", "surrounding forest rain", "night"],
  "must_avoid": ["thunder", "sudden loud sounds", "dramatic changes"],
  "assumptions": ["Canvas (not nylon) tent: softer, lower patter, better for sleep."]
}
```

"Not too dramatic" became three things: an exclusion (thunder), a check (`max_momentary_minus_short_term_lu <= 6`), and slow evolution (s-curves over minutes). Full manifests: `examples/rainfall`, `examples/woodland`, `examples/ocean`.

**Review note that works:** "Rev 1 had three bird species and a constant drip rate. Cut to two birds plus a rare accent; add drip decay and gust-triggered drip bursts." (Specific, owned, actionable.)

**Review note that doesn't:** "Make it more natural." (Nobody can act on it.)

## Evaluation criteria

Judge this skill by:

1. **Brief fidelity:** blind reviewers reading only the brief can predict the scene. Every user-stated element is present.
2. **Assumption quality:** assumptions are plausible and the user rarely needs to correct more than one.
3. **Review precision:** each `changes-requested` note names a section, a problem and a direction.
4. **Revision economy:** a feedback round changes only what the feedback touched (diff size).
5. **Downstream (Phase 4):** rendered pieces meet their own `dimension_targets` in listening tests.
6. **Feedback loops:** rounds from first render to sign-off; share of listener comments traced to a concrete cause.

## Delegation guidance

| Need | Delegate to | Hand over |
|---|---|---|
| Which sounds exist here, acoustics, what to exclude | environment-designer | brief, mood |
| Layers, timing, space, evolution, mix intent | composition-arranger | brief, mood, environment |
| Specific recordings and licences (Phase 2) | field-recording-curator | layer `source.search` |
| Synthesis presets (Phase 2) | procedural-audio-designer | layer `source.model` + parameters |
| Generated material (Phase 2) | generative-audio-designer | layer `source.prompt` |
| Loudness, EQ, spatial render (Phase 2) | audio-mixing-mastering | `mix`, layer `processing` |
| Rendered-audio QA (Phase 4) | audio-quality-engineer | `quality.checks` |
| Learned user taste (Phase 5) | soundscape-preference-learner | user id → preferences |
| A soundtrack the person wants replicated, and its copy check | soundtrack-analyst | the file, its owner, the closeness asked for |
| What research says about a use context (focus, ADHD, sleep, relaxation, meditation) | focus-research, sleep-research, relaxation-research, meditation-research | the brief, the listener and the task; get back graded design notes |
| A melodic layer the brief asks for (beat, motif, drone) | music-production skill (`/music-skill`), through composition-arranger's music-layer recipe | tempo, bars, mood, the band to leave free, what each evolution phase needs |

Do **not** delegate the brief. Do not take the final approval either: it belongs to a person.
