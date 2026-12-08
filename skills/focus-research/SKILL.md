---
name: focus-research
description: What published research says about sound while working, studying or concentrating (including ADHD), graded by strength of evidence and turned into design choices for a focus piece - steady noise versus music, lyrics and speech, changing-state sounds, rhythm and modulation, nature sounds, loudness, individual differences. Use when a brief's use context is focus or ADHD, when someone asks which sounds or combinations help concentration or what is "proven" to help focus, when choosing defaults for a focus piece, or when reviewing a focus piece's layers against the evidence. It informs design; it never supplies claims for marketing copy.
---

# Focus research

## Purpose

Give the soundscape-director and the arranger an honest account of what is known about sound and concentration, so a focus piece's defaults rest on evidence where there is some and are labelled as craft where there isn't. The skill grades each finding, says what it implies for a piece, and keeps the line between "the studies suggest" and "this will help you" that no piece may cross.

## Responsibilities

- Answer "what does the research say" questions about focus and ADHD with graded findings and their sources ([references/evidence.md](references/evidence.md)).
- Turn the findings into design choices for a focus brief: what to prefer, what to avoid, what to leave to the listener.
- Review a focus manifest's layers against the evidence and say, per layer, whether it is supported, neutral, against the evidence, or untested craft.
- Keep the evidence current: add new studies with their grade and date; never upgrade a grade without new evidence.
- Hold the claims line: nothing here becomes copy that promises an effect on attention, productivity or a condition.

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

