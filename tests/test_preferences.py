"""Phase 5: listener preferences - storage, evidence from listening tests, applying to manifests."""
import json
from pathlib import Path

import jsonschema
import pytest

from soundscape import preferences as P

ROOT = Path(__file__).resolve().parent.parent
BEN = ROOT / "evaluations" / "listener-preferences"


def manifest(name):
    return json.loads((ROOT / "examples" / name / "manifest.json").read_text())


def pref(pid, rule, status="active", **kw):
    return {"id": pid, "statement": "s", "rule": rule, "evidence": [{"test": "t"}], "status": status, **kw}


def prefs(*ps):
    return {"preferences_version": "0.1.0", "listener": "x", "preferences": list(ps)}


def test_default_location_is_outside_the_skill():
    assert P.preferences_dir() == Path.home() / ".soundscape" / "preferences"


def test_round_trip_and_schema(tmp_path):
    p = P.load("new-listener", base=tmp_path)            # missing file: empty, valid
    assert p["preferences"] == []
    p["preferences"].append(pref("a", {"kind": "max-loudness-lufs", "value": -27}))
    P.save(p, base=tmp_path)
    assert P.load("new-listener", base=tmp_path)["preferences"][0]["id"] == "a"
    bad = dict(p, listener="Not Valid")
    with pytest.raises(jsonschema.ValidationError):
        P.save(bad, base=tmp_path)


def test_shipped_example_is_valid():
    jsonschema.validate(json.loads((BEN / "ben.json").read_text()), P.SCHEMA)


def test_decode_names_the_clips(tmp_path):
    t = tmp_path / "ab-x"
    (t / "results").mkdir(parents=True)
    (t / "key.json").write_text(json.dumps({"id": "ab-x", "trials": {"tr": {
        "clip1": "b", "clip2": "a", "a": {"label": "real"}, "b": {"label": "render"}}}}))
    (t / "results" / "L.json").write_text(json.dumps({"answers": {"tr": {
        "choice": "clip2", "comment": "too busy", "ratings": {"clip1": {"fidelity": 3}}}}}))
    ev = P.decode_results(t, "L.json")
    assert ev == [{"test": "ab-x", "trial": "tr", "choice": "real", "other": "render",
                   "comment": "too busy", "ratings": {"render": {"fidelity": 3}}}]
    store = P.load("l", base=tmp_path)
    assert P.add_observations(store, ev) == 1 and P.add_observations(store, ev) == 0   # no duplicates


def test_ceiling_not_offset_and_idempotent():
    m = manifest("woodland")
    p = prefs(pref("q", {"kind": "max-loudness-lufs", "value": -27}))
    new, ch = P.apply(m, p)
    assert new["mix"]["target_integrated_lufs"] == -27 and ch[0]["applied"]
    assert new["provenance"]["revision"] == m["provenance"]["revision"] + 1
    assert new["status"] == "review"                       # a person signs off changed pieces
    again, ch2 = P.apply(new, p)
    assert not any(c["applied"] for c in ch2) and again["provenance"]["revision"] == new["provenance"]["revision"]


def test_tentative_only_suggests_and_only_when_relevant():
    p = prefs(pref("few", {"kind": "max-layers", "value": 2}, status="tentative"))
    new, ch = P.apply(manifest("woodland-endless"), p)     # 3 layers
    assert len(new["layers"]) == 3 and ch and not ch[0]["applied"] and "tentative" in ch[0]["change"]
    _, ch = P.apply(manifest("rainfall"), p)                # 1 layer: nothing to suggest
    assert ch == []


def test_max_layers_never_cuts_beds():
    m = manifest("woodland-endless")
    new, _ = P.apply(m, prefs(pref("one", {"kind": "max-layers", "value": 1})))
    assert [l["role"] for l in new["layers"]] == ["bed"]


def test_scope_by_use_context_and_scene():
    calm = pref("c", {"kind": "max-loudness-lufs", "value": -40}, scope={"use_context": ["focus"]})
    _, ch = P.apply(manifest("woodland"), prefs(calm))      # woodland is relaxation
    assert ch == []
    scene = pref("s", {"kind": "prefer-assets", "assets": ["fs-277466"]}, scope={"scene_tags": ["woodland-after-rain"]})
    _, ch = P.apply(manifest("rainfall"), prefs(scene))
    assert ch == []
    _, ch = P.apply(manifest("woodland-endless"), prefs(scene))   # already uses it
    assert ch == []


def test_texture_under_bed():
    m = manifest("woodland-endless")
    bed = max(l["level"]["gain_db"] for l in m["layers"] if l["role"] == "bed")
    new, _ = P.apply(m, prefs(pref("t", {"kind": "texture-under-bed-db", "value": 15})))
    assert all(l["level"]["gain_db"] <= bed - 15 for l in new["layers"] if l["role"] == "texture")


def test_avoid_tags_catch_pinned_recordings_by_catalogue_flag():
    """ab-007 gap: the humming wind recording was pinned, so tag exclusions never reached it."""
    m = manifest("woodland")
    cat = P.load_catalogue()
    wind = next(l for l in m["layers"] if "wind" in l["id"])
    assert "fs-489774" in wind["source"]["asset_ids"] and "hum" in cat["fs-489774"]["quality"]["issues"]
    new, ch = P.apply(m, prefs(pref("quiet", {"kind": "avoid-tags", "tags": ["hum"]})), cat)
    w2 = next(l for l in new["layers"] if "wind" in l["id"])
    assert "fs-489774" not in w2["source"]["asset_ids"] and w2["source"]["asset_ids"]
    assert any("fs-489774 (hum)" in c["change"] for c in ch)


def test_texture_rule_covers_evolution_phases():
    """ab-007 gap: the breezy phase lifted the wind to 8 dB under the bed."""
    m = manifest("woodland-endless")
    bed = max(l["level"]["gain_db"] for l in m["layers"] if l["role"] == "bed")
    new, _ = P.apply(m, prefs(pref("t", {"kind": "texture-under-bed-db", "value": 10})))
    tex = {l["id"] for l in new["layers"] if l["role"] == "texture"}
    for ph in new["evolution"]["phases"]:
        for mod in ph.get("modulations", []):
            if mod["layer"] in tex and mod["parameter"] == "gain_db":
                assert mod["to"] <= bed - 10


def test_decode_records_identify_trials(tmp_path):
    t = tmp_path / "ab-y"
    (t / "results").mkdir(parents=True)
    (t / "spec.json").write_text(json.dumps({"trials": [{"id": "tr", "kind": "identify"}]}))
    (t / "key.json").write_text(json.dumps({"id": "ab-y", "trials": {"tr": {
        "clip1": "a", "clip2": "b", "a": {"label": "real"}, "b": {"label": "render"}}}}))
    (t / "results" / "L.json").write_text(json.dumps({"answers": {"tr": {"choice": "clip1"}}}))
    assert P.decode_results(t, "L.json")[0]["kind"] == "identify"
