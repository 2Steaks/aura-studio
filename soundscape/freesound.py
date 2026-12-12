"""Fill recording gaps from Freesound.

    export FREESOUND_API_KEY=...            # never commit the key
    python -m soundscape freesound fetch examples/woodland/manifest.json [--per-layer 3] [--dry-run]

For every recording source (including fallbacks and hybrid components) in the
manifest that the catalogue can't satisfy, search Freesound with the source's
text, keep CC0 / CC-BY only, download, and catalogue via `catalogue.add`
(segments auto-detected for event layers).

With an API key Freesound serves *previews* (lossy OGG/MP3, 44.1 kHz). Assets
are tagged `freesound-preview` and get the `lossy-preview` issue so a curator can
swap in originals later. Originals need an OAuth2 token in `FREESOUND_OAUTH_TOKEN`
(valid 24 hours); get one with

    export FREESOUND_CLIENT_ID=...          # the API credential's client id
    python -m soundscape freesound login    # prints the export line

Freesound's OAuth2 (learned 2026-12-04): PKCE is required (S256; an authorise link
without it returns `invalid_request`); the token exchange works as a public client,
with no client secret (sending the API key as the secret returns `invalid_client`).
With the callback URL `PERMISSION_GRANTED` the code is shown on that page.

Status: written against the documented Freesound APIv2; not yet exercised live
from this repo's CI (the build environment's IP is refused by Freesound).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

from .catalogue import add
from .render.assets import DEFAULT_CATALOGUE, Catalogue

API = "https://freesound.org/apiv2"
PERMISSION_GRANTED = "https://freesound.org/home/app_permissions/permission_granted/"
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
    req = urllib.request.Request(url, headers={"User-Agent": "aura-studio/0.1"})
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
        r = json.loads(_get(f"{API}/sounds/{sid}/?fields={FIELDS}", key, oauth=None if key else oauth))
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
        r = json.loads(_get(f"{API}/sounds/{sid}/?fields={FIELDS}", key, oauth=None if key else oauth))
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


def _mark_preview(catalogue_path, asset_id, issue="lossy-preview"):
    p = Path(catalogue_path)
    data = json.loads(p.read_text())
    for a in data["assets"]:
        if a["id"] == asset_id:
            a.setdefault("quality", {}).setdefault("issues", [])
            if issue not in a["quality"]["issues"]:
                a["quality"]["issues"].append(issue)
    p.write_text(json.dumps(data, indent=2) + "\n")


# ---------- filling the local audio cache ----------

def freesound_id(asset: dict) -> int | None:
    m = re.search(r"freesound\.org/s/(\d+)", asset.get("licence", {}).get("source_url", ""))
    return int(m.group(1)) if m else None


def fetch_audio(catalogue_path, key: str | None = None, oauth: str | None = None, ids=None, log=print) -> dict:
    """Download every catalogued file that is missing (or changed) from Freesound, and keep it
    only if its sha256 is the catalogued one. Audio is never committed (ADR-027): the
    catalogue pins the bytes, this fills the cache. Previews need an API key, originals an
    OAuth token. Returns {"ok": [...], "fetched": [...], "failed": [(id, why)]}."""
    import hashlib
    p = Path(catalogue_path)
    out: dict = {"ok": [], "fetched": [], "failed": []}
    for a in json.loads(p.read_text())["assets"]:
        if ids and a["id"] not in ids:
            continue
        f = p.parent / a["path"]
        if f.exists() and hashlib.sha256(f.read_bytes()).hexdigest() == a["sha256"]:
            out["ok"].append(a["id"])
            continue
        sid = freesound_id(a)
        preview = "lossy-preview" in a.get("quality", {}).get("issues", [])
        if sid is None and a["id"].startswith("inat-"):
            from . import inaturalist
            try:
                data = inaturalist.refetch(a)
            except (urllib.error.URLError, OSError, StopIteration, IndexError, KeyError) as e:
                out["failed"].append((a["id"], f"iNaturalist download: {e}"))
                continue
            if hashlib.sha256(data).hexdigest() != a["sha256"]:
                out["failed"].append((a["id"], "iNaturalist file differs from the catalogued sha256 (changed upstream, or another FFmpeg decoded the .m4a)"))
                continue
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
            out["fetched"].append(a["id"])
            log(f"  + {a['id']} ({len(data) / 1e6:.1f} MB)")
            continue
        why = (f"composed: render {a['composition']['project']} again, `music fit` it and catalogue the take (ADR-028)"
               if a.get("origin") == "composed" and sid is None else
               "no Freesound or iNaturalist source_url" if sid is None else
               "preview: set FREESOUND_API_KEY" if preview and not key else
               "original: set FREESOUND_OAUTH_TOKEN (python -m soundscape freesound login)" if not preview and not oauth else None)
        if why:
            out["failed"].append((a["id"], why))
            continue
        try:
            if preview:
                previews = json.loads(_get(f"{API}/sounds/{sid}/?fields=previews", key))["previews"]
                data = _get(previews["preview-hq-mp3" if f.suffix == ".mp3" else "preview-hq-ogg"])
            else:
                data = _get(f"{API}/sounds/{sid}/download/", oauth=oauth)
        except (urllib.error.URLError, OSError) as e:
            out["failed"].append((a["id"], f"download: {e}"))
            continue
        if hashlib.sha256(data).hexdigest() != a["sha256"]:
            out["failed"].append((a["id"], "downloaded file differs from the catalogued sha256 (changed on Freesound?)"))
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        out["fetched"].append(a["id"])
        log(f"  + {a['id']} ({len(data) / 1e6:.1f} MB)")
    return out


# ---------- OAuth2 sign-in (PKCE, public client) ----------

def pkce_pair() -> tuple[str, str]:
    """(code_verifier, code_challenge) for S256."""
    import base64
    import hashlib
    import secrets
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def authorize_url(client_id: str, challenge: str, redirect_uri: str = PERMISSION_GRANTED, state: str = "") -> str:
    q = {"client_id": client_id, "response_type": "code", "redirect_uri": redirect_uri,
         "code_challenge": challenge, "code_challenge_method": "S256"}
    if state:
        q["state"] = state
    return f"{API}/oauth2/authorize/?{urllib.parse.urlencode(q)}"


def exchange_code(client_id: str, code: str, verifier: str, redirect_uri: str = PERMISSION_GRANTED, post=None) -> dict:
    """Trade an authorisation code for {access_token, refresh_token, expires_in, ...}. No client secret."""
    body = urllib.parse.urlencode({"client_id": client_id, "grant_type": "authorization_code", "code": code,
                                   "code_verifier": verifier, "redirect_uri": redirect_uri}).encode()
    if post is None:
        def post(url, data):
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "aura-studio/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
    return json.loads(post(f"{API}/oauth2/access_token/", body))


def login(client_id: str, ask=input, log=print) -> dict:
    """Interactive sign-in: open the link, approve, paste the code shown. Returns the token response.
    The caller prints the export line; nothing is written to disk."""
    verifier, challenge = pkce_pair()
    log("Open this link, sign in and approve, then paste the code Freesound shows:\n")
    log(f"  {authorize_url(client_id, challenge)}\n")
    code = ask("code: ").strip()
    if not code:
        raise SystemExit("no code given")
    return exchange_code(client_id, code, verifier)


def key_from_env(oauth: str | None = None) -> str | None:
    """The API key; None when only an OAuth token is set (it authorises every API call too)."""
    k = os.environ.get("FREESOUND_API_KEY")
    if not k and oauth:
        return None
    if not k:
        raise SystemExit("set FREESOUND_API_KEY (https://freesound.org/apiv2/apply)")
    return k
