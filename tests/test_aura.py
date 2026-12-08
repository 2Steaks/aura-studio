"""The AURA package (ADR-032): the manifest's `aura` block and `python -m soundscape aura export`."""
import copy
import json
import zipfile
from pathlib import Path

import pytest

from soundscape.aura import FORMAT, Refused, check, export
from soundscape.manifest import validate

ROOT = Path(__file__).resolve().parents[1]
PIECE = ROOT / "examples" / "conveyor-garland" / "manifest.json"


def manifest() -> dict:
    return json.loads(PIECE.read_text())


def aura_warnings(m: dict) -> list[str]:
    return [i.message for i in validate(m, profile="aura").warnings if i.message.startswith("aura:")]


def test_a_shipped_piece_is_ready():
    assert aura_warnings(manifest()) == []
    assert check(manifest(), draft=False) == []


def test_no_aura_block_is_reported():
    m = manifest()
    del m["aura"]
    assert any("no aura block" in w for w in aura_warnings(m))


def test_claim_words_are_refused_in_copy():
    m = manifest()
    m["aura"]["description"] = "Pings proven to boost your focus."
    assert any("'proven'" in w for w in aura_warnings(m))
    m = manifest()
    m["aura"]["labels"]["texture-pings"] = "Brain pings"
    assert any("'brain'" in w for w in aura_warnings(m))


def test_labels_name_continuous_layers_only():
    m = manifest()
    m["aura"]["labels"]["texture-nothing"] = "Nothing"
    assert any("texture-nothing is not a continuous layer" in w for w in aura_warnings(m))


def test_category_follows_the_use_context():
    m = manifest()
    m["aura"]["category"] = "sleep"
    assert any("maps to focus" in w for w in aura_warnings(m))


def test_copy_lengths_are_schema_errors():
    m = manifest()
    m["aura"]["title"] = "x" * 33
    assert validate(m).errors


def test_only_approved_pieces_are_packaged():
    m = manifest()
    m["status"] = "review"
    assert any("status is review" in p for p in check(m, draft=False))
    assert check(m, draft=True) == []


def test_refused_without_aura_block(tmp_path):
    m = copy.deepcopy(manifest())
    del m["aura"]
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps(m))
    with pytest.raises(Refused, match="no aura block"):
        export(p, tmp_path / "x.zip", log=lambda *_: None)


@pytest.mark.needs_audio
def test_export_packs_what_aura_imports(tmp_path):
    out = export(PIECE, tmp_path / "piece.aura.zip", reference_seconds=10, log=lambda *_: None)
    with zipfile.ZipFile(out) as z:
        names = set(z.namelist())
        pkg = json.loads(z.read("package.json"))
        assert pkg["format"] == FORMAT and pkg["status"] == "approved" and pkg["aura"]["title"] == "Deep Pings"
        assert {"manifest.json", "catalogue.json"} <= names
        assert {r["file"] for r in pkg["recordings"]} <= names
        assert {p["file"] for p in pkg["plans"]} <= names and len(pkg["plans"]) == 4
        assert set(pkg["reference"]["files"]) == {"whole", "bed-pad", "texture-pings", "texture-beat"}
        cat = json.loads(z.read("catalogue.json"))
        assert all(a["frames"] == 9_120_000 for a in cat["assets"])


def test_a_nature_source_carries_only_its_source():
    m = json.loads((ROOT / "examples" / "nature-rain" / "manifest.json").read_text())
    assert m["aura"] == {"kind": "nature-source", "source": "rain"} and aura_warnings(m) == []
    m["aura"]["source"] = "brook"
    assert any("must be nature-brook" in w for w in aura_warnings(m))
    m["aura"] = {"kind": "nature-source", "source": "rain", "title": "Rain"}
    assert validate(m).errors   # no words for a grid source
