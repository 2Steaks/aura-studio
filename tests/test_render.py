import copy
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from soundscape.__main__ import main
from soundscape.render import compile_timeline, render
from soundscape.render.analysis import analyse, ioi_cv
from soundscape.render.assets import Catalogue, Resolver
from soundscape.render.dist import rng_for, sample
from soundscape.render.models import CONTINUOUS_MODELS, EVENT_MODELS, Ctx
from soundscape.render.timeline import Automation

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = sorted(ROOT.glob("examples/*/manifest.json"))
SR = 16000  # tests render at low rate for speed


FIXTURES = {"woodland": "tests/fixtures/woodland-synthetic.json",            # frozen synthesised pieces exercise the synthesis engine
            "woodland-endless": "tests/fixtures/woodland-endless-synthetic.json",
            "rainfall": "tests/fixtures/rainfall-synthetic.json"}   # frozen synthesised woodland (rev 6) exercises the synthesis engine


def load(name="woodland"):
    return json.loads((ROOT / FIXTURES.get(name, f"examples/{name}/manifest.json")).read_text())


def layer(m, lid):
    return next(l for l in m["layers"] if l["id"] == lid)


# ---------- determinism ----------

def test_rng_streams_independent_of_other_layers():
    a = rng_for(1, "event-robin").random(3)
    b = rng_for(1, "event-robin").random(3)
    c = rng_for(1, "event-blackbird").random(3)
    assert np.array_equal(a, b) and not np.array_equal(a, c)


def test_timeline_deterministic_and_seed_sensitive():
    m = load()
    t1, t2 = compile_timeline(m).to_json(), compile_timeline(m).to_json()
    assert t1 == t2
    m["seed"] += 1
    assert compile_timeline(m).to_json() != t1


def test_adding_a_layer_does_not_change_others():
    m = load()
    before = compile_timeline(m).to_json()["events"]["event-robin"]
    m2 = copy.deepcopy(m)
    extra = copy.deepcopy(layer(m2, "event-puddle-drips"))
    extra["id"] = "event-puddle-drips-2"
    m2["layers"].append(extra)
    assert compile_timeline(m2).to_json()["events"]["event-robin"] == before


@pytest.mark.needs_audio
def test_render_bit_identical():
    m = load()
    a = render(m, duration_s=12, sample_rate=SR).audio
    b = render(m, duration_s=12, sample_rate=SR).audio
    assert np.array_equal(a, b)


# ---------- timeline semantics ----------

def test_event_density_matches_plan():
    """Reduced-variance onsets: counts stay near the planned rate even at low rates."""
    m = load()
    m["evolution"]["phases"] = [{"id": "flat", "start_s": 0, "end_s": 300, "description": "no modulation"}]
    layer(m, "event-canopy-gusts").pop("triggers")
    counts = []
    for seed in range(12):
        m["seed"] = seed
        counts.append(len(compile_timeline(m).events["event-robin"]))
    # robin 0.8-1.6 /min x 5 min ~ 6 events; true Poisson would often give 1-2
    assert min(counts) >= 3 and abs(np.mean(counts) - 6) < 2


def test_min_gap_and_max_simultaneous():
    m = load()
    tl = compile_timeline(m)
    gusts = [e.onset_s for e in tl.events["event-canopy-gusts"]]
    assert all(b - a >= 35 for a, b in zip(gusts, gusts[1:]))
    drips = tl.events["event-leaf-drips"]
    for e in drips:
        active = [x for x in drips if x.onset_s <= e.onset_s < x.onset_s + x.duration_s]
        assert len(active) <= 3


def test_triggers_spawn_events_after_source():
    tl = compile_timeline(load())
    gust_on = [e.onset_s for e in tl.events["event-canopy-gusts"]]
    spawned = [e for e in tl.events["event-leaf-drips"] if e.triggered_by == "event-canopy-gusts"]
    assert spawned
    for e in spawned:
        assert any(0 < e.onset_s - g < 25 for g in gust_on)


