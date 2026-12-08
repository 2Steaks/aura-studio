import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from soundscape.manifest import load_schema, validate
from soundscape.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = sorted(ROOT.glob("examples/*/manifest.json"))
WOODLAND = ROOT / "tests/fixtures/woodland-synthetic.json"   # frozen synthesised woodland (rev 6)


def woodland():
    return json.loads(WOODLAND.read_text())


def layer(m, layer_id):
    return next(l for l in m["layers"] if l["id"] == layer_id)


def messages(report, level="error"):
    return " | ".join(i.message for i in report.issues if i.level == level)


# ---- schema itself ----

def test_schema_is_valid_2020_12():
    Draft202012Validator.check_schema(load_schema())


# ---- examples ----

def test_three_examples_exist():
    assert {p.parent.name for p in EXAMPLES} >= {"woodland", "rainfall", "ocean"}


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.parent.name)
def test_examples_pass_strict(path):
    rep = validate(json.loads(path.read_text()))
    assert rep.ok(strict=True), "\n".join(map(str, rep.issues))


def test_woodland_covers_brief():
    """Reference project (recordings-first, rev 8+): recorded bed (carries drips and distant birds) and wind; no falling rain."""
    m = json.loads((ROOT / "examples/woodland/manifest.json").read_text())
    sources = {l["source_ref"] for l in m["layers"]}
    for required in ["wet-forest-ambience", "canopy-wind"]:
        assert required in sources
    birds = [s for s in m["environment"]["sound_sources"] if s["category"] == "biophony"]
    assert len(birds) <= 3, "brief: avoid excessive bird activity"
    assert any(e["sound"] == "falling rain" for e in m["environment"]["exclusions"])


def test_examples_use_all_source_types():
    types = set()
    for p in EXAMPLES + [WOODLAND]:
        for l in json.loads(p.read_text())["layers"]:
            s = l["source"]
            types.add(s["type"])
            types |= {f["type"] for f in s.get("fallbacks", [])}
    assert types == {"recording", "procedural", "generative", "hybrid"}


# ---- schema-level rejections ----

def mutate(fn):
    m = woodland()
    fn(m)
    return validate(m)


@pytest.mark.parametrize("fn, expect", [
    (lambda m: m.pop("layers"), "'layers' is a required property"),
    (lambda m: m.update(manifest_version="9.9.9"), "0.1.0"),
    (lambda m: layer(m, "event-robin").pop("timing"), "'timing' is a required property"),
    (lambda m: layer(m, "bed-forest-air").pop("continuity"), "'continuity' is a required property"),
    (lambda m: layer(m, "event-robin")["timing"].pop("cluster"), "'cluster' is a required property"),
    (lambda m: layer(m, "event-robin").update(id="Robin Song"), "does not match"),
    (lambda m: layer(m, "event-robin")["source"].update(type="midi"), ""),
    (lambda m: layer(m, "texture-canopy-drip-wash")["source"]["components"][0].update(
        source={"type": "hybrid", "combine": "sum", "rationale": "x", "components": []}), ""),
    (lambda m: layer(m, "event-robin")["spatial"].update(width=2), ""),
])
def test_schema_rejects(fn, expect):
    rep = mutate(fn)
    assert rep.errors
    assert all("schema:" in i.message for i in rep.errors)
    assert expect in messages(rep)


# ---- semantic rejections ----

@pytest.mark.parametrize("fn, expect", [
    (lambda m: layer(m, "event-robin").update(source_ref="nightingale"), "not in environment.sound_sources"),
    (lambda m: layer(m, "event-blackbird").update(id="event-robin"), "duplicate layer id"),
    (lambda m: layer(m, "bed-forest-air").update(role="texture"), "no 'bed' layer"),
    (lambda m: layer(m, "event-robin").update(role="bed"), "must be continuous"),
    (lambda m: layer(m, "event-robin")["spatial"].update(azimuth_deg={"dist": "uniform", "min": 100, "max": 200}), "outside [-180, 180]"),
    (lambda m: layer(m, "event-robin")["level"].update(gain_db={"dist": "uniform", "min": -20, "max": -30}), "min (-20) > max (-30)"),
    (lambda m: layer(m, "event-robin")["level"].update(gain_db={"dist": "truncnorm", "mean": 0, "std": 1, "min": -30, "max": -20}), "mean outside"),
    (lambda m: layer(m, "event-canopy-gusts")["triggers"][0].update(layer="ghost"), "triggers unknown layer"),
    (lambda m: layer(m, "event-canopy-gusts")["triggers"][0].update(layer="bed-forest-air"), "only intermittent layers can be triggered"),
    (lambda m: layer(m, "event-robin")["constraints"].update(avoid_overlap_with=["ghost"]), "avoid_overlap_with unknown"),
    (lambda m: layer(m, "event-robin").setdefault("processing", {}).update(highpass_hz=8000, lowpass_hz=2000), "removes the whole signal"),
    (lambda m: m["evolution"]["phases"][2].update(end_s=400), "beyond piece/cycle length"),
    (lambda m: m["evolution"]["phases"][1].update(start_s=50), "overlaps previous phase"),
    (lambda m: m["evolution"]["phases"][1]["modulations"][0].update(layer="ghost"), "unknown layer 'ghost'"),
    (lambda m: m["mix"]["frequency_plan"][0]["owners"].append("ghost"), "unknown owner layer"),
    (lambda m: m["provenance"].update(revision=m["provenance"]["revision"] + 1), "requires an approved review"),
])
def test_semantic_rejects(fn, expect):
    rep = mutate(fn)
    assert expect in messages(rep), "\n".join(map(str, rep.issues))


