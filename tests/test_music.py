"""Composed music layers (ADR-028): `music fit` makes a take the engine wraps on the loop's own start,
and `check_layer` refuses what would cut the music off its bar line."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from soundscape.__main__ import main
from soundscape.music import check_layer, fit, loop_seconds_for, stretch_loop
from soundscape.render.assets import Catalogue
from soundscape.render.engine import SEGMENT_S, SEGMENT_XFADE_S, Engine

ROOT = Path(__file__).resolve().parent.parent
SR = 48000
LOOP_S = 2 * SEGMENT_S


def beat_loop(n: int, sr: int = SR) -> np.ndarray:
    """A loop with sharp attacks on a grid (where a misaligned join would show) over a held chord."""
    t = np.arange(n) / sr
    x = 0.05 * (np.sin(2 * np.pi * 110 * t) + np.sin(2 * np.pi * 165 * t + 1))
    beat = n // 144                                  # 144 'beats' in the loop
    for k in range(144):
        x[k * beat:k * beat + 200] += 0.3 * np.exp(-np.arange(200) / 30) * (1 if k % 4 else 2)
    return np.stack([x, x], 1)                       # identical channels: placement is then one gain


def test_loop_length_must_be_a_multiple_of_the_slice_step():
    assert loop_seconds_for(899.99964) == 900                       # 270 bars at 72.000029 BPM
    with pytest.raises(ValueError, match="whole multiple"):
        loop_seconds_for(912.0)


def test_stretch_keeps_the_loop_seamless():
    n = SR * 2
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * 330 * t)[:, None]                        # 660 whole cycles: seamless
    y = stretch_loop(x, n + 17)[:, 0]
    ideal = np.sin(2 * np.pi * 330 * n / (n + 17) * np.arange(n + 17) / SR)
    assert np.max(np.abs(y - ideal)) < 1e-4                          # ~-80 dB, the wrap included


def test_fit_writes_loop_plus_head(tmp_path):
    n_in = int(LOOP_S * SR) - 17                                    # as a MIDI tempo rounding leaves it
    sf.write(tmp_path / "loop.wav", beat_loop(n_in), SR, subtype="PCM_24")
    r = fit(tmp_path / "loop.wav", tmp_path / "take.wav")
    take, sr = sf.read(tmp_path / "take.wav", always_2d=True)
    head = int(SEGMENT_XFADE_S * SR)
    assert sr == SR and len(take) == int(LOOP_S * SR) + head == r["take_frames"]
    assert np.array_equal(take[-head:], take[:head])                # the head is the loop's own start
    assert abs(r["pitch_cents"]) < 0.01


@pytest.fixture
def music_piece(tmp_path):
    n = int(LOOP_S * SR)
    sf.write(tmp_path / "loop.wav", beat_loop(n - 17), SR, subtype="PCM_24")
    fit(tmp_path / "loop.wav", tmp_path / "take.wav")
    loop = sf.read(tmp_path / "take.wav", always_2d=True)[0][:n]
    asset = {"id": "music-test", "path": "take.wav", "sha256": hashlib.sha256((tmp_path / "take.wav").read_bytes()).hexdigest(),
             "origin": "composed", "description": "test loop", "tags": ["music"], "licence": {"type": "owned"},
             "composition": {"project": "assets/composed/music-test", "loop_seconds": LOOP_S},
             "technical": {"duration_s": LOOP_S + SEGMENT_XFADE_S, "sample_rate": SR, "channels": 2, "bit_depth": 24}}
    # the same loop twice over (plus its head): there, 120 s is an interior join, not a wrap
    sf.write(tmp_path / "take2.wav", np.concatenate([loop, loop, loop[:int(SEGMENT_XFADE_S * SR)]]), SR, subtype="PCM_24")
    asset2 = dict(asset, id="music-test-2", path="take2.wav",
                  sha256=hashlib.sha256((tmp_path / "take2.wav").read_bytes()).hexdigest(),
                  composition={"project": "assets/composed/music-test", "loop_seconds": 2 * LOOP_S},
                  technical=dict(asset["technical"], duration_s=2 * LOOP_S + SEGMENT_XFADE_S))
    (tmp_path / "catalogue.json").write_text(json.dumps({"catalogue_version": "0.1.0", "assets": [asset, asset2]}))
    layer = {"id": "texture-music", "name": "music", "role": "texture", "behaviour": "continuous", "source_ref": "music",
             "source": {"type": "recording", "search": {"text": "music"}, "asset_ids": ["music-test"],
                        "requirements": {"licence": ["owned"]}},
             "spatial": {"zone": "near", "azimuth_deg": 0, "width": 1}, "level": {"gain_db": -18},
             "continuity": {"min_unique_material_s": LOOP_S, "crossfade_s": 0, "order": "sequential", "gain_drift_db": 0},
             "processing": {"reverb_send": 0}, "rationale": "test"}
    m = json.loads((ROOT / "examples/woodland-endless/manifest.json").read_text())   # its environment and mix
    m.update(duration={"mode": "endless", "cycle_seconds": LOOP_S}, layers=[layer], evolution={"phases": [
        {"id": "all", "start_s": 0, "end_s": LOOP_S, "description": "steady"}]})
    return m, Catalogue.load(tmp_path / "catalogue.json"), loop, asset


def _stem(m, cat, asset_id, t0, t1):
    m = json.loads(json.dumps(m))
    m["layers"][0]["source"]["asset_ids"] = [asset_id]
    m["duration"]["cycle_seconds"] = 2 * LOOP_S
    m["evolution"]["phases"][0]["end_s"] = 2 * LOOP_S
    _, stems = Engine(m, cat, sample_rate=SR).render_window(t0, t1, keep_stems=True)
    return stems["texture-music"]


def test_engine_wraps_a_fitted_take_on_the_loop_start(music_piece):
    """The wrap of a one-loop take sounds exactly like the same moment inside a two-loop take, where it is an
    ordinary contiguous join: no swell (equal-power fades of identical audio add 3 dB), no offset."""
    m, cat, _, _ = music_piece
    t0, t1 = LOOP_S - 2, LOOP_S + SEGMENT_XFADE_S + 2
    wrap = _stem(m, cat, "music-test", t0, t1)
    inner = _stem(m, cat, "music-test-2", t0, t1)
    g = float(np.sum(wrap * inner) / np.sum(inner * inner))        # the two takes' RMS gains differ a little
    resid = np.max(np.abs(wrap - g * inner)) / np.max(np.abs(g * inner))
    assert resid < 1e-3, f"wrap differs from a contiguous join: {20 * np.log10(resid):.1f} dB"
    sec = [20 * np.log10(np.sqrt(np.mean(wrap[k * SR:(k + 1) * SR] ** 2))) for k in range(int(t1 - t0))]
    assert max(sec) - min(sec) < 0.5, f"level moves {max(sec) - min(sec):.2f} dB across the wrap"


def test_check_layer_accepts_the_recipe(music_piece):
    m, _, _, asset = music_piece
    frames = int((LOOP_S + SEGMENT_XFADE_S) * SR)
    assert check_layer(m["layers"][0], asset, m, frames, SR) == []


@pytest.mark.parametrize("change, expect", [
    (lambda l, m: l["continuity"].update(order="random"), "sequential"),
    (lambda l, m: l["continuity"].update(gain_drift_db=1), "gain_drift_db"),
    (lambda l, m: m["duration"].update(cycle_seconds=LOOP_S * 1.5), "drift against"),
])
def test_check_layer_refuses(music_piece, change, expect):
    m, _, _, asset = music_piece
    change(m["layers"][0], m)
    problems = check_layer(m["layers"][0], asset, m, int((LOOP_S + SEGMENT_XFADE_S) * SR), SR)
    assert any(expect in p for p in problems), problems


def test_check_layer_catches_17_samples(music_piece):
    m, _, _, asset = music_piece
    problems = check_layer(m["layers"][0], asset, m, int((LOOP_S + SEGMENT_XFADE_S) * SR) - 17, SR)
    assert any("music fit" in p for p in problems), problems


def test_cli_fit(tmp_path, capsys):
    sf.write(tmp_path / "loop.wav", beat_loop(int(SEGMENT_S * SR) + 5), SR, subtype="PCM_24")
    assert main(["music", "fit", str(tmp_path / "loop.wav"), "-o", str(tmp_path / "take.wav")]) == 0
    assert "loop 60 s + head" in capsys.readouterr().out
    assert sf.info(str(tmp_path / "take.wav")).frames == int((SEGMENT_S + SEGMENT_XFADE_S) * SR)


def test_composed_assets_skip_field_recording_contamination_flags(tmp_path):
    """A held chord is a harmonic series that stays put: 'machine-tone' on a field recording, music on a composed take."""
    from soundscape import catalogue
    t = np.arange(70 * SR) / SR
    x = sum(0.1 / k * np.sin(2 * np.pi * 220 * k * t) for k in range(1, 7))
    sf.write(tmp_path / "held.wav", np.stack([x, x], 1), SR, subtype="PCM_24")
    cat = tmp_path / "catalogue.json"
    cat.write_text(json.dumps({"catalogue_version": "0.1.0", "assets": []}))
    as_field = catalogue.add(str(tmp_path / "held.wav"), "as-field", ["x"], "owned", cat)
    as_music = catalogue.add(str(tmp_path / "held.wav"), "as-music", ["x"], "owned", cat, origin="composed",
                             composition={"project": "p", "loop_seconds": 60.0})
    assert "machine-tone" in as_field["quality"]["issues"]
    assert not {"machine-tone", "hum", "looped-upload", "wind-noise"} & set(as_music["quality"]["issues"])