- **Steady noise helps people with ADHD a little and hinders others a little (B).** White or pink noise improved lab attention tasks for children and young adults with ADHD or high ADHD symptoms (g = 0.25) and impaired those without (g = -0.21) (Nigg et al. 2024 meta-analysis, building on Söderlund et al.'s moderate brain arousal model). So a steady broadband bed is a reasonable ADHD default and a poor general-focus default.
- **Lyrics and speech hurt reading and verbal work (A).** Intelligible speech is the most disruptive background sound; lyrical music impairs reading comprehension whether liked or not (Perham & Currie 2014; the irrelevant sound literature). No lyrics, no voices, no speech-like sounds in a focus piece.
- **Sounds that change in distinct steps disrupt memory tasks more than steady ones (A for serial recall).** The changing-state effect (Jones & Macken 1993): a stream of distinct, varied tones or syllables impairs serial short-term memory more than a steady or repeated one, speech or not. Busy, irregular note or ping layers carry this cost for reading, writing and memory work; they matter less for routine tasks.
- **Background music overall: about neutral, slightly negative for reading and memory (B).** Kämpfe et al. 2011 (97 studies): small negative effect on memory and reading; any benefit is for easy or automatic tasks. Effects that look like music helping thinking are mostly arousal and mood (Thompson et al. 2001, the Mozart effect).
- **People differ (B).** Introverts are more impaired by background music than extraverts (Furnham & Bradley 1997); boys with ADHD varied, some helped and some hurt by music (Pelham et al. 2011). Defaults must be adjustable, and the listener's own verdict outranks the averages.
- **Fast amplitude modulation in music (C).** Music with added beta-range (about 16 Hz) amplitude modulation sustained attention more for listeners with more ADHD symptoms (Woods et al. 2024), a Brain.fm-funded study, unreplicated. An option to test with the listener, never a promise.
- **Nature sounds (C).** Brief nature sounds improved directed attention compared with urban sounds (Van Hedger et al. 2019); a water-like masker in an office improved mood and task scores (DeLoach et al. 2015, conference work). Plausible, small, mostly single studies.
- **Moderate loudness (C).** About 70 dB of ambient noise helped creative tasks over 50 dB, and 85 dB hurt (Mehta et al. 2012, one paper). Keep focus pieces moderate; never loud.
- **Binaural beats (D).** Reviews find the entrainment claims inconsistent (Ingendoh et al. 2023). Don't build on them.

## Inputs and outputs

**Input:** a focus or ADHD brief, or a question, or a focus manifest to review.

**Output:** one of:
- A graded answer: each finding with grade, source, and what it means for the piece; uncertainty stated plainly.
- Design notes for the director's brief: prefer / avoid / leave to the listener, each with its grade, written into `brief.assumptions` or `quality.avoid` as "per focus-research: …" so they can be traced.
- A layer review: per layer, supported (grade), neutral, against the evidence (which finding), or craft.

## Workflow

1. **Name the task and the listener.** ADHD or not; reading, writing and memory work or routine work; whether the listener's own preference is known (preferences outrank averages: ask soundscape-preference-learner).
2. **Read the evidence** ([references/evidence.md](references/evidence.md)) for the findings that touch this brief. Don't stretch a finding beyond its population and task (a lab attention task in children is not "productivity").
3. **Write the design notes.** For each choice the brief makes or the director is about to make: the finding, its grade, and the consequence. Example: "per focus-research (B): steady pink-noise bed for an ADHD listener; general focus: music bed instead, low changing-state."
4. **Flag conflicts with the listener's wishes, don't override them.** If a listener asks for something the evidence leans against (Deep Pings: irregular pings, a changing-state sound, liked by an ADHD listener), say so once with the grade, offer the alternative as a separate layer or slider, and follow the listener.
5. **Review layers** when asked: supported / neutral / against / craft, with the finding.
6. **Keep the reference current** when you meet new research: verify the paper (authors, year, journal, sample, effect), grade it, add it with the date checked. Note funding by an interested party.

## Tools and dependencies

- Web search to verify or update a study; the reference's URLs to check a claim against its source.
- No audio tools. The director and arranger carry the notes into the manifest.

## Quality gates

- [ ] Every finding used carries its grade and a source that was checked, not recalled.
- [ ] Population and task are stated where they limit the finding (children, lab task, ADHD symptoms).
- [ ] Nothing written for listeners or product copy claims an effect on attention, productivity, ADHD or the brain; the research informs design only.
- [ ] Craft choices are labelled craft, not dressed as evidence.
- [ ] A listener's stated preference is followed; any conflict with the evidence is noted once, with its grade.

## Examples

**Question:** "What sounds are scientifically proven to help focus?"
Answer, short: nothing is "proven" for everyone. Best supported: no lyrics or speech (A); steady sound over distinct, changing notes for reading and memory work (A, serial recall). For ADHD, steady white or pink noise gives a small lab benefit and slightly hurts people without ADHD (B). Music overall is about neutral (B). Fast amplitude modulation (C) and nature sounds (C) are promising and unreplicated; binaural beats are inconsistent (D). Preference matters, and people differ.

**Brief note (ADHD focus):** "per focus-research: bed of steady pink or brown noise or a sustained pad (B, ADHD); no lyrics or voices (A); busy note layers kept optional on their own slider (changing-state, A); a beat on by default only if the listener asks (craft)."

**Layer review of Deep Pings:** pad and tune: neutral (instrumental, no lyrics; the tune's sentences are a mild changing-state source); pings: against the evidence for reading and memory work (changing-state, A), possibly helpful through arousal for this ADHD listener (craft plus the listener's report); kick: craft. Recommendation: keep the pings' slider prominent; offer a steadier variant.

## Evaluation criteria

1. **Accuracy:** sampled citations match their papers (authors, year, effect, population).
2. **Calibration:** grades agree with an independent reader's reading of the same papers.
3. **Traceability:** every focus manifest's evidence-based choices name this skill and a grade.
4. **No claims:** zero listener-facing texts that promise a cognitive or health effect.

## Delegation guidance

| Need | Delegate to | Hand over |
|---|---|---|
| The brief and its defaults | soundscape-director | design notes with grades |
| Turning notes into layers, levels, timing | composition-arranger | prefer/avoid list, what goes on its own slider |
| This listener's own taste | soundscape-preference-learner | the listener id; their preferences outrank averages |
| Sleep, relaxation or meditation contexts | sleep-research, relaxation-research, meditation-research | the brief |
