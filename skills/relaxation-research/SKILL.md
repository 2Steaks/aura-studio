---
name: relaxation-research
description: What published research says about sound for relaxing and recovering from stress, graded by strength of evidence and turned into design choices for a relaxation piece - music and stress, preferred versus chosen-for-you music, tempo and pauses, nature sounds (water, birdsong) versus urban noise, loudness. Use when a brief's use context is relaxation or unwinding, when someone asks which sounds are calming or "proven" to reduce stress, when choosing relaxation defaults, or when reviewing a relaxation piece against the evidence. It informs design; it never supplies claims for marketing copy.
---

# Relaxation research

## Purpose

Give the soundscape-director and the arranger an honest account of what is known about sound and relaxation, the context with the best evidence of all, so a relaxation piece's defaults rest on it and its craft choices are labelled as craft.

## Responsibilities

- Answer "what does the research say" questions about sound, stress and relaxation with graded findings and sources ([references/evidence.md](references/evidence.md)).
- Turn the findings into design choices for a relaxation brief: music or nature, which nature sounds, tempo and movement, loudness.
- Review a relaxation manifest against the evidence.
- Keep the evidence current; never upgrade a grade without new evidence.
- Hold the claims line: nothing here becomes copy that promises to reduce stress or anxiety, or names a condition.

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

- **Music lowers stress, in body and mind (A).** 104 randomised trials, 9,617 participants: moderate effects on physiological stress (d = 0.38; heart rate most, d = 0.46) and psychological stress (d = 0.55) (de Witte et al. 2020). Before surgery, music lowered anxiety and in one large trial matched a sedative (Cochrane, Bradt et al. 2013).
- **Nature sounds help recovery from stress, compared with urban noise (B).** A meta-analysis of 18 studies: natural sounds improved health and stress outcomes; water sounds did most for health and positive mood, birdsong most for stress and annoyance (Buxton et al. 2021, PNAS). Skin-conductance recovery after a stressor tended to be faster with water and birdsong than with traffic or quiet ambient sound (Alvarsson et al. 2010).
- **Tempo sets arousal; slowing and pauses relax (B).** Breathing, heart rate and blood pressure rise with musical tempo and fall in pauses and slow passages, sometimes below baseline (Bernardi et al. 2006). Slow, flowing music with room to breathe; avoid driving tempos.
- **Preference: plausible, mixed (C/D).** Self-selected music has reduced felt anxiety more than researcher-chosen music in some studies, but a 2024 trial found no better stress recovery with self-selected music than with researcher-chosen music, water sounds or silence. Defaults are starting points; the listener's taste steers because it is theirs, not because the evidence says it works better.
- **Singing bowls and "healing frequencies" (C/D).** A systematic review found four small studies with positive reports and high risk of bias, and couldn't recommend them (Stanhope & Weinstein 2020). Claims about specific frequencies (432 Hz, solfeggio) have no good evidence: don't build on them.

## Inputs and outputs

**Input:** a relaxation brief, a question, or a relaxation manifest to review.

**Output:** a graded answer; design notes for the brief ("per relaxation-research (grade): …" in `brief.assumptions` or `quality.avoid`); or a layer review (supported / neutral / against / craft).

## Workflow

1. **Name the listener and the moment:** after work, before bed (then read sleep-research too), during a stressful wait; known taste (soundscape-preference-learner).
2. **Read the evidence** for the findings that touch this brief.
3. **Write the design notes.** Defaults that follow: a slow, flowing music bed or gentle nature (both supported); water as a strong nature choice, birdsong for calm, kept far and sparse (B); slow tempo, slow evolution with pauses or breathing room (B); moderate-low loudness; no urban or mechanical sounds (B, the comparison condition in the studies).
4. **Follow the listener's taste** over the defaults; note any conflict once with its grade.
5. **Review layers** when asked.
6. **Keep the reference current.**

## Tools and dependencies

- Web search to verify or update a study; the reference's URLs.

## Quality gates

- [ ] Every finding used carries its grade and a checked source.
- [ ] No listener-facing text promises reduced stress or anxiety, or names a condition.
- [ ] Frequency-specific or "healing" claims are absent.
- [ ] Craft choices are labelled craft.

## Examples

**Question:** "What sounds are proven to calm you down?"
Answer, short: music is the best supported (A): many trials show lower heart rate and less felt stress, more so with music people like. Nature sounds beat city noise for recovering from stress (B): water for mood, birdsong for stress. Slow tempos and pauses calm the body (B). Singing bowls and special frequencies have no good evidence.

**Brief note (relaxation, warm chords and birdsong):** "per relaxation-research: slow warm chords (A, music and stress; B, tempo); garden birds far and sparse (B, birdsong and stress; craft, distance); no drums or driving rhythm (B, tempo raises arousal)."

## Evaluation criteria

1. **Accuracy:** sampled citations match their papers.
2. **Calibration:** grades agree with an independent reading.
3. **Traceability:** relaxation manifests name this skill and a grade for each evidence-based choice.
4. **No claims:** zero listener-facing texts promising an effect on stress or health.

## Delegation guidance

| Need | Delegate to | Hand over |
|---|---|---|
| The brief and its defaults | soundscape-director | design notes with grades |
| Which nature sounds, where | environment-designer | water, birdsong, what to exclude (urban, mechanical) |
| Layers, tempo, evolution | composition-arranger | prefer/avoid list |
| Relaxing before sleep | sleep-research | the brief |
