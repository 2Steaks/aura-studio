"""Phase 4: A/B tests, reference profiling, regression benchmarks (fast parts only)."""
import copy
import json
from pathlib import Path

import numpy as np
import pytest

from soundscape.abtest import _binom_two_sided, analyse, apply_overrides
from soundscape.benchmark import compare
from soundscape.render.analysis import compare_to_references, profile

ROOT = Path(__file__).resolve().parent.parent
SR = 48000


FIXTURES = {"woodland": "tests/fixtures/woodland-synthetic.json",            # frozen synthesised pieces exercise the synthesis engine
            "woodland-endless": "tests/fixtures/woodland-endless-synthetic.json",
            "rainfall": "tests/fixtures/rainfall-synthetic.json"}   # frozen synthesised woodland (rev 6) exercises the synthesis engine


def load(name="woodland"):
    return json.loads((ROOT / FIXTURES.get(name, f"examples/{name}/manifest.json")).read_text())


def test_overrides_by_id_and_index():
    m = load("woodland")
    out = apply_overrides(m, {
        "layers[event-robin].level.gain_db": -10,
        "layers[bed-forest-air].source.fallbacks[0].parameters.lowpass_hz": 12000,
        "mix.master.lowpass_hz": 19000,
    })
    robin = next(l for l in out["layers"] if l["id"] == "event-robin")
    assert robin["level"]["gain_db"] == -10
    assert out["layers"][0]["source"]["fallbacks"][0]["parameters"]["lowpass_hz"] == 12000
    assert out["mix"]["master"]["lowpass_hz"] == 19000
    assert m["mix"]["master"]["lowpass_hz"] == 16000          # original untouched


def test_binomial():
    assert _binom_two_sided(5, 10) == pytest.approx(1.0)
    assert _binom_two_sided(10, 10) == pytest.approx(2 / 1024)
    assert _binom_two_sided(0, 0) == 1.0


def test_abtest_analysis_unblinds(tmp_path):
    key = {"test": "t", "trials": {
        "real": {"clip1": "b", "clip2": "a",
                 "a": {"kind": "reference", "label": "real"}, "b": {"kind": "render", "label": "render"}},
        "pref": {"clip1": "a", "clip2": "b", "a": {"kind": "render", "label": "x"}, "b": {"kind": "render", "label": "y"}}}}
    (tmp_path / "key.json").write_text(json.dumps(key))
    (tmp_path / "results").mkdir()
    for i in range(10):   # everyone picks clip2 as real (= a, the reference): perfect identification
        (tmp_path / "results" / f"{i}.json").write_text(json.dumps({"answers": {
            "real": {"choice": "clip2", "ratings": {"clip1": {"fidelity": 2}, "clip2": {"fidelity": 5}}},
            "pref": {"choice": "clip1" if i < 5 else "unsure"}}}))
    r = analyse(tmp_path)
    assert r["listeners"] == 10
    t = r["trials"]["real"]
    assert t["identification_rate"] == 1.0 and t["p_value"] < 0.01
    assert t["mean_ratings"]["a"]["fidelity"] == 5 and t["mean_ratings"]["b"]["fidelity"] == 2
    assert r["trials"]["pref"]["chose_a"] == 5 and r["trials"]["pref"]["unsure"] == 5


def test_listening_test_files_are_consistent():
    """The committed key and page agree. Clips are audio, never committed (ADR-027): checked only
    when they are on disk (a fresh clone has none until the test is built again)."""
    d = ROOT / "evaluations/listening-tests/ab-001"
    key = json.loads((d / "key.json").read_text())
    page = (d / "index.html").read_text()
    built = (d / "clips").is_dir()
    for t in key["trials"].values():
        for s in ("a", "b"):
            assert t[s]["file"] in page
            assert not built or (d / t[s]["file"]).exists()
        assert {t["clip1"], t["clip2"]} == {"a", "b"}
    assert "real (" not in page and "render woodland" not in page      # labels never reach the page


def _noise(slope_db_oct, seconds=20, seed=0):
    rng = np.random.default_rng(seed)
    n = SR * seconds
    spec = np.fft.rfft(rng.standard_normal((n, 2)), axis=0)
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = f[1]
    spec *= ((f / 1000) ** (slope_db_oct / 6.02))[:, None]
    return np.fft.irfft(spec, n, axis=0)


def test_profile_measures_spectral_tilt_and_stereo():
    white, pink = profile(_noise(0), SR), profile(_noise(-3), SR)
    # white noise gains ~3 dB per octave band; pink is flat per octave
    assert white["spectral_balance_db"]["4000"] == pytest.approx(6, abs=1.0)
    assert abs(pink["spectral_balance_db"]["4000"]) < 1.0
    assert abs(white["stereo_correlation"]["mid"]) < 0.1
    mono = _noise(-3)[:, :1].repeat(2, 1)
    assert profile(mono, SR)["stereo_correlation"]["mid"] > 0.99


def test_reference_range_comparison():
    refs = [profile(_noise(-3, seed=s), SR) for s in (1, 2)]
    inside = compare_to_references(profile(_noise(-3, seed=3), SR), refs)
    outside = compare_to_references(profile(_noise(3, seed=3), SR), refs)
    assert inside["inside_fraction"] > outside["inside_fraction"]
    assert any("16000" in f for f in outside["findings"])


def test_benchmark_compare_flags_regressions():
    base = json.loads((ROOT / "evaluations/quality-benchmarks/woodland.json").read_text())
    assert compare(base, base) == []
    worse = copy.deepcopy(base)
    worse["metrics"]["integrated_lufs"] += 2
    worse["profile"]["spectral_balance_db"]["1000"] += 0
    worse["profile"]["spectral_balance_db"]["4000"] += 5
    first_pass = next(k for k, v in base["checks"].items() if v == "pass")
    worse["checks"][first_pass] = "fail"
    worse["missing_layers"] = base["missing_layers"] + ["event-robin"]
    issues = " | ".join(compare(base, worse))
    for s in ("integrated_lufs", "4000 Hz", "pass -> fail", "newly missing"):
        assert s in issues


@pytest.mark.needs_audio
@pytest.mark.skipif(__import__("os").environ.get("FAST") == "1", reason="renders ~2 min of audio")
def test_no_audio_regressions():
    """Renders every benchmark and compares with the committed baselines.
    After an intended change: python -m soundscape benchmark --update, and review the diff."""
    from soundscape.benchmark import run
    res = run(log=lambda *_: None)
    assert not any(res.values()), res


def test_abtest_clip_from_a_file(tmp_path):
    """A clip can be an excerpt of a render made elsewhere (AURA's player), level-matched."""
    import soundfile as sf
    from soundscape.abtest import render_clip
    sr = 48000
    t = np.arange(10 * sr) / sr
    sf.write(tmp_path / "aura.wav", np.stack([0.1 * np.sin(2 * np.pi * 440 * t)] * 2, 1), sr)
    x, rate, meta = render_clip({"file": "aura.wav", "start_s": 2}, 4, -23, tmp_path)
    assert rate == sr and x.shape == (4 * sr, 2)
    assert meta == {"kind": "file", "source_file": "aura.wav", "start_s": 2}
