# Recording sources

Checked 2026-12-08 (ADR-034). Licences change: re-read a source's terms before a release.

| Source | Use for | Licence in the catalogue | How it gets in | Re-fetch |
|---|---|---|---|---|
| Freesound | beds, textures, events | `CC0` / `CC-BY` per sound (NC is common: check each) | `freesound fetch` | automatic (key or OAuth token) |
| iNaturalist | animal calls (one species per observation) | `CC0` / `CC-BY` per sound (most are NC) | `inaturalist fetch` | automatic, no key |

## iNaturalist

- Observations are identified by the community; `research` grade means at least two identifiers agree, so the species is more trustworthy than a Freesound tag.
- The fetcher resolves the layer's `genus-species` tag to an iNaturalist taxon id first. Names change (Troglodytes troglodytes is filed as Nannus troglodytes), and the API's `taxon_name=` matches loosely (it returned Bewick's Wren for the Eurasian wren).
- Files are MP3, WAV or AAC. AAC (.m4a) is decoded to WAV with FFmpeg and flagged `lossy-original`, like MP3 uploads.
- Most are phone recordings: in the first live test (robin, wren) every pick was flagged `wind-noise` or `hum`, and noise floors were -44 to -62 dBFS. Screen hard, keep the rare clean one, and use `--ids` once you have listened.
- Attribution: the observer's name + "(iNaturalist)", source URL the observation page.

## Not used

Nothing is downloaded by hand: every source must re-download automatically.

- BigSoundBank (CC0, but its robots.txt forbids automated audio downloads).
- Sonniss GDC bundles (bundle download only; also no standalone redistribution and no AI training).
- BBC Sound Effects (RemArc licence: personal, educational, research only).
- xeno-canto (mostly CC-BY-NC-SA; its CC-BY minority is not wired up).
- Pixabay sounds (unclear provenance of uploads), Epidemic Sound and Artlist (licensed to content creators, not for shipping inside an app).
