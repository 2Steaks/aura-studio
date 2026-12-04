"""Sampling Scaper-style distributions and deterministic RNG streams."""
from __future__ import annotations

import zlib
from typing import Any

import numpy as np


def rng_for(seed: int, *keys: str | int) -> np.random.Generator:
    """Independent, stable stream per (seed, keys). Adding a layer never shifts another layer's randomness."""
    parts = [seed] + [zlib.crc32(str(k).encode()) for k in keys]
    return np.random.default_rng(parts)


def sample(d: Any, rng: np.random.Generator) -> float:
    if isinstance(d, (int, float)) and not isinstance(d, bool):
        return float(d)
    kind = d["dist"]
    if kind == "const":
        return float(d["value"])
    if kind == "choose":
        return float(rng.choice(d["choices"]))
    if kind == "uniform":
        return float(rng.uniform(d["min"], d["max"]))
    if kind == "normal":
        return float(rng.normal(d["mean"], d["std"]))
    if kind == "truncnorm":
        if d["std"] == 0:
            return float(np.clip(d["mean"], d["min"], d["max"]))
        for _ in range(100):  # rejection sampling; bounds always contain mean (validator)
            x = rng.normal(d["mean"], d["std"])
            if d["min"] <= x <= d["max"]:
                return float(x)
        return float(np.clip(d["mean"], d["min"], d["max"]))
    raise ValueError(f"unknown distribution {kind}")


def mean(d: Any) -> float:
    if isinstance(d, (int, float)):
        return float(d)
    k = d["dist"]
    if k == "const":
        return float(d["value"])
    if k == "choose":
        return float(np.mean(d["choices"]))
    if k == "uniform":
        return (d["min"] + d["max"]) / 2
    return float(d["mean"])


def param(params: dict, name: str, rng: np.random.Generator, default: Any) -> Any:
    """Read a procedural parameter: distributions are sampled, strings/bools returned as-is."""
    if name not in params:
        return default
    v = params[name]
    if isinstance(v, (str, bool)):
        return v
    return sample(v, rng)
