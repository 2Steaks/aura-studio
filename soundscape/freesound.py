"""Fill recording gaps from Freesound.

    export FREESOUND_API_KEY=...            # never commit the key
    python -m soundscape freesound fetch examples/woodland/manifest.json [--per-layer 3] [--dry-run]

For every recording source (including fallbacks and hybrid components) in the
manifest that the catalogue can't satisfy, search Freesound with the source's
text, keep CC0 / CC-BY only, download, and catalogue via `catalogue.add`
(segments auto-detected for event layers).

With an API key Freesound serves *previews* (lossy OGG/MP3, 44.1 kHz). Assets
are tagged `freesound-preview` and get the `lossy-preview` issue so a curator can
swap in originals later; originals need an OAuth2 token (`--oauth-token`).

Status: written against the documented Freesound APIv2; not yet exercised live
from this repo's CI (the build environment's IP is refused by Freesound).
"""
from __future__ import annotations

import json
import os
import tempfile
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

from .catalogue import add
from .render.assets import DEFAULT_CATALOGUE, Catalogue

API = "https://freesound.org/apiv2"
FIELDS = "id,name,license,username,duration,samplerate,avg_rating,num_ratings,previews,tags,url"


def licence_of(url: str) -> str | None:
    """Map Freesound's licence URL to the catalogue's licence types; None = not usable."""
    u = url.lower()
    if "publicdomain/zero" in u:
        return "CC0"
    if "/licenses/by/" in u:            # plain BY only; by-nc, by-nd, sampling+ are rejected
        return "CC-BY"
    return None


def _get(url: str, key: str | None = None, oauth: str | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "soundscape-skills/0.1"})
    if oauth:
        req.add_header("Authorization", f"Bearer {oauth}")
    elif key:
        req.add_header("Authorization", f"Token {key}")
    import time

    import http.client
    for attempt in range(5):              # 5xx and cut-off transfers happen; retry with backoff
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == 4:
                raise
        except (urllib.error.URLError, TimeoutError, http.client.IncompleteRead):
            if attempt == 4:
                raise
        time.sleep(3 * (attempt + 1))


def search(text: str, key: str, min_sr: int = 44100, min_dur: float = 2, max_dur: float = 600, n: int = 15) -> list[dict]:
    flt = (f'license:("Creative Commons 0" OR "Attribution") samplerate:[{min_sr} TO *] '
           f'duration:[{min_dur} TO {max_dur}]')
    q = urllib.parse.urlencode({"query": text, "filter": flt, "fields": FIELDS, "sort": "rating_desc", "page_size": n})
    return json.loads(_get(f"{API}/search/text/?{q}", key))["results"]


def recording_sources(manifest: dict):
    """(layer, source) for every recording source in the manifest, incl. fallbacks and hybrid parts."""
    def walk(src):
        if src["type"] == "hybrid":
            for c in src["components"]:
                yield from walk(c["source"])
            return
        if src["type"] == "recording":
            yield src
        for f in src.get("fallbacks", []):
            yield from walk(f)
    for layer in manifest["layers"]:
        for src in walk(layer["source"]):
            yield layer, src


def search_relaxed(text: str, key: str, exclude_tags=(), **kw) -> list[dict]:
    """Freesound ANDs query words, so long descriptive queries return nothing.
    Drop words from the end until something matches; then drop results carrying an
    excluded tag (hyphens ignored: 'dawn-chorus' also excludes 'dawnchorus')."""
    words = text.split()
    results: list[dict] = []
    while words and not results:
        results = search(" ".join(words), key, **kw)
        words = words[:-1]
    bad = {t.replace("-", "").lower() for t in exclude_tags}
    return [r for r in results if not bad & {t.replace("-", "").lower() for t in r.get("tags", [])}]


def _ingest(r: dict, layer: dict, src: dict, catalogue_path, oauth: str | None, log) -> dict:
    asset_id = f"fs-{r['id']}"
    if oauth:
        data, suffix, preview = _get(f"{API}/sounds/{r['id']}/download/", oauth=oauth), Path(r["name"]).suffix or ".wav", False
    else:
        url = r["previews"].get("preview-hq-ogg") or r["previews"]["preview-hq-mp3"]
        data, suffix, preview = _get(url), Path(urllib.parse.urlparse(url).path).suffix, True
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / f"{asset_id}{suffix}"
        f.write_bytes(data)
        tags = sorted(set(src["search"].get("tags", [])) | {"freesound"} | ({"freesound-preview"} if preview else set()))
        a = add(str(f), asset_id, tags, licence_of(r["license"]), catalogue_path=catalogue_path,
                description=r["name"], attribution=f"{r['username']} (Freesound)",
                source_url=f"https://freesound.org/s/{r['id']}/",
                segments="auto" if layer["behaviour"] == "intermittent" else None)
    if preview:
        _mark_preview(catalogue_path, asset_id)
    log(f"  + {asset_id} {r['name'][:50]} ({licence_of(r['license'])}, {r['username']}, {len(a.get('segments', []))} segments)")
    return a


