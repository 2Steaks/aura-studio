"""Tests marked `needs_audio` render real recordings. Audio isn't in git (ADR-027): with an
empty cache they skip and say how to fill it (`python -m soundscape catalogue fetch`)."""
import json

import pytest

from soundscape.render.assets import DEFAULT_CATALOGUE, REFERENCE_CATALOGUE


def missing_audio() -> list[str]:
    out = []
    for cp in (DEFAULT_CATALOGUE, REFERENCE_CATALOGUE):
        out += [a["id"] for a in json.loads(cp.read_text())["assets"] if not (cp.parent / a["path"]).exists()]
    return out


def pytest_configure(config):
    config.addinivalue_line("markers", "needs_audio: renders catalogued recordings (skipped when the audio cache is empty)")


def pytest_collection_modifyitems(config, items):
    missing = missing_audio()
    if not missing:
        return
    skip = pytest.mark.skip(reason=f"{len(missing)} catalogued recordings not cached: run `python -m soundscape catalogue fetch`")
    for item in items:
        if "needs_audio" in item.keywords:
            item.add_marker(skip)
