"""Composition manifest validation: JSON Schema (structure) + semantic rules (meaning).

Schema catches shape errors. Semantic rules catch things a schema can't:
dangling references, impossible distributions, phases outside the piece,
and craft heuristics (warnings) such as over-busy accents.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import best_match

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "composition.schema.json"

# Heuristic distance bands per zone (metres). Starting points, not physics.
ZONE_DISTANCE_M = {"near": (0, 15), "mid": (8, 80), "far": (40, 2000)}
ROLE_BEHAVIOUR = {"bed": "continuous", "texture": "continuous", "event": "intermittent", "accent": "intermittent"}
MAX_ACCENT_RATE_PER_MIN = 2.0
MAX_TOTAL_EVENTS_PER_MIN = 40.0
MAX_LAYERS_BEFORE_CLUTTER = 12


@dataclass
class Issue:
    level: str  # "error" | "warning"
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():7} {self.path}: {self.message}"


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "warning"]

    def ok(self, strict: bool = False) -> bool:
        return not self.errors and (not strict or not self.warnings)

    def error(self, path: str, msg: str) -> None:
        self.issues.append(Issue("error", path, msg))

    def warn(self, path: str, msg: str) -> None:
        self.issues.append(Issue("warning", path, msg))


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text())


# ---------- distributions ----------

def dist_bounds(d: Any) -> tuple[float, float] | None:
    """(min, max) a distribution can produce; None if unbounded (normal)."""
    if isinstance(d, (int, float)):
        return float(d), float(d)
    kind = d["dist"]
    if kind == "const":
        return d["value"], d["value"]
    if kind == "choose":
        return min(d["choices"]), max(d["choices"])
    if kind in ("uniform", "truncnorm"):
        return d["min"], d["max"]
    return None  # normal


def dist_mean(d: Any) -> float:
    if isinstance(d, (int, float)):
        return float(d)
    kind = d["dist"]
    if kind == "const":
        return d["value"]
    if kind == "choose":
        return sum(d["choices"]) / len(d["choices"])
    if kind == "uniform":
        return (d["min"] + d["max"]) / 2
    return d["mean"]  # normal / truncnorm (approximation for truncnorm)


def _iter_dists(node: Any, path: str) -> Iterable[tuple[str, dict]]:
    if isinstance(node, dict):
        if "dist" in node and isinstance(node["dist"], str):
            yield path, node
            return
        for k, v in node.items():
            yield from _iter_dists(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _iter_dists(v, f"{path}[{i}]")


def _check_distributions(m: dict, r: Report) -> None:
    for path, d in _iter_dists(m, "$"):
        kind = d["dist"]
        if kind in ("uniform", "truncnorm") and d["min"] > d["max"]:
            r.error(path, f"{kind}: min ({d['min']}) > max ({d['max']})")
        if kind == "truncnorm" and not (d["min"] <= d["mean"] <= d["max"]):
            r.error(path, "truncnorm: mean outside [min, max]")
        if kind == "normal":
            r.warn(path, "normal is unbounded; prefer truncnorm so the renderer can't draw absurd values")


def _check_range(r: Report, path: str, d: Any, lo: float, hi: float, what: str) -> None:
    b = dist_bounds(d)
    if b and (b[0] < lo or b[1] > hi):
        r.error(path, f"{what} range {b} outside [{lo}, {hi}]")


# ---------- semantic rules ----------

def semantic_check(m: dict, r: Report) -> None:
    """Meaning-level rules. Tolerates missing sections (partial validation): each rule
    runs only when the sections it needs are present."""
    layers = m.get("layers", [])
    layer_ids = [l["id"] for l in layers]
    source_ids = [s["id"] for s in m.get("environment", {}).get("sound_sources", [])]
    lid = set(layer_ids)

    for ids, what in ((layer_ids, "layer"), (source_ids, "sound_source")):
        dupes = {i for i in ids if ids.count(i) > 1}
        for d in sorted(dupes):
            r.error("$", f"duplicate {what} id '{d}'")

    _check_distributions(m, r)
    if "status" in m and "provenance" in m:
        _check_status(m, r)
    if "layers" not in m:
        return
    if "environment" not in m:
        r.error("$.layers", "layers need the environment section (source_ref targets)")
        return

    if not any(l["role"] == "bed" for l in layers):
        r.error("$.layers", "no 'bed' layer: every soundscape needs a continuous foundation")
    if len(layers) > MAX_LAYERS_BEFORE_CLUTTER:
        r.warn("$.layers", f"{len(layers)} layers; above {MAX_LAYERS_BEFORE_CLUTTER} mixes tend to clutter")

    used_sources: set[str] = set()
    total_rate = 0.0
    for i, l in enumerate(layers):
        p = f"$.layers[{i}]({l['id']})"
        used_sources.add(l["source_ref"])
        if l["source_ref"] not in source_ids:
            r.error(p, f"source_ref '{l['source_ref']}' not in environment.sound_sources")
        if ROLE_BEHAVIOUR[l["role"]] != l["behaviour"]:
            r.error(p, f"role '{l['role']}' must be {ROLE_BEHAVIOUR[l['role']]}")

        sp = l["spatial"]
        _check_range(r, f"{p}.spatial.azimuth_deg", sp["azimuth_deg"], -180, 180, "azimuth")
        if "elevation_deg" in sp:
            _check_range(r, f"{p}.spatial.elevation_deg", sp["elevation_deg"], -90, 90, "elevation")
        if "distance_m" in sp:
            b = dist_bounds(sp["distance_m"])
            if b and b[0] <= 0:
                r.error(f"{p}.spatial.distance_m", "distance must be > 0")
            zlo, zhi = ZONE_DISTANCE_M[sp["zone"]]
            mean = dist_mean(sp["distance_m"])
            if not (zlo <= mean <= zhi):
                r.warn(f"{p}.spatial", f"mean distance {mean:g} m is unusual for zone '{sp['zone']}' ({zlo}-{zhi} m)")

        gb = dist_bounds(l["level"]["gain_db"])
        if gb and gb[1] > 0:
            r.warn(f"{p}.level.gain_db", "gain above 0 dB relative to reference; check gain staging")

        proc = l.get("processing", {})
        recorded_bed = l["behaviour"] == "continuous" and l["source"]["type"] == "recording"   # carries its own distance
        if sp["zone"] == "far" and not recorded_bed and "lowpass_hz" not in proc and proc.get("reverb_send", 0) < 0.3:
            r.warn(f"{p}.processing", "far layer has no lowpass and little reverb; distance will read as close")
        if "highpass_hz" in proc and "lowpass_hz" in proc and proc["highpass_hz"] >= proc["lowpass_hz"]:
            r.error(f"{p}.processing", "highpass_hz >= lowpass_hz removes the whole signal")

        t = l.get("timing", {})
        if "events_per_minute" in t:
            b = dist_bounds(t["events_per_minute"])
            if b and b[0] < 0:
                r.error(f"{p}.timing.events_per_minute", "rate cannot be negative")
            rate = dist_mean(t["events_per_minute"])
            total_rate += rate
            if b and b[0] == b[1] and t.get("pattern") != "poisson":
                r.warn(f"{p}.timing", "constant rate with a non-random pattern; real sources vary, use a range")
            if l["role"] == "accent" and (b[1] if b else rate) > MAX_ACCENT_RATE_PER_MIN:
                r.warn(f"{p}.timing", f"accent up to {b[1] if b else rate:g}/min; accents above {MAX_ACCENT_RATE_PER_MIN}/min get noticed as repetition")
        if l["behaviour"] == "continuous" and t.get("events_per_minute") is not None:
            r.error(f"{p}.timing", "continuous layer must not define events_per_minute")

        if l["behaviour"] == "continuous":
            c = l.get("continuity", {})
            if c.get("min_unique_material_s", 0) < 60:
                r.warn(f"{p}.continuity", "less than 60 s unique material; loops become audible on long listens")

        v = l.get("variation", {})
        if l["role"] == "accent" and v.get("min_variants", 1) < 3:
            r.warn(f"{p}.variation", "accents are memorable; use at least 3 variants")

        for j, trig in enumerate(l.get("triggers", [])):
            tp = f"{p}.triggers[{j}]"
            if trig["layer"] not in lid:
                r.error(tp, f"triggers unknown layer '{trig['layer']}'")
            elif trig["layer"] == l["id"]:
                r.error(tp, "a layer cannot trigger itself")
            else:
                target = next(x for x in layers if x["id"] == trig["layer"])
                if target["behaviour"] != "intermittent":
                    r.error(tp, f"target '{trig['layer']}' is continuous; only intermittent layers can be triggered")
        for other in l.get("constraints", {}).get("avoid_overlap_with", []):
            if other not in lid:
                r.error(f"{p}.constraints", f"avoid_overlap_with unknown layer '{other}'")

        _check_source(l["source"], f"{p}.source", r)

    if total_rate > MAX_TOTAL_EVENTS_PER_MIN:
        ctx = m.get("brief", {}).get("use_context", "this context")
        r.warn("$.layers", f"~{total_rate:.0f} events/min overall; likely busy for {ctx}")

    for s in source_ids:
        if s not in used_sources:
            r.warn("$.environment.sound_sources", f"source '{s}' is never used by a layer (remove it or add an exclusion)")

    for k, c in enumerate(m.get("quality", {}).get("checks", [])):
        if "layer" in c and c["layer"] not in lid:
            r.error(f"$.quality.checks[{k}]", f"unknown layer '{c['layer']}'")

    if "duration" in m:
        _check_evolution(m, lid, r)
    if "mix" in m:
        _check_mix(m, lid, r)


def _check_source(src: dict, path: str, r: Report) -> None:
    if src["type"] == "hybrid":
        for k, comp in enumerate(src["components"]):
            _check_source(comp["source"], f"{path}.components[{k}].source", r)
        return
    req = src.get("requirements", {})
    if src["type"] in ("recording", "generative") and "licence" not in req:
        r.warn(path, f"{src['type']} source has no licence requirement; provenance will be unclear")


def _check_evolution(m: dict, lid: set[str], r: Report) -> None:
    evo = m.get("evolution")
    dur = m["duration"]
    span = dur["seconds"] if dur["mode"] == "fixed" else dur["cycle_seconds"]
    if not evo:
        if span > 120:
            r.warn("$", "no evolution over >2 minutes; the piece will feel static")
        return
    phases = sorted(evo["phases"], key=lambda p: p["start_s"])
    ids = [p["id"] for p in phases]
    for d in {i for i in ids if ids.count(i) > 1}:
        r.error("$.evolution", f"duplicate phase id '{d}'")
    prev_end = 0.0
    for p in phases:
        pp = f"$.evolution.phases({p['id']})"
        if p["end_s"] <= p["start_s"]:
            r.error(pp, "end_s must be after start_s")
        if p["end_s"] > span + 1e-9:
            r.error(pp, f"ends at {p['end_s']} s, beyond piece/cycle length {span} s")
        if p["start_s"] < prev_end - 1e-9:
            r.error(pp, "overlaps previous phase")
        elif p["start_s"] > prev_end + 1e-9:
            r.warn(pp, f"gap before phase ({prev_end}-{p['start_s']} s)")
        prev_end = max(prev_end, p["end_s"])
        for k, mod in enumerate(p.get("modulations", [])):
            if mod["layer"] not in lid:
                r.error(f"{pp}.modulations[{k}]", f"unknown layer '{mod['layer']}'")
            if mod["ramp_s"] > (p["end_s"] - p["start_s"]):
                r.warn(f"{pp}.modulations[{k}]", "ramp longer than the phase; it will be cut short")
            if mod["parameter"] == "events_per_minute_scale" and mod["to"] < 0:
                r.error(f"{pp}.modulations[{k}]", "events_per_minute_scale cannot be negative")
    if prev_end < span - 1e-9:
        r.warn("$.evolution", f"phases end at {prev_end} s, before piece/cycle end {span} s")
    if dur["mode"] == "endless":   # the cycle must end where it started, or every cycle boundary jumps
        layers = {l["id"]: l for l in m["layers"]}
        last: dict[tuple, float] = {}
        for p in phases:
            for mod in p.get("modulations", []):
                last[(mod["layer"], mod["parameter"])] = mod["to"]
        for (lay, param), v in last.items():
            if lay not in layers:
                continue
            l = layers[lay]
            base = {"gain_db": dist_mean(l["level"]["gain_db"]), "events_per_minute_scale": 1.0,
                    "lowpass_hz": l.get("processing", {}).get("lowpass_hz", 20000.0),
                    "reverb_send": l.get("processing", {}).get("reverb_send", 0.0),
                    "width": l["spatial"].get("width", 0.0)}[param]
            if abs(v - base) > 1e-6:
                r.warn("$.evolution", f"endless cycle ends with {lay}.{param} = {v:g} but starts at {base:g}; the seam will jump")


def _check_mix(m: dict, lid: set[str], r: Report) -> None:
    for k, band in enumerate(m["mix"].get("frequency_plan", [])):
        p = f"$.mix.frequency_plan[{k}]"
        if band["band_hz"][0] >= band["band_hz"][1]:
            r.error(p, "band low >= high")
        for o in band["owners"]:
            if o not in lid:
                r.error(p, f"unknown owner layer '{o}'")


def _check_status(m: dict, r: Report) -> None:
    if m["status"] != "approved":
        return
    rev = m["provenance"]["revision"]
    reviews = m["provenance"].get("reviews", [])
    if not any(x["verdict"] == "approved" and x.get("revision", rev) == rev for x in reviews):
        r.error("$.status", "status 'approved' requires an approved review for the current revision")


# ---------- entry points ----------

ALWAYS_REQUIRED = ["manifest_version", "id", "title", "status", "provenance"]


# ---------- playback profiles ----------

def _check_aura(m: dict, r: Report) -> None:
    """What AURA's port of the engine can't play yet (AURA ADR 0027): endless pieces of recorded
    layers, continuous or intermittent (events, triggers and their constraints since AURA's
    manifest-player ticket 10), width 1 for continuous layers, constant per-layer filters, no
    reverb send. Warnings: the piece is still valid, it just won't import into AURA."""
    def warn(path, msg):
        r.warn(path, f"aura: {msg}")
    if m.get("duration", {}).get("mode") != "endless":
        warn("$.duration.mode", "only endless pieces play in AURA")
    if m.get("mix", {}).get("output", {}).get("channels") == "binaural":
        warn("$.mix.output.channels", "binaural output isn't supported")
    for i, l in enumerate(m.get("layers", [])):
        lp = f"$.layers[{i}]"
        src = l.get("source", {})
        if src.get("type") != "recording":
            warn(f"{lp}.source.type", f"{l['id']}: only recorded sources play ({src.get('type')} isn't supported)")
        elif any(f.get("type") != "recording" for f in src.get("fallbacks", [])):
            warn(f"{lp}.source.fallbacks", f"{l['id']}: a non-recorded fallback can't play if the recording is missing")
        proc = l.get("processing", {})
        if proc.get("reverb_send", 0) > 0:
            warn(f"{lp}.processing.reverb_send", f"{l['id']}: reverb sends aren't supported")
        if proc.get("eq"):
            warn(f"{lp}.processing.eq", f"{l['id']}: EQ bands aren't supported")
        if l.get("behaviour") == "continuous" and l.get("spatial", {}).get("width", 0) < 1:   # events are point sources
            warn(f"{lp}.spatial.width", f"{l['id']}: width below 1 isn't supported")
    for pi, ph in enumerate(m.get("evolution", {}).get("phases", [])):
        for mi, mod in enumerate(ph.get("modulations", [])):
            path = f"$.evolution.phases[{pi}].modulations[{mi}]"
            if mod["parameter"] == "lowpass_hz":
                warn(path, f"{mod['layer']}: time-varying low-pass isn't supported")
            elif mod["parameter"] == "reverb_send" and mod["to"] > 0:
                warn(path, f"{mod['layer']}: reverb sends aren't supported")
            elif mod["parameter"] == "width" and mod["to"] < 1:
                warn(path, f"{mod['layer']}: width below 1 isn't supported")
    _check_aura_block(m, r)


