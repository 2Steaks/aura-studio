"""Listener preferences: where they live, how listening tests feed them, how they change a manifest.

Storage: ~/.soundscape/preferences/<listener>.json, outside the skill, so tastes survive skill
updates and work with read-only installs. Functions take `base` so tests use their own folder.

The code decodes and applies; deciding what a comment *means* is the agent's job
(skills/soundscape-preference-learner). Every applied change names the preference behind it.
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schemas" / "preferences.schema.json").read_text())


def preferences_dir() -> Path:
    return Path.home() / ".soundscape" / "preferences"


def path_for(listener: str, base: Path | None = None) -> Path:
    return (base or preferences_dir()) / f"{listener}.json"


def load(listener: str, base: Path | None = None) -> dict:
    p = path_for(listener, base)
    if not p.exists():
        return {"preferences_version": "0.1.0", "listener": listener, "preferences": [], "observations": []}
    data = json.loads(p.read_text())
    jsonschema.validate(data, SCHEMA)
    return data


def save(prefs: dict, base: Path | None = None) -> Path:
    prefs["updated"] = _dt.date.today().isoformat()
    jsonschema.validate(prefs, SCHEMA)
    p = path_for(prefs["listener"], base)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(prefs, indent=2) + "\n")
    return p


# ---------- evidence from listening tests ----------

def decode_results(test_dir: Path, listener_file: str) -> list[dict]:
    """Every answered trial of one listener, with the picked/not-picked clips named and the trial
    kind. In `identify` trials the pick is the clip judged real, not a preference. Comments are
    kept verbatim: they often describe the clip the listener did NOT pick."""
    key = json.loads((test_dir / "key.json").read_text())
    res = json.loads((test_dir / "results" / listener_file).read_text())
    spec_p = test_dir / "spec.json"
    kinds = {t["id"]: t.get("kind", "prefer") for t in json.loads(spec_p.read_text())["trials"]} if spec_p.exists() else {}
    out = []
    for tid, ans in res["answers"].items():
        k = key["trials"].get(tid)
        if not k:
            continue
        clip = {"clip1": k[k["clip1"]], "clip2": k[k["clip2"]]}
        ch = ans.get("choice")
        ev = {"test": key.get("test") or key.get("id") or res.get("test", test_dir.name), "trial": tid}
        kind = k.get("kind") or kinds.get(tid)
        if kind:
            ev["kind"] = kind   # identify: the pick means "judged real", not "liked"
        if ch in clip:
            ev["choice"] = clip[ch]["label"]
            ev["other"] = clip["clip2" if ch == "clip1" else "clip1"]["label"]
        elif ch:
            ev["choice"] = ch
        if ans.get("comment", "").strip():
            ev["comment"] = ans["comment"].strip()
        if ans.get("ratings"):
            ev["ratings"] = {clip[c]["label"]: r for c, r in ans["ratings"].items() if c in clip}
        out.append(ev)
    return out


def add_observations(prefs: dict, evidence: list[dict]) -> int:
    """Queue decoded trials that carry a comment or a preference choice; skip ones already seen."""
    seen = {(e["test"], e.get("trial")) for e in prefs.get("observations", [])}
    seen |= {(e["test"], e.get("trial")) for p in prefs["preferences"] for e in p["evidence"] + p.get("against", [])}
    new = [e for e in evidence if (e["test"], e.get("trial")) not in seen and (e.get("comment") or e.get("choice"))]
    prefs.setdefault("observations", []).extend(new)
    return len(new)


# ---------- applying to a manifest ----------

def load_catalogue(path: Path = ROOT / "assets" / "catalogue.json") -> dict:
    return {a["id"]: a for a in json.loads(Path(path).read_text())["assets"]} if Path(path).exists() else {}

def _in_scope(p: dict, manifest: dict) -> bool:
    sc = p.get("scope") or {}
    if sc.get("use_context") and manifest.get("brief", {}).get("use_context") not in sc["use_context"]:
        return False
    if sc.get("scene_tags"):   # matched against the manifest id ("woodland-after-rain-endless") and biome
        hay = f"{manifest.get('id', '')} {manifest.get('environment', {}).get('biome', '')}".lower()
        if not any(t.lower() in hay for t in sc["scene_tags"]):
            return False
    return True


def _src_tags(layer: dict) -> set:
    return set(layer.get("source", {}).get("search", {}).get("tags", []))


# rule tags that name catalogue quality issues (so avoid-tags also catches pinned recordings)
TAG_ISSUES = {"hum": "hum", "traffic": "traffic", "machinery": "machine-tone", "machine-tone": "machine-tone",
              "voices": "background-voices", "wind-noise": "wind-noise", "handling-noise": "handling-noise"}


def _flagged(asset: dict, tags: list[str]) -> list[str]:
    issues = set(asset.get("quality", {}).get("issues", []))
    hit = [t for t in tags if t in set(asset.get("tags", [])) or TAG_ISSUES.get(t) in issues]
    return hit


def _drop_pinned(layer: dict, bad: dict[str, list[str]], done: list[str], why: str):
    ids = layer.get("source", {}).get("asset_ids") or []
    keep = [a for a in ids if a not in bad]
    if len(keep) == len(ids):
        return
    gone = ", ".join(f"{a} ({'/'.join(bad[a])})" if bad[a] else a for a in ids if a in bad)
    if keep:
        layer["source"]["asset_ids"] = keep
        done.append(f"{layer['id']} drops {gone}{why}")
    else:
        done.append(f"{layer['id']} uses only avoided recordings ({gone}): replace them (not applied)")


def _run_rule(m: dict, p: dict, catalogue: dict | None = None) -> list[str]:
    """Apply one rule to manifest m in place; return what changed (empty = nothing to do).
    `catalogue` (asset id -> entry) lets avoid-tags check pinned recordings' tags and flags."""
    r, k, done = p["rule"], p["rule"]["kind"], []
    catalogue = catalogue or {}
    beds = [l for l in m["layers"] if l.get("role") == "bed"]
    bed_gain = max((l["level"]["gain_db"] for l in beds), default=None)
    if k == "max-layers" and len(m["layers"]) > r["value"]:
        extra = [l for l in sorted(m["layers"], key=lambda l: l["level"]["gain_db"]) if l.get("role") != "bed"]
        cut = extra[: len(m["layers"]) - int(r["value"])]
        m["layers"] = [l for l in m["layers"] if l not in cut]   # never drops beds; quietest go first
        done.append(f"{len(m['layers']) + len(cut)} layers > {r['value']}: cut {', '.join(l['id'] for l in cut)}")
    elif k == "texture-under-bed-db" and bed_gain is not None:
        cap = bed_gain - r["value"]
        tex = {l["id"] for l in m["layers"] if l.get("role") == "texture"}
        for l in m["layers"]:
            if l["id"] in tex and l["level"]["gain_db"] > cap:
                old = l["level"]["gain_db"]
                l["level"]["gain_db"] = cap
                done.append(f"{l['id']} gain {old} -> {cap} dB")
        for ph in m.get("evolution", {}).get("phases", []):   # level changes over time count too
            for mod in ph.get("modulations", []):
                if mod.get("layer") in tex and mod.get("parameter") == "gain_db" and mod.get("to", -999) > cap:
                    old = mod["to"]
                    mod["to"] = cap
                    done.append(f"{mod['layer']} in phase '{ph['id']}' {old} -> {cap} dB")
    elif k == "event-under-bed-db" and bed_gain is not None:
        cap = bed_gain + 20 - r["value"]   # events: 0 dB = 0 dBFS peak; beds: 0 dB = -20 dBFS RMS (ADR-011)
        for l in m["layers"]:
            if l.get("role") in ("event", "accent") and (not r.get("tags") or _src_tags(l) & set(r["tags"])) \
                    and l["level"]["gain_db"] > cap:
                old = l["level"]["gain_db"]
                l["level"]["gain_db"] = cap
                done.append(f"{l['id']} gain {old} -> {cap} dB")
    elif k == "avoid-tags":
        for l in m["layers"]:
            ids = l.get("source", {}).get("asset_ids")
            if ids:   # pinned recordings ignore search tags: check their catalogue tags and quality flags
                bad = {a: _flagged(catalogue[a], r.get("tags", [])) for a in ids if a in catalogue and _flagged(catalogue[a], r.get("tags", []))}
                _drop_pinned(l, bad, done, " (catalogue)")
                continue
            s_ = l.get("source", {}).get("search")
            if s_ is None:
                continue
            ex = s_.setdefault("exclude_tags", [])
            add = [t for t in r.get("tags", []) if t not in ex]
            if add:
                ex.extend(add)
                done.append(f"{l['id']} excludes {', '.join(add)}")
    elif k == "avoid-assets":
        for l in m["layers"]:
            _drop_pinned(l, {a: [] for a in r.get("assets", [])}, done, "")
    elif k == "prefer-assets":
        used = {a for l in m["layers"] for a in l.get("source", {}).get("asset_ids", [])}
        missing = [a for a in r.get("assets", []) if a not in used]
        if missing:
            done.append(f"use {', '.join(missing)} for the bed in this scene (not applied: the arranger chooses)")
    elif k == "max-loudness-lufs":
        old = m["mix"]["target_integrated_lufs"]
        if old > r["value"]:
            m["mix"]["target_integrated_lufs"] = r["value"]
            done.append(f"target {old} -> {r['value']} LUFS")
    return done


