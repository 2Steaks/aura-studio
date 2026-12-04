---
name: soundscape-preference-learner
description: Learns one listener's soundscape tastes from their listening-test answers and comments, stores them with evidence in ~/.soundscape/preferences, and applies them to new or revised composition manifests. Use when a listener pastes listening-test results or gives feedback on a soundscape ("too busy", "lower the rain", "that whirring"), when starting a soundscape for a known listener, or when someone asks what a listener likes or why a piece was changed for them.
license: MIT
metadata:
  phase: "5"
  owns: "~/.soundscape/preferences/<listener>.json"
---

# Soundscape preference learner

## Purpose

Listeners say what they want in a few words after each test: "gentle, with the occasional droplet", "too busy and noisy", "bird a little too loud". This skill turns those words into **stored, evidenced, reusable preferences**, so the next piece for that listener starts where the last one ended instead of relearning the same lessons over five rounds.

## Responsibilities

- Decode test results into observations (which clip was picked, which comment goes with which clip).
- Turn observations into preferences: the listener's words, one rule, scope, evidence for and against, status.
- Keep preferences honest: tentative until the evidence agrees, retired when contradicted, never stronger than what was said.
- Apply preferences to a manifest as a reviewable list of changes, and hand that list to the director.
- Answer "what does this listener like, and why do you think so?" from the file.

## Required knowledge

**Comments often describe the other clip.** In identify trials listeners pick the real clip and comment on the fake: "make the rain much more gentle" (ab-004) was about the render they did *not* pick. Always read `choice` and `other` before assigning a comment.

**An identify pick is not a like.** Observations carry `kind`: in `identify` trials the choice is the clip *judged real*; read taste from comments and comfort ratings there. Only `prefer` trials are direct votes.

**Words to rules.** One preference, one rule kind (see [references/feedback-to-rules.md](references/feedback-to-rules.md)):

| Kind | Effect | Example from a real listener's tests |
|---|---|---|
| `texture-under-bed-db` | textures at least N dB under the bed, including evolution phases that raise them | "rain much more gentle, occasional droplet" → 10 |
| `event-under-bed-db` | events (by source tag) quieter than the bed by N dB | "bird a little too loud" → birdsong, 6 |
| `max-layers` | cut the quietest non-bed layers (never beds) | "prefer [raw] for gentleness" → 2 |
| `max-loudness-lufs` | ceiling on the target (not an offset: idempotent) | "lower its volume" → -27 |
| `avoid-tags` / `avoid-assets` | exclude by search tag, and drop pinned recordings whose catalogue tags or quality flags match (`hum`, `traffic`, `machinery`→`machine-tone`) / drop named recordings | "bug buzzing" → insects; "hum" → drops the hum-flagged wind take |
| `prefer-assets` | suggest a loved recording for a scene | "nice and gentle" → fs-277466 |
| `note` | guidance the director reads; never applied | "only the birds sound real" |

**Taste is not quality.** Hum, whirring and static were *recording faults* (field-recording-curator fixes those for every listener); the taste behind them, "no mechanical noise", is still worth keeping because it sets how strict to be. Don't turn a fault into a personal preference alone.

**Evidence decides status.** `active`: consistent evidence, applied. `tentative`: split or single evidence; reported only when it would change something. `retired`: contradicted by later tests; kept for history. Count `against` honestly: one listener picked rev 8 (fewer layers) twice "for gentleness" but rev 10/11 twice too, so `max-layers 2` stays tentative.

**Scope.** Use `use_context` (calm contexts: sleep, relaxation, meditation, background) and `scene_tags` (matched in the manifest id or biome). A taste stated about a woodland doesn't automatically apply to the sea.

## Inputs and outputs

**Input:** a listening-test folder with `key.json` and `results/<listener>.json`, chat feedback, or a manifest to personalise.

**Output:** `~/.soundscape/preferences/<listener>.json` (schema: `schemas/preferences.schema.json`), and for a manifest, a list of `APPLIED`/`SUGGEST` changes, each naming its preference. A worked file from five real tests: `evaluations/listener-preferences/ben.json`.

