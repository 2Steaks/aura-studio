"""Fill animal-call gaps from iNaturalist (ADR-034).

    python -m soundscape inaturalist fetch examples/woodland/manifest.json [--per-layer 3] [--dry-run]
    python -m soundscape inaturalist fetch <manifest> --layer event-robin --ids 418932800,...   # observation ids

No key needed. Observations are community-identified, so the species is checked by people
("research" grade = 2+ agreeing identifiers). Sounds carry their own licence, set by the
observer: only cc0 and cc-by are kept (most are cc-by-nc). The taxon comes from a
`genus-species` tag on the layer's search (e.g. `erithacus-rubecula`); without one the
search text is used, which matches observation text loosely.

Most uploads are phone recordings: expect to reject many on noise floor and sample rate.
Files are MP3, WAV or AAC (.m4a). libsndfile can't read AAC, so .m4a is decoded to WAV
with FFmpeg and the WAV is what the catalogue pins; such assets get `lossy-original`.
API etiquette: about one request a second, with a User-Agent.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path

from .catalogue import add
from .freesound import _get, _mark_preview, recording_sources
from .render.assets import DEFAULT_CATALOGUE, Catalogue

API = "https://api.inaturalist.org/v1"
LICENCES = {"cc0": "CC0", "cc-by": "CC-BY"}        # cc-by-nc, -sa, -nd and "all rights reserved" are refused
BINOMIAL = re.compile(r"^[a-z]+-[a-z]+$")


def licence_of(code: str | None) -> str | None:
    return LICENCES.get((code or "").lower())


def _api(path: str, **params) -> dict:
    time.sleep(1)                                   # iNaturalist asks for ~1 request/s
    q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    return json.loads(_get(f"{API}/{path}?{q}" if q else f"{API}/{path}"))


def taxon_of(src: dict) -> str | None:
    """'erithacus-rubecula' -> 'Erithacus rubecula'; the first two-word tag that iNaturalist knows."""
    for t in src["search"].get("tags", []):
        if BINOMIAL.match(t):
            return t.replace("-", " ").capitalize()
    return None


def taxon_id(name: str) -> int | None:
    """The species iNaturalist files `name` under, following renames (Troglodytes troglodytes is now
    Nannus troglodytes). `taxon_name=` on observations matches loosely: it returned Bewick's Wren
    for Troglodytes troglodytes (2026-12-08), so resolve the id and search by that."""
    for t in _api("taxa", q=name, rank="species,subspecies", per_page=5)["results"]:
        if name.lower() in (t["name"].lower(), (t.get("matched_term") or "").lower()):
            return t["id"]
    return None


def search(src: dict, n: int = 30) -> list[tuple[dict, dict]]:
    """(observation, sound) pairs with a usable licence, most-voted first."""
    taxon = taxon_of(src)
    tid = taxon_id(taxon) if taxon else None
    if taxon and tid is None:
        return []                                   # a species iNaturalist doesn't know: no loose fallback
    r = _api("observations", sounds="true", sound_license="cc0,cc-by", quality_grade="research",
             taxon_id=tid, q=None if taxon else src["search"]["text"], order_by="votes", per_page=n)
    return [(o, s) for o in r["results"] for s in o.get("sounds", [])
            if licence_of(s.get("license_code")) and not s.get("hidden") and s.get("file_url")
            and (tid is None or tid == (o.get("taxon") or {}).get("id") or tid in (o.get("taxon") or {}).get("ancestor_ids", []))]


def download(sound: dict, dest_dir: Path) -> tuple[Path, bool]:
    """Fetch a sound's file into dest_dir as something libsndfile reads. Returns (path, decoded_from_aac)."""
    url = sound["file_url"]
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower() or ".mp3"
    raw = dest_dir / f"inat-{sound['id']}{suffix}"
    raw.write_bytes(_get(url))
    if suffix not in (".m4a", ".mp4", ".aac"):
        return raw, False
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit(f"inat-{sound['id']} is AAC (.m4a): install FFmpeg to decode it")
    wav = raw.with_suffix(".wav")
    subprocess.run([exe, "-loglevel", "error", "-y", "-i", str(raw), "-map_metadata", "-1", "-bitexact",
                    "-c:a", "pcm_s16le", str(wav)], check=True)
    return wav, True


