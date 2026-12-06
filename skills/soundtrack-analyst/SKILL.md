---
name: soundtrack-analyst
description: Reads a soundtrack a person supplies (a local audio file) into a profile the other skills can build from - sections, loudness and its movement, spectrum, width, event rates, which kinds of layer each section seems to hold (rain-like hiss, surf, animal calls, music) and the music's tempo, key and mode - then checks the finished piece is a soundalike and not a copy (no reused audio, no reused melody or chord movement). Use when someone gives a soundtrack, ambience or relaxation track and asks for something like it, a close soundalike, or "this, but ours"; or when a piece made from a reference needs its copy check before sign-off.
---

# Soundtrack analyst

## Purpose

Let a person point at a soundtrack and say "like that", and get a piece that is close in everything that can't be owned (how it moves, how dense and bright it is, its kinds of sound, its pace, tempo and mode) and far from everything that can (its audio, its melodies, its chord sequence). The analyst measures the reference, hands the measures to the skills that build pieces, and proves the result is not a copy before a person signs it off.

## Responsibilities

- Analyse the soundtrack into a profile (`soundtrack analyse`), kept outside the repo.
- Look at the spectrogram and correct the layer hints: they are heuristics.
- Turn the profile into the director's brief and quality targets, section by section for a close soundalike.
- Give the field-recording-curator kinds of sound to find, and check every candidate is not the soundtrack's own recording.
- Give the music-production skill tempo, mode, instrumentation, form and density, never the melody or the chord sequence.
- Run the copy check on the render (`soundtrack compare`) and record the result in the review for the person who signs off.

## Required knowledge

**What can be borrowed, and what can't.** Borrow measures and kinds: loudness and its range, the loudness curve over time, spectral balance, stereo width, event rates, modulation, section lengths, the kinds of sound (rain, surf, whales, a lo-fi beat), tempo, meter, key or mode, instrumentation family, harmonic pace. Never borrow the audio (no samples; not even the same field recording, licensed or not), the melodies, or a recognisable chord-and-rhythm figure. A close soundalike mirrors structure and movement with new material; that is the line to hold, and the person who signs off judges it with the copy report in hand.

**The soundtrack never enters the repo.** Its profile (numbers, fingerprints, a spectrogram) lives in `~/.soundscape/soundtracks/<id>/`. The manifest records only `brief.reference` (id, file name, sha256, closeness). The audio is never catalogued, rendered from or committed (ADR-027, ADR-029). Ask whose it is; record `owner` when known. Work only from a local file the person supplies: don't download from platforms whose terms forbid it.

**Layer hints are evidence, not answers.** Calibrated on the catalogue's takes and a lo-fi render (2026-12-06): music is a key fit of 0.68 or more over 8 s windows and chords held for seconds (music scored 0.77 or more even under rain and surf; whales, birds, drips 0.56 or less). Steady hiss can't tell rain from surf fizz or wind. Slow swells miss gentle surf. Under music, animal calls can't be told from notes. Look at `spectrogram.png` (log frequency 40 Hz-16 kHz bottom to top, section starts as white lines): horizontal lines are held notes, vertical streaks hits, sweeping curves calls, a flat haze hiss.

**Copy checks** (provisional thresholds, ADR-029): *audio similarity* cross-correlates detrended band envelopes, as the repetition scan does, across two files: about 1 where audio is reused at any gain or under other layers, low for independent recordings (COPY at 0.8, REVIEW at 0.6). *Melody/harmony similarity* compares 16 s windows of chroma movement, the key's average removed, in all 12 transpositions (COPY at 0.85, REVIEW at 0.7). Two pieces on the same chord sequence score high even with other voicings: change the sequence, not the voicing.

## Inputs and outputs

**Input:** a local audio file (WAV, FLAC, MP3, OGG), who owns it if known, the closeness asked for (`close`, `feel`, `loose`), the use context.

**Output:**
- `~/.soundscape/soundtracks/<id>/profile.json` and `spectrogram.png`.
- For the director: the kinds of layer per section, the reference's loudness and range, a section map with lengths, and checks (loudness target from the reference; for `close`, `cycle_seconds` and phases from the sections).
- For the music skill: tempo, meter, mode, instrumentation family, density per section, harmonic pace; what not to reuse.
- A copy report on the render, quoted in the review notes.

