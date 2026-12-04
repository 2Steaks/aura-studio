"""Audio regression benchmarks.

    python -m soundscape benchmark            # compare current renders with stored baselines
    python -m soundscape benchmark --update   # accept current renders as the new baselines

For each entry in evaluations/quality-benchmarks/config.json, render a fixed
window, measure it (loudness, peaks, clicks, per-layer audibility, profile) and,
when references exist for the scene, compare against the reference range.
A regression is a metric moving beyond its tolerance or a check changing from
pass to fail. Intended changes are accepted with --update and reviewed in git.
"""
from __future__ import annotations

import json
from pathlib import Path

from .render.analysis import analyse, compare_to_references, profile
from .render.assets import Catalogue
from .render.engine import Engine

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "evaluations" / "quality-benchmarks"
REF_CAT = ROOT / "evaluations" / "reference-library" / "catalogue.json"

# metric -> absolute tolerance
TOLERANCE = {
    "integrated_lufs": 0.5, "true_peak_dbtp": 1.0, "loudness_range_lu": 1.5,
    "max_short_term_lufs_delta_10s": 1.0, "click_count": 0,
    "onset_rate_per_min": None,          # relative, below
    "spectral_balance_db": 2.0, "event_to_masker_db": 2.0, "reference_inside_fraction": 0.1,
}


def _reference_profiles(tag: str, seconds: float) -> list[dict]:
    import soundfile as sf
    cat = Catalogue.load(REF_CAT)
    out = []
    for a in cat.assets:
        if tag in a["tags"]:
            x, sr = sf.read(str(cat.base / a["path"]), always_2d=True)
            out.append(profile(x[: int(min(len(x) / sr, seconds) * sr)], sr))
    return out


def measure(entry: dict) -> dict:
    m = json.loads((ROOT / entry["manifest"]).read_text())
    eng = Engine(m)
    res = eng.render(entry.get("seconds", 60), keep_stems=True)
    a = analyse(res.audio, res.sample_rate, m, res.timeline, res.stems)
    p = profile(res.audio, res.sample_rate)
    out = {
        "manifest": entry["manifest"], "revision": m["provenance"]["revision"], "seconds": entry.get("seconds", 60),
        "metrics": {k: a["metrics"][k] for k in ("integrated_lufs", "true_peak_dbtp", "loudness_range_lu",
                                                  "max_short_term_lufs_delta_10s", "click_count")},
        "layers": {k: {"event_to_masker_db": round(v["event_to_masker_db"], 2)}
                   for k, v in a["layers"].items() if v.get("event_to_masker_db") is not None},
        "checks": {c["id"]: c["status"] for c in a["checks"]},
        "profile": p,
        "missing_layers": res.report["missing_layers"],
    }
    if entry.get("reference_tag"):
        refs = _reference_profiles(entry["reference_tag"], 180)
        if refs:
            cmp = compare_to_references(p, refs)
            out["reference"] = {"tag": entry["reference_tag"], "count": len(refs),
                                "inside_fraction": cmp["inside_fraction"], "findings": cmp["findings"]}
    return out


def compare(base: dict, now: dict) -> list[str]:
    issues = []
    for k, tol in TOLERANCE.items():
        if k in base["metrics"] and base["metrics"][k] is not None and now["metrics"].get(k) is not None:
            if abs(now["metrics"][k] - base["metrics"][k]) > tol:
                issues.append(f"{k}: {base['metrics'][k]} -> {now['metrics'][k]} (tolerance {tol})")
    for b, v in base["profile"]["spectral_balance_db"].items():
        w = now["profile"]["spectral_balance_db"].get(b)
        if w is not None and abs(w - v) > TOLERANCE["spectral_balance_db"]:
            issues.append(f"spectral balance {b} Hz: {v} -> {w} dB")
    r0, r1 = base["profile"]["onset_rate_per_min"], now["profile"]["onset_rate_per_min"]
    if abs(r1 - r0) > 0.2 * max(r0, 10):
        issues.append(f"onset rate: {r0} -> {r1} /min")
    for lid, v in base["layers"].items():
        w = now["layers"].get(lid, {}).get("event_to_masker_db")
        if w is None:
            issues.append(f"{lid}: no longer measured (layer missing?)")
        elif abs(w - v["event_to_masker_db"]) > TOLERANCE["event_to_masker_db"]:
            issues.append(f"{lid} audibility: {v['event_to_masker_db']} -> {round(w, 2)} dB")
    for cid, st in base["checks"].items():
        if st == "pass" and now["checks"].get(cid) == "fail":
            issues.append(f"check {cid}: pass -> fail")
    if "reference" in base and "reference" in now:
        if now["reference"]["inside_fraction"] < base["reference"]["inside_fraction"] - TOLERANCE["reference_inside_fraction"]:
            issues.append(f"reference fit: {base['reference']['inside_fraction']} -> {now['reference']['inside_fraction']}")
    if set(now["missing_layers"]) - set(base["missing_layers"]):
        issues.append(f"newly missing layers: {sorted(set(now['missing_layers']) - set(base['missing_layers']))}")
    return issues


def run(update: bool = False, log=print) -> dict[str, list[str]]:
    cfg = json.loads((BENCH / "config.json").read_text())
    results = {}
    for entry in cfg["benchmarks"]:
        now = measure(entry)
        path = BENCH / f"{entry['id']}.json"
        if update or not path.exists():
            path.write_text(json.dumps(now, indent=1) + "\n")
            results[entry["id"]] = []
            log(f"{entry['id']}: baseline written")
            continue
        issues = compare(json.loads(path.read_text()), now)
        results[entry["id"]] = issues
        log(f"{entry['id']}: {'OK' if not issues else 'REGRESSION'}")
        for i in issues:
            log(f"  - {i}")
    return results
