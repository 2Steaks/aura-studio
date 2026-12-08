"""The package AURA imports (ADR-032): one zip per signed-off piece, all AURA needs and nothing of
this repo's machinery.

    python -m soundscape aura export examples/<piece>/manifest.json [-o dist/<id>.aura.zip] [--draft]

Inside:
  package.json         what the package is: piece, revision, status, the engine's decisions version, the
                       sample rate, the loudness calibration, the `aura` block (category, title,
                       description, icon, labels, bed), credits, and an index of everything below
  manifest.json        the manifest as signed off
  catalogue.json       the catalogue entries it plays, in catalogue order, each with `frames` at the
                       manifest's rate
  recordings/<id>.flac each recording at the manifest's rate (24-bit, lossless), whole: the frames the
                       plans count; `region` in package.json is the stretch the piece plays
  plans/*.plan.json    every engine decision for [0, 3600) s and around the first cycle wrap, at the
                       piece's seed and seed 7: AURA's port is held to them, decision for decision
  reference/*.flac     this engine's render of one stretch, whole and layer by layer, at the calibrated
                       level and before any limiter: AURA's render is compared with it

AURA encodes the recordings into its own player's format; nothing here knows that format.
"""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf

from .manifest import validate
from .render.assets import Catalogue
from .render.engine import ENGINE_DECISIONS_VERSION, Engine
from .render.plan import plan
from .render.stream import calibrate

FORMAT = "soundscape-aura-package/1"
ROOT = Path(__file__).resolve().parents[1]
SHIPPABLE_LICENCES = {"CC0", "CC-BY", "public-domain", "owned", "licensed"}
PLAN_SEEDS_EXTRA = (7,)
PLAN_SPAN_S = 3600
REFERENCE_START_S = 1000.0
REFERENCE_SECONDS = 120.0
RENDER_CHUNK_S = 60.0


class Refused(Exception):
    """The piece can't be packaged; the message says why."""


def _skills_commit() -> str:
    try:
        rev = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "examples", "assets/catalogue.json"],
                               cwd=ROOT, capture_output=True, text=True).stdout.strip()
        return rev + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _flac(audio: np.ndarray, sr: int) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, np.clip(audio, -1.0, 1.0), sr, format="FLAC", subtype="PCM_24")
    return buf.getvalue()


def _render(engine: Engine, start: float, seconds: float, gain_db: float, solo: str | None) -> np.ndarray:
    """The stream player's pre-limiter audio for [start, start + seconds), one layer or all."""
    keep = (lambda lid, role, tt: np.ones(len(tt)) if lid == solo else np.zeros(len(tt))) if solo else None
    parts, t = [], start
    while t < start + seconds - 1e-9:
        t1 = min(start + seconds, t + RENDER_CHUNK_S)
        mix, _ = engine.render_window(t, t1, layer_gain=keep)
        parts.append(mix[: int(round((t1 - t) * engine.sr))])
        t = t1
    return np.concatenate(parts) * 10 ** (gain_db / 20)


def _credit(a: dict) -> str | None:
    """The credit line AURA shows (Settings → Credits) for a CC BY recording, as AURA words it."""
    lic = a["licence"]
    if not lic["type"].startswith("CC-BY"):
        return None
    who = lic.get("attribution", "unknown")
    where = f", {lic['source_url']}" if lic.get("source_url") else ""
    return f"Recording {a['id']} by {who}{where} (CC BY)."


def check(m: dict, draft: bool) -> list[str]:
    """Why this manifest can't be packaged for AURA (empty: it can)."""
    problems = []
    status = m.get("status")
    if status != "approved" and not (draft and status == "review"):
        problems.append(f"status is {status}: only approved pieces are packaged (--draft takes review, for development only)")
    rep = validate(m, profile="aura")
    problems += [f"{i.path}: {i.message}" for i in rep.errors]
    problems += [f"{i.path}: {i.message}" for i in rep.warnings if i.message.startswith("aura:")]
    return problems