def _ingest(o: dict, s: dict, layer: dict, src: dict, catalogue_path, log) -> dict:
    asset_id = f"inat-{s['id']}"
    taxon = o.get("taxon") or {}
    who = (o.get("user") or {}).get("name") or (o.get("user") or {}).get("login", "unknown")
    with tempfile.TemporaryDirectory() as d:
        f, decoded = download(s, Path(d))
        tags = sorted(set(src["search"].get("tags", [])) | {"inaturalist"})
        name = taxon.get("preferred_common_name") or taxon.get("name", "")
        a = add(str(f), asset_id, tags, licence_of(s["license_code"]), catalogue_path=catalogue_path,
                description=f"{name} ({o.get('place_guess') or 'unknown place'}, {o.get('observed_on') or 'undated'})",
                species=taxon.get("name"), attribution=f"{who} (iNaturalist)",
                source_url=f"https://www.inaturalist.org/observations/{o['id']}",
                segments="auto" if layer["behaviour"] == "intermittent" else None)
    if decoded or f.suffix == ".mp3":
        _mark_preview(catalogue_path, asset_id, issue="lossy-original")
    log(f"  + {asset_id} {a['description'][:50]} ({a['licence']['type']}, {who}, "
        f"{a['technical']['sample_rate']} Hz, noise {a['technical']['noise_floor_dbfs']} dBFS, "
        f"{len(a.get('segments', []))} segments)")
    return a


def fetch(manifest: dict, catalogue_path=DEFAULT_CATALOGUE, per_layer: int = 3,
          dry_run: bool = False, log=print) -> list[dict]:
    """Automatic gap filling for layers that name a species. Listen before keeping the picks."""
    cat = Catalogue.load(catalogue_path)
    added = []
    for layer, src in recording_sources(manifest):
        if cat.find(src):
            log(f"{layer['id']}: already satisfied")
            continue
        allowed = set(src.get("requirements", {}).get("licence", ["CC0", "CC-BY"]))
        hits = [(o, s) for o, s in search(src) if licence_of(s["license_code"]) in allowed]
        picks = hits[:per_layer]
        log(f"{layer['id']}: taxon {taxon_of(src) or '(none; text search)'}, {len(hits)} usable sounds "
            f"({', '.join(f'obs {o['id']}/inat-{s['id']}' for o, s in picks)})")
        for o, s in picks:
            if dry_run or any(a["id"] == f"inat-{s['id']}" for a in Catalogue.load(catalogue_path).assets):
                continue
            added.append(_ingest(o, s, layer, src, catalogue_path, log))
    return added


def fetch_ids(manifest: dict, layer_id: str, observation_ids: list[int], catalogue_path=DEFAULT_CATALOGUE,
              log=print) -> list[dict]:
    """Catalogue the usable sounds of curator-chosen observations for one layer."""
    layer = next(l for l in manifest["layers"] if l["id"] == layer_id)
    src = next(s for l, s in recording_sources(manifest) if l["id"] == layer_id)
    allowed = set(src.get("requirements", {}).get("licence", ["CC0", "CC-BY"]))
    added = []
    for oid in observation_ids:
        for o in _api(f"observations/{oid}")["results"]:
            for s in o.get("sounds", []):
                lic = licence_of(s.get("license_code"))
                if lic is None or lic not in allowed:
                    log(f"  - inat-{s['id']} (obs {oid}): licence {s.get('license_code')} not usable")
                elif any(a["id"] == f"inat-{s['id']}" for a in Catalogue.load(catalogue_path).assets):
                    log(f"  = inat-{s['id']} already catalogued")
                else:
                    added.append(_ingest(o, s, layer, src, catalogue_path, log))
    return added


def observation_id(asset: dict) -> int | None:
    m = re.search(r"inaturalist\.org/observations/(\d+)", asset.get("licence", {}).get("source_url", ""))
    return int(m.group(1)) if m else None


def refetch(asset: dict) -> bytes:
    """The bytes `catalogue fetch` compares with the catalogued sha256 (decoded again if it was AAC)."""
    sid = int(asset["id"].removeprefix("inat-"))
    o = _api(f"observations/{observation_id(asset)}")["results"][0]
    s = next(s for s in o["sounds"] if s["id"] == sid)
    with tempfile.TemporaryDirectory() as d:
        f, _ = download(s, Path(d))
        return f.read_bytes()