# ---- craft warnings ----

@pytest.mark.parametrize("fn, expect", [
    (lambda m: layer(m, "accent-woodpigeon")["timing"].update(events_per_minute=5), "get noticed as repetition"),
    (lambda m: layer(m, "accent-woodpigeon")["variation"].update(min_variants=1), "at least 3 variants"),
    (lambda m: layer(m, "bed-forest-air")["continuity"].update(min_unique_material_s=20), "loops become audible"),
    (lambda m: layer(m, "event-robin")["spatial"].update(distance_m=3), "unusual for zone"),
    (lambda m: m.pop("evolution"), "feel static"),
    (lambda m: layer(m, "event-puddle-drips")["timing"].update(events_per_minute=3), "constant rate"),
    (lambda m: m["environment"]["sound_sources"].append(
        {"id": "unused", "name": "x", "category": "geophony", "zone": "far", "behaviour": "continuous", "plausibility": "x"}), "never used"),
    (lambda m: layer(m, "event-robin")["level"].update(gain_db={"dist": "normal", "mean": -28, "std": 2}), "unbounded"),
    (lambda m: layer(m, "event-robin")["source"]["requirements"].pop("licence"), "no licence requirement"),
])
def test_warnings(fn, expect):
    rep = mutate(fn)
    assert not rep.errors, "\n".join(map(str, rep.errors))
    assert expect in messages(rep, "warning")
    assert not rep.ok(strict=True)


# ---- CLI ----

def test_cli_exit_codes(tmp_path, capsys):
    assert main(["validate", str(WOODLAND)]) == 0
    bad = woodland()
    bad["layers"][0]["source_ref"] = "nope"
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(bad))
    assert main(["validate", str(p)]) == 1
    assert main(["validate", "--json", str(p)]) == 1
    out = capsys.readouterr().out
    assert '"ok": false' in out


def test_ready_for_sign_off_does_not_approve():
    """An agent's 'ready' review is recordable but never satisfies the approval rule."""
    import copy
    m = json.loads((ROOT / "examples/woodland/manifest.json").read_text())
    rev = m["provenance"]["revision"] + 1
    m["provenance"]["revision"] = rev
    m["provenance"]["reviews"].append({"reviewer": "soundscape-director", "verdict": "ready-for-sign-off", "revision": rev, "notes": "ab-103 passed"})
    m["status"] = "review"
    assert not validate(m).errors
    m["status"] = "approved"
    assert any("approved review" in str(e) for e in validate(m).errors)


def test_aura_profile_warns_only_about_what_aura_cant_play():
    def playable(m):   # what AURA can't play, leaving out the missing `aura` block (its words, ADR-032)
        return [i for i in validate(m, profile="aura").issues if "no aura block" not in i.message]
    for name in ("rainfall", "woodland-endless"):        # pieces AURA's player has played
        m = json.loads((ROOT / "examples" / name / "manifest.json").read_text())
        assert not playable(m)
    m = json.loads((ROOT / "examples" / "ocean" / "manifest.json").read_text())
    msgs = [i.message for i in validate(m, profile="aura").warnings if i.message.startswith("aura:")]
    assert not validate(m).errors and not [i for i in validate(m).warnings if i.message.startswith("aura:")]
    for what in ("only endless", "hybrid isn't supported", "reverb sends", "time-varying low-pass"):
        assert any(what in s for s in msgs), what
    assert not any("intermittent" in s or "triggers" in s for s in msgs)   # recorded events play now
    assert not any("width" in s for s in msgs)                     # ocean's narrow layers are events: point sources
    m = json.loads((ROOT / "examples" / "rainfall" / "manifest.json").read_text())
    m["layers"][0]["spatial"]["width"] = 0.5
    assert [i.path for i in playable(m)] == ["$.layers[0].spatial.width"]
