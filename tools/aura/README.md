# Material for AURA's own engine (ADR-033)

AURA only imports what this repo makes (ADR-031). Most of it arrives as a piece package
(`python -m soundscape aura export`, ADR-032). These tools make the rest: material AURA's built-in
engine plays (its beat, recorded lanes). They moved here from AURA's `tools/` on 2026-12-08 and write
into an AURA checkout: `AURA_ROOT`, else `../aura` beside this repo. Commit what they write in AURA.

| Folder | Makes | Writes into AURA |
|---|---|---|
| `beat-samples/` | The beat's recorded hits (AURA ADR 0022), rendered with the music-production skill | `public/beats/`, `src/engine/pulse/beat-bank.json` |
| `recorded/` | Recorded sets for a recipe's recorded lanes (AURA ADR 0025, 0026): the owner's or licensed recordings (`ingest.py`), one-shots made with the music-production skill (`oneshots.py`), composed phrase sets (`sets/`) | `public/recorded/<set>/`, `src/engine/recorded/recorded-sets.json` |
| `drafts/` | Nature-soundscape-designer designs once compiled into AURA Soundscapes (AURA ADR 0024), kept as references; Nature now comes from recorded pieces (AURA ADR 0029) | nothing |

The commands are in each script's docstring, run from this repo's root, e.g.
`AURA_ROOT=~/Sites/aura python tools/aura/beat-samples/compose.py`.
