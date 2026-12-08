---
name: meditation-research
description: What published research says about sound during meditation and mindfulness, graded by strength of evidence and turned into design choices for a meditation piece - music versus silence, melody versus harmony only, novice versus experienced meditators, singing bowls, drones and frequency claims. Use when a brief's use context is meditation or mindfulness, when someone asks whether music helps meditation or which sounds suit it, when choosing meditation defaults, or when reviewing a meditation piece. It informs design; it never supplies claims for marketing copy.
---

# Meditation research

## Purpose

Give the soundscape-director an honest account of a thin evidence base: there is little research on which sounds help meditation, so most meditation defaults are craft. This skill says which few findings exist, keeps them in proportion, and stops weak or commercial claims from becoming design reasons.

## Responsibilities

- Answer "what does the research say" questions about sound and meditation with graded findings and sources ([references/evidence.md](references/evidence.md)).
- Turn the findings into design choices for a meditation brief, and label the rest craft.
- Review a meditation manifest against the evidence.
- Keep the evidence current; never upgrade a grade without new evidence.
- Hold the claims line: nothing here becomes copy that promises calm, healing, energy or effects on the brain.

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

- **Music doesn't seem to get in the way of guided mindfulness, and may warm it (C).** In a randomised five-day study of loving-kindness meditation (200 participants), adding music raised low-arousal and prosocial positive emotions without making meditation harder; harmony alone did as well as harmony with melody. An online study (54 participants) found guided mindfulness with music as effective as without.
- **Experience changes preference (C).** Experienced meditators preferred silence, then music without a distinct melody; novices preferred music without a distinct melody. So: no foreground melody; offer near-silence.
- **Singing bowls (C/D).** Four small studies with positive reports and risk of bias; the review couldn't recommend them (Stanhope & Weinstein 2020). A fine sound if wanted, not a reason.
- **Binaural beats and frequency claims (D).** Entrainment findings are inconsistent (Ingendoh et al. 2023); special frequencies (432 Hz, solfeggio) have no good evidence. Don't build on them.
- **Everything else is craft:** drones, slow evolution, very sparse events, the soundmark. The director's meditation row (quiet, few events, slow) is a sensible craft default; the relaxation evidence (slow tempo and pauses, B) is the nearest support.

## Inputs and outputs

**Input:** a meditation brief, a question, or a meditation manifest to review.

**Output:** a graded answer; design notes ("per meditation-research (grade or craft): …" in `brief.assumptions`); or a layer review.

## Workflow

1. **Name the practice and the listener:** guided or silent, mindfulness, loving-kindness, breath; novice or experienced.
2. **Read the evidence;** where none applies, say so and mark the choice craft.
3. **Write the design notes.** Defaults that follow: harmony or drone without a distinct melody (C); very sparse events (craft); quiet and slow (craft, near relaxation's B); a near-silent option for experienced meditators (C); no frequency or entrainment rationale (D).
4. **Follow the listener;** note conflicts once with their grade.
5. **Keep the reference current.**

## Tools and dependencies

- Web search to verify or update a study; the reference's URLs. relaxation-research for the tempo and nature-sound evidence that transfers.

## Quality gates

- [ ] Every finding used carries its grade and a checked source; the rest is labelled craft.
- [ ] No listener-facing text promises calm, healing, energy or brain effects; no frequency claims.
- [ ] No foreground melody unless the brief asks for one.

## Examples

**Question:** "Does music help meditation?"
Answer, short: the research is thin. A couple of studies find music without a strong melody doesn't distract from guided meditation and may add warmth (C); experienced meditators tend to prefer silence (C). Bowls, binaural beats and special frequencies don't have good evidence.

**Brief note (meditation):** "per meditation-research: a sustained pad with no distinct melody (C); events under one a minute (craft); a near-silent variant (C, experienced listeners)."

## Evaluation criteria

1. **Accuracy:** sampled citations match their papers.
2. **Honesty:** craft is never presented as evidence; thin evidence is called thin.
3. **No claims:** zero listener-facing texts promising an effect.

## Delegation guidance

| Need | Delegate to | Hand over |
|---|---|---|
| The brief and its defaults | soundscape-director | design notes, grades and craft labels |
| Tempo, nature sounds | relaxation-research | the brief |
| Meditating into sleep | sleep-research | the brief |