def test_avoid_overlap_respected():
    tl = compile_timeline(load())
    robin, bb = tl.events["event-robin"], tl.events["event-blackbird"]
    for b in bb:
        for r in robin:
            assert not (r.onset_s < b.onset_s + b.duration_s and b.onset_s < r.onset_s + r.duration_s)


def test_evolution_scales_rate():
    """Blackbird is silenced (scale 0) for the first 75 s."""
    tl = compile_timeline(load())
    assert all(e.onset_s >= 75 for e in tl.events["event-blackbird"])


def test_no_repeat_within():
    tl = compile_timeline(load())
    v = [e.variant for e in tl.events["event-leaf-drips"] if e.triggered_by is None]
    for i in range(12, len(v)):
        assert v[i] not in v[i - 12:i]


def test_automation_curve_shapes():
    a = Automation(0.0, [(10, 20, 0.0, 1.0, "s-curve")])
    assert a.value(5) == 0 and a.value(25) == 1 and abs(a.value(15) - 0.5) < 1e-9


def test_distribution_sampling_bounds():
    r = np.random.default_rng(0)
    xs = [sample({"dist": "truncnorm", "mean": 0, "std": 5, "min": -1, "max": 1}, r) for _ in range(500)]
    assert min(xs) >= -1 and max(xs) <= 1


# ---------- models ----------

@pytest.mark.parametrize("name", sorted(EVENT_MODELS))
def test_event_models(name):
    x = EVENT_MODELS[name]({}, Ctx(SR, SR * 2, np.random.default_rng(1)))
    assert x.ndim == 1 and len(x) > 0 and np.all(np.isfinite(x))
    assert np.isclose(np.max(np.abs(x)), 1.0, atol=0.25)


@pytest.mark.parametrize("name", sorted(CONTINUOUS_MODELS))
def test_continuous_models(name):
    x = CONTINUOUS_MODELS[name]({}, Ctx(SR, SR * 5, np.random.default_rng(1)))
    assert x.shape == (SR * 5, 2) and np.all(np.isfinite(x))
    rms_db = 20 * np.log10(np.sqrt(np.mean(x ** 2)))
    assert abs(rms_db + 20) < 0.5
    assert abs(np.corrcoef(x[:, 0], x[:, 1])[0, 1]) < 0.9, "channels should be decorrelated"


# ---------- source resolution ----------

def test_resolver_falls_back_and_explains():
    res = Resolver(Catalogue([], ROOT), set(CONTINUOUS_MODELS)).resolve(load()["layers"][0]["source"])
    (_, r), = res
    assert r.method == "procedural" and "no matching licensed asset" in r.reasons[0]


def test_recording_path_with_catalogued_asset(tmp_path):
    """A catalogued, licensed recording wins over the procedural fallback and is looped."""
    sr = 48000
    t = np.arange(sr * 3) / sr
    tone = 0.1 * np.stack([np.sin(2 * np.pi * 220 * t)] * 2, 1)
    wav = tmp_path / "bed.wav"
    sf.write(wav, tone, sr, subtype="PCM_24")
    cat = {"catalogue_version": "0.1.0", "assets": [{
        "id": "test-bed", "path": "bed.wav", "sha256": hashlib.sha256(wav.read_bytes()).hexdigest(),
        "origin": "field-recording", "description": "test", "tags": ["forest", "ambience", "quiet", "stereo"],
        "licence": {"type": "CC0"},
        "technical": {"duration_s": 3, "sample_rate": 48000, "channels": 2, "bit_depth": 24, "noise_floor_dbfs": -80}}]}
    (tmp_path / "catalogue.json").write_text(json.dumps(cat))
    m = load()
    m["layers"][0]["source"]["requirements"]["min_duration_s"] = 1
    res = render(m, duration_s=8, sample_rate=SR, catalogue=Catalogue.load(tmp_path / "catalogue.json"))
    assert res.report["layers"]["bed-forest-air"]["method"] == "recording"


