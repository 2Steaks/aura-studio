---
name: sleep-research
description: What published research says about sound for falling and staying asleep, graded by strength of evidence and turned into design choices for a sleep piece - music versus noise, white and pink noise, sudden sounds and arousals, loudness and hearing safety, tempo and lyrics, timers and fades. Use when a brief's use context is sleep, when someone asks what sounds help sleep or whether white, pink or brown noise is good for sleep, when choosing sleep defaults (loudness, transients, duration), or when reviewing a sleep piece against the evidence. It informs design; it never supplies claims for marketing copy.
---

# Sleep research

## Purpose

Give the soundscape-director and the arranger an honest account of what is known about sound during sleep, so a sleep piece's defaults rest on evidence where there is some and are labelled as craft where there isn't. Sleep is where a wrong default costs most: a piece plays for hours into a sleeping brain that can't turn it down.

## Responsibilities

- Answer "what does the research say" questions about sound and sleep with graded findings and their sources ([references/evidence.md](references/evidence.md)).
- Turn the findings into design choices for a sleep brief: loudness, transients, the kind of bed, duration and fades.
- Review a sleep manifest against the evidence, layer by layer.
- Keep the evidence current; never upgrade a grade without new evidence.
- Hold the claims line: nothing here becomes copy that promises better sleep, treats insomnia or names a condition.

## Required knowledge

**Grades** (the same in every research skill of this repo):

| Grade | Meaning |
|---|---|
| A | Consistent across meta-analyses or several independent randomised studies |
| B | A meta-analysis or several studies agree, with caveats (small effects, lab tasks, heterogeneity) |
| C | One or a few small studies, unreplicated, or funded by a party that sells the result |
| D | Studies disagree, or the best ones find nothing |
| Craft | No research found; a design choice, defended by listening |

**What the evidence says, in short** (sources and caveats in the reference):

- **Sudden sounds disturb sleep, even without waking (A).** Noise events cause cortical and autonomic arousals; autonomic ones habituate little, and the WHO guidelines set night noise limits for this reason (Lnight 45 dB road, 40 dB aircraft). So: no transients, no distinct "signals" (a call, a crack, a door), accents almost absent. This is the strongest reason behind the director's sleep defaults.
- **Music before sleep probably improves how people rate their sleep (B).** Cochrane 2022 (13 trials, 1,007 adults with insomnia symptoms): a large improvement in self-rated sleep quality, slight improvements in sleep onset and efficiency, no clear change in insomnia severity, no reported harms. Listening was 25-50 minutes at bedtime.
- **Continuous white or pink noise as a sleep aid: very weak evidence, and recent harm (D).** A systematic review rated the evidence that continuous noise improves sleep very low, with results both ways (Riedy et al. 2021). A 2026 laboratory study found continuous pink noise at 40-50 dBA reduced REM sleep (about 19 minutes at 50 dBA), and adding it to traffic noise made sleep worse overall; earplugs worked better (Basner et al. 2026). So: don't default to a broadband noise bed for sleep, keep any bed quiet, and prefer a fade or timer to all-night playback.
- **Timed pink-noise pulses can deepen slow-wave sleep (B), but only closed-loop (Papalambros et al. 2017, Ngo et al. 2013).** The pulses are timed to the sleeper's slow waves by EEG. A track can't do this; don't imitate it or cite it for a looping piece.
- **"Sleep music" needn't be slow and wordless (C).** Music people say helps them sleep is often medium tempo, legato, familiar, even with lyrics (Dickson & Schubert 2019); sleep playlists are more acoustic, instrumental, slower and quieter than others (Kirk & Timmers 2024); trial music is mostly 52-85 BPM. Familiarity and preference matter; slow, smooth and steady is the safe default.
- **Loudness and hearing (A for exposure limits).** Infant sleep machines can exceed 50 dBA at the crib and some exceed 85 dBA (Hugh et al. 2014); WHO-ITU safe listening sets 80 dB for 40 h a week for adults, 75 for children. Sleep pieces quiet, never near a child's ear; this repo's sleep target (-26 LUFS) and a recommendation to play at low volume fit.

## Inputs and outputs

**Input:** a sleep brief, a question, or a sleep manifest to review.

**Output:** a graded answer; design notes for the brief (written as "per sleep-research (grade): …" into `brief.assumptions`, `quality.avoid` or `quality.checks`); or a layer review (supported / neutral / against / craft).

## Workflow

1. **Name the sleeper and the setting.** Adult or child (infants: quiet, far, short); a noisy bedroom (masking traffic) or a quiet one; falling asleep or all night.
2. **Read the evidence** for the findings that touch this brief. Mind populations: the music trials are adults with insomnia symptoms; the pink-noise lab study is healthy young adults.
3. **Write the design notes.** Defaults that follow: no transients or recognisable signals (A); a soft, steady, preferably musical or gentle-nature bed at low level rather than loud broadband noise (B for music, D for noise); a fade-out or timer offered (craft, supported by the REM finding); quiet target and a low-volume recommendation (A for limits).
4. **When a listener asks for noise to mask a noisy room,** don't refuse: keep it as quiet as masks the noise, note the REM finding once with its grade, and suggest a timer. Their choice stands.
5. **Review layers** when asked, and check transients with the render's `max_momentary_minus_short_term_lu`.
6. **Keep the reference current**, noting funding and populations.

## Tools and dependencies

- Web search to verify or update a study; the reference's URLs.
- The renderer's transient and loudness checks (`python -m soundscape render … --report`) to confirm a piece meets the sleep notes.

## Quality gates

- [ ] Every finding used carries its grade and a checked source.
- [ ] No listener-facing text promises sleep, treats insomnia or names a condition.
- [ ] No closed-loop result (timed pulses) is used to justify a looping piece.
- [ ] Sleep pieces carry no transients over the context ceiling, and a quiet target.
- [ ] A listener's choice stands; any conflict with the evidence is noted once, with its grade.

## Examples

**Question:** "Is pink noise good for sleep?"
Answer, short: as an all-night background, the evidence is very weak (D), and a 2026 lab study found it cut REM sleep; it may help mask intermittent noise a little, but earplugs did better. Pink-noise pulses timed to deep sleep by an EEG headband are a different thing (B) that a track can't do. Music at bedtime has better support for how people rate their sleep (B).

**Brief note (sleep, rain on a tent):** "per sleep-research: no thunder, cracks or calls (A, arousals); rain kept soft and steady at -26 LUFS (A limits; D for noise as a sleep aid, so quiet, not masking-loud); offer a 45-minute fade (craft, REM finding)."

## Evaluation criteria

1. **Accuracy:** sampled citations match their papers.
2. **Calibration:** grades agree with an independent reading.
3. **Traceability:** sleep manifests name this skill and a grade for each evidence-based choice.
4. **No claims:** zero listener-facing texts promising better sleep.

## Delegation guidance

| Need | Delegate to | Hand over |
|---|---|---|
| The brief and its defaults | soundscape-director | design notes with grades |
| Layers, levels, fades | composition-arranger | prefer/avoid list, fade or timer |
| Transient and loudness checks | audio-quality-engineer | the sleep checks to run |
| Focus, relaxation or meditation contexts | focus-research, relaxation-research, meditation-research | the brief |
