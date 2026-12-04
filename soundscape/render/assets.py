"""Source resolution: decide, per layer, which production method actually renders it.

Order: primary source, then fallbacks in order. A recording resolves only if the
catalogue holds a licence-compatible asset; a generative source only if a provider
is registered; a procedural source only if the model is implemented.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
ASSET_SCHEMA = ROOT / "schemas" / "audio-asset.schema.json"
DEFAULT_CATALOGUE = ROOT / "assets" / "catalogue.json"
REFERENCE_CATALOGUE = ROOT / "evaluations" / "reference-library" / "catalogue.json"


class GenerativeProvider(Protocol):
    """Interface any text-to-audio backend implements (Stable Audio Open, ElevenLabs, ...)."""
    name: str

    def generate(self, prompt: str, negative_prompt: str | None, duration_s: float,
                 sample_rate: int, seed: int) -> "object": ...


@dataclass
class Catalogue:
    assets: list[dict]
    base: Path

    @classmethod
    def load(cls, path: str | Path = DEFAULT_CATALOGUE, verify_files: bool = True) -> "Catalogue":
        path = Path(path)
        data = json.loads(path.read_text())
        errors = list(Draft202012Validator(json.loads(ASSET_SCHEMA.read_text()),
                                           format_checker=FormatChecker()).iter_errors(data))
        if errors:
            raise ValueError("catalogue invalid: " + "; ".join(e.message for e in errors[:5]))
        cat = cls(data["assets"], path.parent)
        ids = [a["id"] for a in cat.assets]
        if len(ids) != len(set(ids)):
            raise ValueError("catalogue has duplicate asset ids")
        if verify_files:
            for a in cat.assets:
                f = cat.base / a["path"]
                if not f.exists():
                    raise ValueError(f"asset {a['id']}: missing file {f} (audio isn't in git: "
                                     f"run `python -m soundscape catalogue fetch`)")
                if hashlib.sha256(f.read_bytes()).hexdigest() != a["sha256"]:
                    raise ValueError(f"asset {a['id']}: sha256 mismatch (file changed since cataloguing)")
        return cat

    def find(self, source: dict) -> list[dict]:
        """Assets matching a recording source: pinned ids first, else tag search."""
        req = source.get("requirements", {})
        ok_licences = set(req.get("licence", ["CC0", "CC-BY", "owned", "licensed"]))
        pinned = source.get("asset_ids") or []
        if pinned:
            pool = [a for a in self.assets if a["id"] in pinned]
        else:
            want = set(source["search"].get("tags", []))
            avoid = set(source["search"].get("exclude_tags", []))
            pool = [a for a in self.assets if want <= set(a["tags"]) and not (avoid & set(a["tags"]))]
        out = []
        for a in pool:
            t = a["technical"]
            if a["licence"]["type"] not in ok_licences:
                continue
            if t["sample_rate"] < req.get("min_sample_rate", 0):
                continue
            if t["duration_s"] < req.get("min_duration_s", 0):
                continue
            if "max_noise_floor_dbfs" in req and t.get("noise_floor_dbfs", 0) > req["max_noise_floor_dbfs"]:
                continue
            out.append(a)
        return sorted(out, key=lambda a: -a.get("quality", {}).get("rating", 3))


@dataclass
class Resolution:
    """What will actually render a (leaf) source."""
    method: str               # recording | procedural | generative | unavailable
    source: dict | None       # the leaf source chosen
    assets: list[dict] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)  # why earlier options were skipped


class Resolver:
    def __init__(self, catalogue: Catalogue, procedural_models: set[str],
                 providers: dict[str, GenerativeProvider] | None = None):
        self.catalogue = catalogue
        self.models = procedural_models
        self.providers = providers or {}

    def resolve_leaf(self, source: dict) -> Resolution:
        reasons: list[str] = []
        for cand in [source] + list(source.get("fallbacks", [])):
            t = cand["type"]
            if t == "recording":
                found = self.catalogue.find(cand)
                if found:
                    return Resolution("recording", cand, found, reasons)
                reasons.append(f"recording '{cand['search']['text']}': no matching licensed asset in catalogue")
            elif t == "procedural":
                if cand["model"] in self.models:
                    return Resolution("procedural", cand, [], reasons)
                reasons.append(f"procedural model '{cand['model']}' not implemented")
            elif t == "generative":
                if self.providers:
                    return Resolution("generative", cand, [], reasons)
                reasons.append("generative: no provider configured")
        return Resolution("unavailable", None, [], reasons)

    def resolve(self, source: dict) -> list[tuple[dict | None, Resolution]]:
        """Returns [(component_meta, resolution)]; one entry for leaf sources."""
        if source["type"] != "hybrid":
            return [(None, self.resolve_leaf(source))]
        return [(c, self.resolve_leaf(c["source"])) for c in source["components"]]