def test_nc_licence_rejected(tmp_path):
    cat = Catalogue([{"id": "x", "tags": ["forest", "ambience", "quiet", "stereo"], "licence": {"type": "CC-BY-NC"},
                      "technical": {"sample_rate": 48000, "duration_s": 600}}], tmp_path)
    assert cat.find(load()["layers"][0]["source"]) == []


def test_missing_layers_reported():
    res = render(load(), duration_s=8, sample_rate=SR, catalogue=Catalogue([], ROOT))   # no recordings available
    assert set(res.report["missing_layers"]) == {"event-robin", "event-blackbird", "accent-woodpigeon"}


# ---------- full render + analysis ----------

@pytest.mark.needs_audio
@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.parent.name)
def test_examples_render(path):
    m = json.loads(path.read_text())
    res = render(m, duration_s=20, sample_rate=SR, keep_stems=True)
    x = res.audio
    assert x.shape == (20 * SR, 2) and np.all(np.isfinite(x))
    a = analyse(x, SR, m, res.timeline, res.stems)
    if np.any(x):
        assert a["metrics"]["integrated_lufs_abs_error"] < 0.5
        assert a["metrics"]["true_peak_dbtp"] <= m["mix"]["max_true_peak_dbtp"] + 0.3


def test_ioi_cv_distinguishes_periodic():
    assert ioi_cv(np.arange(0, 100, 5.0)) < 0.05
    assert ioi_cv(np.cumsum(np.random.default_rng(0).exponential(5, 200))) > 0.7


def test_cli_render(tmp_path, capsys):
    out, rep = tmp_path / "w.wav", tmp_path / "r.json"
    empty = tmp_path / "empty.json"
    empty.write_text('{"catalogue_version": "0.1.0", "assets": []}')
    code = main(["render", str(ROOT / "tests/fixtures/woodland-synthetic.json"), "-o", str(out),
                 "--duration", "10", "--report", str(rep), "--catalogue", str(empty)])
    assert code == 0 and out.exists()
    report = json.loads(rep.read_text())
    assert {"render", "analysis"} <= set(report)
    assert "not rendered" in capsys.readouterr().out


# ---------- S01.1 partial validation ----------

def test_partial_validation():
    from soundscape.manifest import validate
    m = load()
    for k in ("layers", "evolution", "mix"):
        m.pop(k)
    assert validate(m).errors                       # full validation: missing sections
    assert not validate(m, partial=True).errors     # partial: fine
    m["environment"]["sound_sources"][0]["zone"] = "nowhere"
    assert validate(m, partial=True).errors         # present sections still checked
    m2 = load()
    m2.pop("environment")
    assert any("need the environment" in i.message for i in validate(m2, partial=True).errors)


# ---------- catalogue ingest ----------

def test_catalogue_ingest(tmp_path):
    from soundscape.catalogue import add
    sr = 48000
    rng = np.random.default_rng(0)
    x = 0.001 * rng.standard_normal(sr * 6)
    t = np.arange(int(0.6 * sr)) / sr
    for start in (0.5, 2.0, 4.0):                     # three "phrases"
        i = int(start * sr)
        x[i:i + len(t)] += 0.3 * np.sin(2 * np.pi * 3000 * t) * np.hanning(len(t))
    src = tmp_path / "phrases.wav"
    sf.write(src, np.stack([x, x], 1), sr, subtype="PCM_24")
    (tmp_path / "catalogue.json").write_text('{"catalogue_version": "0.1.0", "assets": []}')
    a = add(str(src), "test-bird", ["robin", "birdsong"], "CC0", catalogue_path=tmp_path / "catalogue.json", segments="auto")
    assert len(a["segments"]) == 3
    assert a["technical"]["noise_floor_dbfs"] < -50
    assert Catalogue.load(tmp_path / "catalogue.json").assets[0]["id"] == "test-bird"
    with pytest.raises(ValueError):
        add(str(src), "nc", ["x"], "CC-BY-NC", catalogue_path=tmp_path / "catalogue.json")
    with pytest.raises(ValueError):
        add(str(src), "test-bird", ["x"], "CC0", catalogue_path=tmp_path / "catalogue.json")


# ---------- S09.1 clicks ----------