def export(manifest_path: Path, out: Path | None = None, draft: bool = False,
           reference_start: float = REFERENCE_START_S, reference_seconds: float = REFERENCE_SECONDS,
           catalogue: Catalogue | None = None, log=print) -> Path:
    m = json.loads(Path(manifest_path).read_text())
    problems = check(m, draft)
    if problems:
        raise Refused("\n  " + "\n  ".join(problems))
    cat = catalogue or Catalogue.load(verify_files=False)
    e = Engine(m, cat)
    sr, n = e.sr, e._segment_len()
    pid = m["id"]

    used: dict[str, dict] = {}
    for lid, comps in e.used.items():
        for _, res in comps:
            for a in res.assets:
                used[a["id"]] = a
                if not draft and "lossy-preview" in a.get("quality", {}).get("issues", []):
                    problems.append(f"layer {lid}: {a['id']} is a lossy preview (catalogue the original, or --draft)")
                if a["licence"]["type"] not in SHIPPABLE_LICENCES:
                    problems.append(f"layer {lid}: {a['id']} is licensed {a['licence']['type']}, which AURA can't ship")
    sequential = {a["id"] for lid, layer in e.layers.items() if layer.get("continuity", {}).get("order") == "sequential"
                  for _, res in e.used[lid] for a in res.assets}
    recordings, files = [], {}
    for aid in sorted(used):
        a = used[aid]
        path = cat.base / a["path"]
        if not path.exists():
            problems.append(f"{aid}: not in the cache ({path}): `python -m soundscape catalogue fetch`")
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != a["sha256"]:
            problems.append(f"{aid}: the cached file's sha256 differs from the catalogue's")
            continue
        audio = e._asset_audio(a)
        regions = [r for r in (a.get("segments") or []) if (r["end_s"] - r["start_s"]) * sr >= n]
        if regions:
            start = min(int(r["start_s"] * sr) for r in regions)
            end = min(len(audio), max(int(r["end_s"] * sr) for r in regions))
        else:
            start, end = 0, len(audio)
        layer_ids = [lid for lid, comps in e.used.items() for _, res in comps if any(x["id"] == aid for x in res.assets)]
        if any(e.layers[lid]["behaviour"] == "continuous" for lid in layer_ids) and end - start < n:
            problems.append(f"{aid}: shorter than a segment ({n / sr:.0f} s): AURA's player doesn't loop takes")
        name = f"recordings/{aid}.flac"
        files[name] = _flac(audio, sr)
        recordings.append({"asset": aid, "file": name, "frames": len(audio), "region": {"start_frame": start, "end_frame": end},
                           "sequential": aid in sequential, "sha256": hashlib.sha256(files[name]).hexdigest()})
        log(f"  {aid}: {len(audio) / sr:.1f} s, region {start / sr:.1f}-{end / sr:.1f} s")
    if problems:
        raise Refused("\n  " + "\n  ".join(problems))

    entries = [dict(a, frames=len(e._asset_audio(a))) for a in cat.assets if a["id"] in used]
    files["catalogue.json"] = json.dumps({"sample_rate": sr, "assets": entries}, indent=2, ensure_ascii=False).encode()
    files["manifest.json"] = json.dumps(m, indent=2, ensure_ascii=False).encode()

    plans = []
    cycle = m["duration"]["cycle_seconds"]
    for seed in (m["seed"], *[s for s in PLAN_SEEDS_EXTRA if s != m["seed"]]):
        for suffix, (a0, a1) in (("", (0, PLAN_SPAN_S)), ("-cycle", (cycle - 30, cycle + 30))):
            name = f"plans/{pid}-{seed}{suffix}.plan.json"
            files[name] = json.dumps(plan(m, a0, a1, seed=seed, catalogue=cat), indent=1).encode()
            plans.append({"file": name, "seed": seed, "from_s": a0, "to_s": a1})
    log(f"  {len(plans)} plans (seeds {', '.join(str(p['seed']) for p in plans[::2])})")

    gain = round(calibrate(e), 3)
    rendered = [lid for lid in e.layers if e.used[lid]]
    reference = {"start_s": reference_start, "seconds": reference_seconds, "gain_db": gain, "files": {}}
    for solo in (None, *rendered):
        name = f"reference/{solo or 'whole'}.flac"
        files[name] = _flac(_render(e, reference_start, reference_seconds, gain, solo), sr)
        reference["files"][solo or "whole"] = name
    log(f"  reference: {reference_seconds:.0f} s from {reference_start:.0f} s, whole and {len(rendered)} layers")

    aura = m["aura"]
    package = {
        "format": FORMAT,
        "piece": pid, "revision": m["provenance"]["revision"], "status": m["status"], "draft": draft,
        "skills_commit": _skills_commit(),
        "engine_decisions_version": ENGINE_DECISIONS_VERSION,
        "sample_rate": sr, "calibration_db": gain,
        "aura": aura,
        "composed": sorted(aid for aid, a in used.items() if a.get("origin") == "composed"),
        "credits": [c for c in (_credit(used[aid]) for aid in sorted(used)) if c],
        "recordings": recordings, "plans": plans, "reference": reference,
    }
    out = Path(out or ROOT / "dist" / f"{pid}.aura.zip")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("package.json", json.dumps(package, indent=2, ensure_ascii=False), compress_type=zipfile.ZIP_DEFLATED)
        for name, data in files.items():
            z.writestr(name, data, compress_type=zipfile.ZIP_STORED if name.endswith(".flac") else zipfile.ZIP_DEFLATED)
    what = (f"the Nature grid's {aura['source']}" if aura.get("kind") == "nature-source"
            else f"{aura['title']} ({aura['category']})")
    log(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB): {what}, "
        f"{len(recordings)} recordings{', DRAFT (never ships)' if draft else ''}")
    return out