# AURA's CLAIM_WORDS (src/app/copy.ts there): copy that names any of these claims an effect.
# Kept in step by hand; AURA's import checks again with its own list.
AURA_CLAIM_WORDS = ("brain", "cognitive", "concentrat", "productiv", "scien", "clinical", "therap", "heal",
                    "anxiety", "stress", "insomnia", "proven", "boost", "improve", "wave", "binaural", "hz", "neuro")
AURA_CATEGORY = {"focus": "focus", "adhd": "adhd", "relaxation": "relax", "sleep": "sleep"}


def aura_claim(text: str) -> str | None:
    """The first claim word in a piece of AURA copy, or None."""
    return next((w for w in AURA_CLAIM_WORDS if w in text.lower()), None)


def _check_aura_block(m: dict, r: Report) -> None:
    a = m.get("aura")
    if a is None:
        r.warn("$.aura", "aura: no aura block (category, title, description, icon, slider labels): "
               "aura-studio asks the owner for them at sign-off (ADR-032)")
        return
    if a.get("kind") == "nature-source":
        if m.get("id") != f"nature-{a['source']}":
            r.warn("$.aura.source", f"aura: a nature source's manifest id must be nature-{a['source']} (AURA finds it by name)")
        return
    for key in ("title", "description", "icon_brief"):
        if key in a and (w := aura_claim(a[key])):
            r.warn(f"$.aura.{key}", f"aura: says '{w}': describe the sound, never what it does")
    continuous = {l["id"] for l in m.get("layers", []) if l.get("behaviour") == "continuous"}
    for lid, label in a.get("labels", {}).items():
        if lid not in continuous:
            r.warn(f"$.aura.labels.{lid}", f"aura: {lid} is not a continuous layer of this piece (only those get sliders)")
        elif w := aura_claim(label):
            r.warn(f"$.aura.labels.{lid}", f"aura: says '{w}': describe the sound")
    want = AURA_CATEGORY.get(m.get("brief", {}).get("use_context"))
    if want and a["category"] != want:
        r.warn("$.aura.category", f"aura: category {a['category']} but the brief's use context maps to {want}")


PROFILES = {"aura": _check_aura}


def validate(manifest: dict, partial: bool = False, profile: str | None = None) -> Report:
    """partial=True validates an in-progress manifest: sections not yet written are
    allowed to be missing, but every section present must be complete and valid.
    profile names a player whose limits are reported as warnings (e.g. "aura")."""
    r = Report()
    schema = load_schema()
    if partial:
        schema = dict(schema, required=[k for k in schema["required"] if k in ALWAYS_REQUIRED or k in manifest])
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    schema_errors = sorted(validator.iter_errors(manifest), key=lambda e: list(e.absolute_path))
    for e in schema_errors:
        path = "$" + "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in e.absolute_path)
        r.error(path, f"schema: {_short(e)}")
    if not schema_errors:  # semantic rules assume a well-formed document
        semantic_check(manifest, r)
        if profile:
            PROFILES[profile](manifest, r)
    return r


def _short(e) -> str:
    # oneOf failures are noisy; surface the most specific sub-error.
    if e.validator == "oneOf" and e.context:
        return best_match(e.context).message
    return e.message


def validate_file(path: str | Path, partial: bool = False, profile: str | None = None) -> Report:
    return validate(json.loads(Path(path).read_text()), partial, profile)