def test_click_detector_finds_injected_and_ignores_render():
    from soundscape.render.analysis import detect_clicks
    sr = 48000
    m = load()
    res = render(m, duration_s=40, sample_rate=sr, keep_stems=True, catalogue=Catalogue([], ROOT))   # synthesis only
    on = [e.onset_s for k, v in res.timeline.events.items() if k in res.stems for e in v]
    kw = dict(band=(12000, 16000), ref_band=(3200, 7200))
    assert detect_clicks(res.audio, sr, on, **kw) == []
    ts = [t for t in (10.0, 20.0, 30.0) if all(abs(t - o) > 0.2 for o in on)]
    y = res.audio.copy()
    for t in ts:
        y[int(t * sr):int(t * sr) + 3] += 0.01
    assert set(ts) <= set(detect_clicks(y, sr, on, **kw))


# ---------- S07.1 binaural ----------

def test_hrir_cues():
    from soundscape.render.binaural import hrir
    sr = 48000
    right, left, front, up = hrir(90, 0, sr), hrir(-90, 0, sr), hrir(0, 0, sr), hrir(0, 60, sr)
    ild = lambda h: 10 * np.log10(np.sum(h[:, 1] ** 2) / np.sum(h[:, 0] ** 2))  # noqa: E731
    assert ild(right) > 8 and ild(left) < -8 and abs(ild(front)) < 0.1
    lag = lambda h: np.argmax(np.abs(h[:, 0])) - np.argmax(np.abs(h[:, 1]))     # noqa: E731
    assert 20 <= lag(right) <= 40                      # right ear leads by ~0.6 ms
    assert not np.allclose(front, up)                  # elevation changes the response
    for h in (right, front, up):
        assert np.isclose(np.sum(h ** 2), 1.0)


@pytest.mark.needs_audio
def test_binaural_render():
    res = render(load(), duration_s=10, sample_rate=48000, binaural=True)
    assert res.report["output"] == "binaural" and np.all(np.isfinite(res.audio))


def test_freesound_licence_mapping_and_source_walk():
    from soundscape.freesound import licence_of, recording_sources
    assert licence_of("http://creativecommons.org/publicdomain/zero/1.0/") == "CC0"
    assert licence_of("https://creativecommons.org/licenses/by/4.0/") == "CC-BY"
    assert licence_of("https://creativecommons.org/licenses/by-nc/4.0/") is None
    assert licence_of("http://creativecommons.org/licenses/sampling+/1.0/") is None
    texts = [s["search"]["text"] for _, s in recording_sources(load())]
    assert any("robin" in t for t in texts) and any("rustle" in t for t in texts)   # incl. hybrid parts


def test_sequential_order_plays_take_straight_through():
    """continuity.order sequential: back-to-back slices, wrapping only after the whole take,
    so no material recurs within one pass (ab-005: a single 285 s take as the bed)."""
    from types import SimpleNamespace
    from soundscape.render.engine import Engine
    sr = 1000
    m = load()
    layer = m["layers"][0]
    layer["continuity"]["order"] = "sequential"
    eng = Engine(m, Catalogue([], ROOT), sample_rate=sr)
    take = (np.arange(285 * sr, dtype=float) + 1)[:, None].repeat(2, 1)   # sample value = position in the take
    eng._asset_audio = lambda a: take
    res = SimpleNamespace(assets=[{"id": "take"}])
    n = 70 * sr
    starts = []
    for i in range(6):
        y, gain = eng._recording_slice(eng._recording_choice(layer, res, i, n, np.random.default_rng(i)), n)
        y = y[:, 0] * gain
        c = y[1] - y[0]                      # normalisation is one constant gain per slice
        starts.append(round(y[0] / c - 1))
    assert starts == [0, 60 * sr, 120 * sr, 180 * sr, 0, 60 * sr]   # 60 s steps; (285-70)//60+1 = 4 slices per pass