def fetch(manifest: dict, key: str, catalogue_path=DEFAULT_CATALOGUE, per_layer: int = 3,
          oauth: str | None = None, dry_run: bool = False, log=print) -> list[dict]:
    """Automatic gap filling. Prefer `fetch_ids` after a human/curator has listened."""
    cat = Catalogue.load(catalogue_path)
    added = []
    for layer, src in recording_sources(manifest):
        if cat.find(src):
            log(f"{layer['id']}: already satisfied")
            continue
        req = src.get("requirements", {})
        allowed = set(req.get("licence", ["CC0", "CC-BY"]))
        results = search_relaxed(src["search"]["text"], key, src["search"].get("exclude_tags", []),
                                 min_sr=req.get("min_sample_rate", 44100), min_dur=req.get("min_duration_s", 2))
        picks = [r for r in results if licence_of(r["license"]) in allowed][:per_layer]
        log(f"{layer['id']}: {len(results)} results, {len(picks)} usable ({', '.join(str(p['id']) for p in picks)})")
        for r in picks:
            if dry_run or any(a["id"] == f"fs-{r['id']}" for a in Catalogue.load(catalogue_path).assets):
                continue
            added.append(_ingest(r, layer, src, catalogue_path, oauth, log))
    return added


def fetch_ids(manifest: dict, layer_id: str, ids: list[int], key: str, catalogue_path=DEFAULT_CATALOGUE,
              oauth: str | None = None, log=print) -> list[dict]:
    """Catalogue specific, curator-chosen Freesound sounds for one layer."""
    layer = next(l for l in manifest["layers"] if l["id"] == layer_id)
    src = next(s for l, s in recording_sources(manifest) if l["id"] == layer_id)
    added = []
    for sid in ids:
        r = json.loads(_get(f"{API}/sounds/{sid}/?fields={FIELDS}", key))
        lic = licence_of(r["license"])
        if lic is None or lic not in set(src.get("requirements", {}).get("licence", ["CC0", "CC-BY"])):
            log(f"  - {sid}: licence {r['license']} not usable")
            continue
        if any(a["id"] == f"fs-{sid}" for a in Catalogue.load(catalogue_path).assets):
            log(f"  = fs-{sid} already catalogued")
            continue
        added.append(_ingest(r, layer, src, catalogue_path, oauth, log))
    return added


def fetch_reference(ids: list[int], scene_tags: list[str], key: str, catalogue_path, oauth: str | None = None, log=print) -> list[dict]:
    """Add professionally recorded environments to the reference library (benchmarks, A/B 'real' clips).
    Reference assets must never also be used as layer sources."""
    added = []
    for sid in ids:
        r = json.loads(_get(f"{API}/sounds/{sid}/?fields={FIELDS}", key))
        if licence_of(r["license"]) is None:
            log(f"  - {sid}: licence not usable")
            continue
        if any(a["id"] == f"ref-{sid}" for a in Catalogue.load(catalogue_path).assets):
            continue
        url = r["previews"].get("preview-hq-ogg") or r["previews"]["preview-hq-mp3"]
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / f"ref-{sid}{Path(urllib.parse.urlparse(url).path).suffix}"
            f.write_bytes(_get(f"{API}/sounds/{sid}/download/", oauth=oauth) if oauth else _get(url))
            a = add(str(f), f"ref-{sid}", sorted(set(scene_tags) | {"reference", "freesound"}), licence_of(r["license"]),
                    catalogue_path=catalogue_path, description=r["name"],
                    attribution=f"{r['username']} (Freesound)", source_url=f"https://freesound.org/s/{sid}/")
        if not oauth:
            _mark_preview(catalogue_path, f"ref-{sid}")
        log(f"  + ref-{sid} {r['name'][:60]} ({licence_of(r['license'])}, {r['username']})")
        added.append(a)
    return added


def _mark_preview(catalogue_path, asset_id):
    p = Path(catalogue_path)
    data = json.loads(p.read_text())
    for a in data["assets"]:
        if a["id"] == asset_id:
            a.setdefault("quality", {}).setdefault("issues", [])
            if "lossy-preview" not in a["quality"]["issues"]:
                a["quality"]["issues"].append("lossy-preview")
    p.write_text(json.dumps(data, indent=2) + "\n")


def key_from_env() -> str:
    k = os.environ.get("FREESOUND_API_KEY")
    if not k:
        raise SystemExit("set FREESOUND_API_KEY (https://freesound.org/apiv2/apply)")
    return k