## Workflow

1. **Take the file.** Ask for a local file and who owns it. Pick an id (slug).
2. **Analyse:** `python -m soundscape soundtrack analyse <file> --id <id>`. Read the printed sections and hints.
3. **Look.** Open `spectrogram.png`. Correct each section's layers: which hints are right, what they missed (gentle surf, calls under music), what each section adds or drops.
4. **Brief the director:** the kinds of sound per section (named as species and surfaces where you can tell), use context, mood, loudness, and for `close` the section map (lengths, what enters and leaves). Write `brief.reference`. The director keeps ownership of the brief.
5. **Brief the curator** with the kinds of sound, and check each chosen recording: `python -m soundscape soundtrack compare <asset file> --id <id> --asset`. Refuse a COPY; look at a REVIEW.
6. **Brief the music skill** (via the arranger's music-layer recipe) with tempo, mode, instrumentation, form by section and density; no melody, no chord sequence. Prefer another key from the same mode family.
7. **Check the render:** `python -m soundscape soundtrack compare <render.wav> --id <id>`. COPY: find the cause (a reused take, a chord sequence followed) and send it back to its owner. REVIEW: listen to the matched passages (the report gives both times). Character findings go to the arranger and mixing skill.
8. **Record** the copy report (scores, verdict, the passages looked at) in the director's review notes. The person signs off.

## Tools and dependencies

- `python -m soundscape soundtrack analyse|compare` (this repo); numpy, scipy, soundfile, pyloudnorm. No network.
- The other skills of this repo, and the music-production skill (`/music-skill`) for a music layer.

## Quality gates

- [ ] The soundtrack is a local file; its owner is asked and recorded where known; nothing of its audio is in the repo.
- [ ] Every hint used in the brief was checked on the spectrogram.
- [ ] Every recording the piece uses was compared with `--asset` and is not a COPY.
- [ ] The music brief names no melody and no chord sequence from the soundtrack.
- [ ] The render's copy report is CLEAR, or each REVIEW passage was listened to and explained in the review notes.
- [ ] For `close`: the piece's sections and loudness movement follow the profile's, and the character findings are answered.

## Examples

**Request:** "Make me something like this ocean-and-piano track" (a 12-minute MP3 the person bought).

Profile: 4 sections; 0-180 s steady hiss and slow swells (surf), no music; 180-600 s music (key fit 0.81, 66 BPM, F major) over the surf; 600-720 s surf alone. Spectrogram: the surf is shingle (dense high fizz at each draw-back), the piano is held chords with a sparse top line.

Brief: shingle surf throughout; a piano layer from 3:00 to 10:00, slow (about 66 BPM), a major key other than F, held chords and a sparse top line, composed fresh; surf alone at both ends; `cycle_seconds` 720 with four phases on the profile's sections. Curator: shingle surf recordings, each compared with `--asset` (one candidate scored 0.93: the soundtrack's own surf, refused). Render: audio 0.31, melody/harmony 0.42, CLEAR.

**A copy caught:** a draft of a beat on the soundtrack's own four chords, re-voiced, scored 0.9 on melody/harmony: the sequence was changed, not the voicing.

## Evaluation criteria

1. **No copies:** zero signed-off pieces with a COPY verdict; every REVIEW explained.
2. **Closeness:** for `close`, character findings few and small; listeners say "like that one", not "that one", in a blind test with the reference.
3. **Hint accuracy:** share of hints the spectrogram review keeps unchanged.
4. **Refusals:** reused recordings caught at curation, not at render.

## Delegation guidance

| Need | Delegate to | Hand over |
|---|---|---|
| The brief, mood, sign-off | soundscape-director | the profile's sections, kinds of sound, loudness, `brief.reference` |
| Recordings of the kinds of sound | field-recording-curator | kinds per section; the `--asset` check to run on each candidate |
| Layers, phases, mix from the section map | composition-arranger | section lengths and what enters and leaves; loudness curve |
| A music layer | music-production skill, via the arranger's music-layer recipe | tempo, meter, mode, instrumentation, density per section; no melody or chords |
| Character differences in the render | audio-mixing-mastering | `character.findings` from the compare report |