def test_sequential_joins_reproduce_the_take():
    """Consecutive sequential slices overlap on identical audio; complementary fades and one
    gain per take make the join sample-exact (ab-006: a blend of two moments was heard)."""
    from types import SimpleNamespace
    from soundscape.render.engine import Engine
    sr = 1000
    m = load()
    layer = m["layers"][0]
    layer["continuity"]["order"] = "sequential"
    layer.setdefault("processing", {})["highpass_hz"] = 0
    eng = Engine(m, Catalogue([], ROOT), sample_rate=sr)
    rng = np.random.default_rng(0)
    take = rng.standard_normal((285 * sr, 2)) * 0.05
    a = {"id": "take"}
    eng._asset_audio = lambda _a: take
    eng.used[layer["id"]] = [(None, SimpleNamespace(method="recording", assets=[a], source={}))]
    assert eng._seq_contiguous(layer, 1) and eng._seq_contiguous(layer, 3) and not eng._seq_contiguous(layer, 4)
    n = 70 * sr
    def segment(i):
        y, gain = eng._recording_slice(eng._recording_choice(layer, SimpleNamespace(assets=[a]), i, n, rng), n)
        return y * gain
    s0, s1 = segment(0), segment(1)
    from soundscape.render.engine import _equal_power, SEGMENT_S, SEGMENT_XFADE_S
    xf = int(SEGMENT_XFADE_S * sr)
    joined = s0[60 * sr:] * (_equal_power(xf, False) ** 2)[:, None] + s1[:xf] * (_equal_power(xf, True) ** 2)[:, None]
    g = s0[0, 0] / take[0, 0]
    assert np.allclose(joined, take[60 * sr:70 * sr] * g)


def test_freesound_pkce_and_public_client_exchange():
    import base64
    import hashlib
    import urllib.parse
    from soundscape import freesound as F
    verifier, challenge = F.pkce_pair()
    assert 43 <= len(verifier) <= 128
    assert challenge == base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(F.authorize_url("cid", challenge)).query)
    assert q["code_challenge_method"] == ["S256"] and q["code_challenge"] == [challenge] and q["response_type"] == ["code"]
    sent = {}

    def post(url, data):
        sent.update(url=url, body=urllib.parse.parse_qs(data.decode()))
        return b'{"access_token": "t", "refresh_token": "r", "expires_in": 86400}'
    tok = F.exchange_code("cid", "abc", verifier, post=post)
    assert tok["access_token"] == "t" and sent["url"].endswith("/oauth2/access_token/")
    assert sent["body"] == {"client_id": ["cid"], "grant_type": ["authorization_code"], "code": ["abc"],
                            "code_verifier": [verifier], "redirect_uri": [F.PERMISSION_GRANTED]}   # no client_secret


def test_catalogue_fetch_routes_and_verifies(tmp_path, monkeypatch):
    """Audio isn't in git: fetch downloads previews with the API key and originals with the
    OAuth token, and keeps a file only when its bytes match the catalogued sha256."""
    from soundscape import freesound as F
    good, bad = b"preview-bytes", b"original-bytes"
    assets = [
        {"id": "fs-1", "path": "field-recording/fs-1.ogg", "sha256": hashlib.sha256(good).hexdigest(),
         "licence": {"source_url": "https://freesound.org/s/1/"}, "quality": {"issues": ["lossy-preview"]}},
        {"id": "fs-2", "path": "field-recording/fs-2.wav", "sha256": hashlib.sha256(b"something else").hexdigest(),
         "licence": {"source_url": "https://freesound.org/s/2/"}, "quality": {"issues": []}},
        {"id": "own-3", "path": "field-recording/own-3.wav", "sha256": "0" * 64, "licence": {}, "quality": {}},
    ]
    (tmp_path / "catalogue.json").write_text(json.dumps({"assets": assets}))
    calls = []

    def fake_get(url, key=None, oauth=None):
        calls.append((url, key, oauth))
        if url.endswith("?fields=previews"):
            return json.dumps({"previews": {"preview-hq-ogg": "https://cdn/1.ogg"}}).encode()
        return good if url == "https://cdn/1.ogg" else bad
    monkeypatch.setattr(F, "_get", fake_get)
    res = F.fetch_audio(tmp_path / "catalogue.json", key="k", oauth="t", log=lambda *_: None)
    assert res["fetched"] == ["fs-1"] and (tmp_path / "field-recording/fs-1.ogg").read_bytes() == good
    assert dict(res["failed"]).keys() == {"fs-2", "own-3"} and not (tmp_path / "field-recording/fs-2.wav").exists()
    assert ("https://freesound.org/apiv2/sounds/2/download/", None, "t") in calls
    again = F.fetch_audio(tmp_path / "catalogue.json", key=None, oauth=None, ids={"fs-1"}, log=lambda *_: None)
    assert again["ok"] == ["fs-1"] and len(calls) == 3      # cached and verified: no download