def apply(manifest: dict, prefs: dict, catalogue: dict | None = None) -> tuple[dict, list[dict]]:
    """Apply active, in-scope preferences. Tentative ones are tried on a scratch copy and
    reported as suggestions only if they would change something; notes are always reported.
    Idempotent: applying twice changes nothing the second time. Pass `catalogue` (asset id ->
    entry, see load_catalogue) so avoid rules also catch pinned recordings. Each change names its
    preference. A changed piece gets a new revision and goes back to `review`."""
    m = copy.deepcopy(manifest)
    changes: list[dict] = []
    for p in prefs["preferences"]:
        if p["status"] == "retired" or not _in_scope(p, m):
            continue
        if p["rule"]["kind"] == "note":
            changes.append({"preference": p["id"], "change": f"consider: {p['rule'].get('value', p['statement'])}", "applied": False})
            continue
        trial = copy.deepcopy(m) if p["status"] == "tentative" else m
        for what in _run_rule(trial, p, catalogue):
            applied = p["status"] == "active" and "(not applied" not in what
            changes.append({"preference": p["id"], "change": what if applied or "(not applied" in what
                            else f"{what} (tentative: {len(p['evidence'])} for, {len(p.get('against', []))} against)",
                            "applied": applied})
    if any(c["applied"] for c in changes):
        m["provenance"]["revision"] = m["provenance"].get("revision", 1) + 1
        if m.get("status") == "approved":
            m["status"] = "review"          # a person signs off the changed piece
    return m, changes