## Workflow

**After a listening test**
1. `python -m soundscape prefs evidence <test-folder> --listener <id>` (a folder with `key.json`, `results/*.json` and ideally `spec.json`), or with loose files: `prefs evidence --key k.json --results r.json [--spec s.json] --listener <id>`. Decodes every answered trial into `observations` (skips ones already used).
2. For each observation with a comment or a telling choice: find which clip the comment is about, then match an existing preference (add to `evidence` or `against`) or write a new one with the listener's words as `statement`.
3. Set status from the evidence; remove used observations; save. Leave unclear ones as observations.
4. Tell the listener in two or three lines what you learned, in their words, and what you'll do with it.

**Personalising a manifest**
5. `python -m soundscape prefs apply <manifest> --listener <id> [-o new.json]` (reads the asset catalogue so avoid rules reach pinned recordings). Active rules apply; tentative and note rules come back as suggestions. Don't go further than the rules by hand (swapping a bed recording is the arranger's call): report it as a suggestion.
6. Hand the change list to soundscape-director. Applied changes bump the revision and set `status: review`: the listener signs off, not you.

**Feedback in chat** ("quieter please") is evidence too: record it with `test: "chat"` and the date.

## Tools and dependencies

- `python -m soundscape prefs show|evidence|apply --listener <id>` and `soundscape/preferences.py` (this repo).
- Storage: `~/.soundscape/preferences/` only. Outside the skill so tastes survive skill updates and work with read-only installs.
- Results come from audio-quality-engineer's blind tests (`abtest build|analyse`).

## Quality gates

- [ ] Every preference quotes the listener (or closely paraphrases, brackets marking added words) and has ≥ 1 evidence item.
- [ ] Comments were assigned using the decoded `choice`/`other`, not clip numbers.
- [ ] `against` lists every contrary result; split evidence → `tentative`.
- [ ] Rules are ceilings/floors, never offsets (applying twice changes nothing).
- [ ] No preference written from a recording fault alone; faults went to field-recording-curator.
- [ ] Applied changes went back to `review`; the listener signs off.
- [ ] Nothing sensitive about the listener is stored: tastes and test evidence only.

## Examples

**Observation → preference** (ab-005, gentle-vs-rev8): picked "rev 8 (dripping beds)", other "rev 9 (calm base…)", comment "Clip 2 is too busy and noisy". Clip 2 was rev 9. Evidence for `fewer-layers`.

**Apply** (the worked file `evaluations/listener-preferences/ben.json` on woodland-endless rev 11):
```
SUGGEST fewer-layers | 3 layers > 2: cut texture-canopy-wind (tentative: 4 for, 2 against)
SUGGEST recorded-not-synthesised | consider: Prefer field recordings to synthesised layers
```
On the standard woodland the same file applies `max-loudness-lufs` (-24 → -27) and suggests fs-277466 for the bed.

**Not a preference:** "Background hum is quite intense" → the curator flags `hum` on two recordings; the preference `no-mechanical-noise` only records that this listener notices it.

## Evaluation criteria

1. **Rounds saved:** listening rounds from first render to sign-off for a known listener vs a new one.
2. **Prediction:** in the next test, share of the listener's choices the stored preferences predicted.
3. **Faithfulness:** a reviewer reading statement + evidence agrees the rule follows from them.
4. **Stability:** active preferences rarely retired; tentative ones resolve within two tests.

## Delegation guidance

- Turning changes into a revised piece and getting sign-off → **soundscape-director**.
- Comments that point at a recording fault (hum, whirring, static, clicks) → **field-recording-curator** / **audio-quality-engineer**.
- New listening tests to settle a tentative preference → **audio-quality-engineer** (a `prefer` trial isolating that one change).
- Layer cuts and level changes beyond what a rule does → **composition-arranger** / **audio-mixing-mastering**.