def test_inaturalist_licences_taxon_and_search(monkeypatch):
    """Only cc0/cc-by sounds survive; the taxon comes from a genus-species tag."""
    from soundscape import inaturalist as N
    assert [N.licence_of(c) for c in ("cc0", "CC-BY", "cc-by-nc", "cc-by-sa", None)] == ["CC0", "CC-BY", None, None, None]
    src = {"search": {"text": "robin song", "tags": ["robin", "erithacus-rubecula", "birdsong"]}}
    assert N.taxon_of(src) == "Erithacus rubecula"
    assert N.taxon_of({"search": {"text": "rain", "tags": ["dawn-chorus2", "rain"]}}) is None
    seen = {}

    def fake_api(path, **params):
        if path == "taxa":                      # a renamed species resolves through matched_term
            return {"results": [{"id": 12, "name": "Erithacus rubecula", "matched_term": "Erithacus rubecula"}]}
        seen.update(params)
        return {"results": [{"id": 8, "taxon": {"id": 99, "ancestor_ids": [1, 99]}, "sounds": [
            {"id": 7, "license_code": "cc0", "file_url": "https://x/7.mp3"}]},     # another species: dropped
            {"id": 9, "taxon": {"id": 12}, "sounds": [
            {"id": 1, "license_code": "cc0", "file_url": "https://x/1.mp3"},
            {"id": 2, "license_code": "cc-by-nc", "file_url": "https://x/2.mp3"},
            {"id": 3, "license_code": "cc-by", "file_url": "https://x/3.wav", "hidden": True}]}]}
    monkeypatch.setattr(N, "_api", fake_api)
    assert [s["id"] for _, s in N.search(src)] == [1]
    assert seen["taxon_id"] == 12 and seen["q"] is None and seen["sound_license"] == "cc0,cc-by"


def test_catalogue_fetch_inaturalist(tmp_path, monkeypatch):
    """iNaturalist assets re-download by observation and are kept only when the sha256 matches."""
    from soundscape import freesound as F, inaturalist as N
    data = b"wav-bytes"
    assets = [
        {"id": "inat-5", "path": "field-recording/inat-5.wav", "sha256": hashlib.sha256(data).hexdigest(),
         "licence": {"source_url": "https://www.inaturalist.org/observations/77"}, "quality": {}},
        {"id": "inat-6", "path": "field-recording/inat-6.wav", "sha256": "0" * 64,
         "licence": {"source_url": "https://www.inaturalist.org/observations/78"}, "quality": {}},
    ]
    (tmp_path / "catalogue.json").write_text(json.dumps({"assets": assets}))
    monkeypatch.setattr(N, "_api", lambda path, **_: {"results": [{"id": int(path.rsplit("/", 1)[1]), "sounds": [
        {"id": 5, "file_url": "https://x/5.wav"}, {"id": 6, "file_url": "https://x/6.wav"}]}]})
    monkeypatch.setattr(N, "_get", lambda url, *a, **k: data)
    res = F.fetch_audio(tmp_path / "catalogue.json", log=lambda *_: None)
    assert res["fetched"] == ["inat-5"] and (tmp_path / "field-recording/inat-5.wav").read_bytes() == data
    assert "differs from the catalogued sha256" in dict(res["failed"])["inat-6"]
    assert not (tmp_path / "field-recording/inat-6.wav").exists()
