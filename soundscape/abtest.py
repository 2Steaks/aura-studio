"""Blind A/B listening tests.

    python -m soundscape abtest build evaluations/listening-tests/<id>/spec.json
    python -m soundscape abtest analyse evaluations/listening-tests/<id>   # reads results/*.json

A spec lists trials; each trial compares two clips. A clip is a render of a
manifest (optionally with overrides, optionally binaural, optionally from another
catalogue, e.g. an earlier revision's recordings), an excerpt of a reference
recording, or an excerpt of an audio file rendered elsewhere (`"file"`, relative to the
repo root: AURA's render of a piece, held against this engine's). Clips are 160 kbps MP3, or lossless FLAC with `"clip_format": "flac"`
(MP3 removes most of the audio above ~16 kHz, so use FLAC when that band is what differs). Clips are loudness-matched (so "louder" never wins),
given opaque names, and their order is randomised per trial; the key is kept
next to the clips and never shown on the page.

Trial kinds:
- "identify": which clip is the real recording? (fidelity: 50 % = indistinguishable)
- "prefer":   which clip is better for the stated question?
Both can also ask 1-5 ratings per clip on chosen dimensions.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from .manifest import validate
from .render import dsp
from .render.assets import Catalogue
from .render.engine import Engine

REF_CATALOGUE = Path(__file__).resolve().parent.parent / "evaluations" / "reference-library" / "catalogue.json"
DIMENSIONS = {
    "fidelity": "Sounds like a real place",
    "coherence": "Everything belongs together",
    "spatial_realism": "Convincing depth and space",
    "temporal_realism": "Moves and changes naturally",
    "listening_comfort": "Pleasant to listen to for a long time",
}


# ---------- overrides ----------

_SEG = re.compile(r"([a-z_]+)(?:\[([^\]]+)\])?")


def apply_overrides(manifest: dict, overrides: dict) -> dict:
    """Set values by path. `layers[event-robin].level.gain_db` selects a list item by its id."""
    m = copy.deepcopy(manifest)
    for path, value in overrides.items():
        node, parts = m, path.split(".")
        for i, part in enumerate(parts):
            key, sel = _SEG.fullmatch(part).groups()
            last = i == len(parts) - 1
            if sel is not None:   # [id] selects by id, [0] by index
                node = node[key][int(sel)] if sel.isdigit() else next(x for x in node[key] if x.get("id") == sel)
                if last:
                    raise ValueError("path must end in a field, not a list item")
            elif last:
                node[key] = value
            else:
                node = node[key]
    return m


# ---------- clips ----------

def _finish(x: np.ndarray, sr: int, lufs: float) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    x = x[:, :2]
    f = int(0.5 * sr)
    ramp = np.sin(np.linspace(0, np.pi / 2, f))[:, None] ** 2
    x[:f] *= ramp
    x[-f:] *= ramp[::-1]
    x *= 10 ** ((lufs - dsp.integrated_lufs(x, sr)) / 20)
    return dsp.limit(x, sr, -1.3)


def render_clip(side: dict, seconds: float, lufs: float, root: Path) -> tuple[np.ndarray, int, dict]:
    if "reference" in side:
        cat = Catalogue.load(REF_CATALOGUE)
        asset = next(a for a in cat.assets if a["id"] == side["reference"])
        start = side.get("start_s", 0.0)
        info = sf.info(str(cat.base / asset["path"]))
        x, sr = sf.read(str(cat.base / asset["path"]), start=int(start * info.samplerate),
                        stop=int((start + seconds) * info.samplerate), always_2d=True)
        return _finish(x, sr, lufs), sr, {"kind": "reference", "asset": asset["id"], "attribution": asset["licence"].get("attribution"),
                                          "source_url": asset["licence"].get("source_url"), "start_s": start}
    if "file" in side:   # a render made elsewhere (AURA's player), measured the same way
        path = (root / side["file"]).resolve()
        start = side.get("start_s", 0.0)
        info = sf.info(str(path))
        x, sr = sf.read(str(path), start=int(start * info.samplerate),
                        stop=int((start + seconds) * info.samplerate), always_2d=True)
        return _finish(x, sr, lufs), sr, {"kind": "file", "source_file": side["file"], "start_s": start,
                                          **({"assets": side["assets"]} if side.get("assets") else {})}
    m = json.loads((root / side["manifest"]).read_text())
    if side.get("overrides"):
        m = apply_overrides(m, side["overrides"])
    rep = validate(m)
    if rep.errors:
        raise ValueError(f"variant invalid: {rep.errors[0]}")
    cat = Catalogue.load(root / side["catalogue"]) if side.get("catalogue") else None
    eng = Engine(m, cat, binaural=side.get("binaural"))
    used = sorted({a for l in m["layers"] for a in l.get("source", {}).get("asset_ids", [])})
    start = side.get("start_s", 0.0)
    mix, _ = eng.render_window(start, start + seconds)
    return _finish(mix[: int(seconds * eng.sr)], eng.sr, lufs), eng.sr, {
        "kind": "render", "manifest": m["id"], "revision": m["provenance"]["revision"], "start_s": start,
        "overrides": side.get("overrides", {}), "binaural": bool(side.get("binaural")), "assets": used,
        **({"catalogue": side["catalogue"]} if side.get("catalogue") else {})}


def _mp3(wav: Path, mp3: Path, kbps: int = 160):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav), "-b:a", f"{kbps}k", str(mp3)], check=True)


def build(spec_path: str | Path, root: Path | None = None) -> Path:
    spec_path = Path(spec_path)
    spec = json.loads(spec_path.read_text())
    root = root or Path(__file__).resolve().parent.parent
    out = spec_path.parent
    clips = out / "clips"
    if clips.exists():
        shutil.rmtree(clips)
    clips.mkdir()
    rng = np.random.default_rng(spec.get("seed", 0))
    key, trials = {"test": spec["id"], "trials": {}}, []
    for t in spec["trials"]:
        sides, audio = {}, {}
        for label in ("a", "b"):
            audio[label] = render_clip(t[label], spec.get("clip_seconds", 30), spec.get("loudness_lufs", -23), root)
        # Peak limiting can leave a transient-rich clip quieter than the target; match the
        # pair to the quieter one (gain only, so no further limiting) - louder must never win.
        levels = {k: dsp.integrated_lufs(v[0], v[1]) for k, v in audio.items()}
        floor = min(levels.values())
        for label in ("a", "b"):
            x, sr, meta = audio[label]
            x = x * 10 ** ((floor - levels[label]) / 20)
            meta = {**meta, "lufs": round(floor, 2)}
            token = hashlib.sha256(f"{spec['id']}/{t['id']}/{label}/{rng.random()}".encode()).hexdigest()[:10]
            if spec.get("clip_format") == "flac":
                name = f"{token}.flac"
                sf.write(clips / name, x, sr, subtype="PCM_24", format="FLAC")
            else:
                name = f"{token}.mp3"
                wav = clips / f"{token}.wav"
                sf.write(wav, x, sr, subtype="PCM_16")
                _mp3(wav, clips / name)
                wav.unlink()
            sides[label] = {"file": f"clips/{name}", **meta, "label": t[label].get("label", label)}
        order = ["a", "b"] if rng.random() < 0.5 else ["b", "a"]
        key["trials"][t["id"]] = {"clip1": order[0], "clip2": order[1], "kind": t.get("kind", "prefer"), **{k: sides[k] for k in ("a", "b")}}
        trials.append({"id": t["id"], "kind": t.get("kind", "prefer"), "question": t["question"],
                       "context": t.get("context", ""), "headphones": t.get("headphones", False),
                       "rate": t.get("rate", []),
                       "clips": [sides[order[0]]["file"], sides[order[1]]["file"]]})
    (out / "key.json").write_text(json.dumps(key, indent=2))
    credits = [f"{s['attribution']} — {s['source_url']}" for k in key["trials"].values() for s in (k["a"], k["b"])
               if s["kind"] == "reference" and s.get("attribution")]
    # renders are built from catalogue recordings too: CC-BY requires crediting those as well
    lib = {a["id"]: a for a in json.loads((root / "assets/catalogue.json").read_text())["assets"]}
    for k in key["trials"].values():
        for s in (k["a"], k["b"]):
            for aid in s.get("assets", []):
                lic = lib.get(aid, {}).get("licence", {})
                if lic.get("attribution"):
                    credits.append(f"{lic['attribution']} — {lic.get('source_url', '')}")
    credit_line = ("Field recordings used in this test: " + "; ".join(sorted({c.split(' — ')[0] for c in credits}))
                   + " (Freesound, CC BY / CC0).") if credits else ""
    page = PAGE.replace("__TEST__", json.dumps({"id": spec["id"], "title": spec["title"], "intro": spec.get("intro", ""),
                                                  "dimensions": DIMENSIONS, "trials": trials, "credits": credit_line}))
    (out / "index.html").write_text(page)
    (out / "CREDITS.txt").write_text("Recordings used in this test, as references or inside renders (Freesound, CC-BY/CC0):\n" + "\n".join(sorted(set(credits))) + "\n")
    return out


# ---------- analysis ----------

def _binom_two_sided(k: int, n: int) -> float:
    if n == 0:
        return 1.0
    p = [math.comb(n, i) * 0.5 ** n for i in range(n + 1)]
    return min(1.0, sum(v for v in p if v <= p[k] + 1e-12))


def analyse(test_dir: str | Path) -> dict:
    test_dir = Path(test_dir)
    key = json.loads((test_dir / "key.json").read_text())
    results = [json.loads(p.read_text()) for p in sorted((test_dir / "results").glob("*.json"))]
    out = {"test": key.get("test") or key.get("id") or test_dir.name, "listeners": len(results), "trials": {}}
    for tid, k in key["trials"].items():
        clip_to_side = {"clip1": k["clip1"], "clip2": k["clip2"]}
        choices, ratings = [], {"a": {}, "b": {}}
        for r in results:
            ans = r["answers"].get(tid)
            if not ans:
                continue
            if ans.get("choice") in clip_to_side:
                choices.append(clip_to_side[ans["choice"]])
            elif ans.get("choice") == "unsure":
                choices.append("unsure")
            for clip, dims in (ans.get("ratings") or {}).items():
                for d, v in dims.items():
                    ratings[clip_to_side[clip]].setdefault(d, []).append(v)
        decided = [c for c in choices if c != "unsure"]
        a_n = decided.count("a")
        t = {"a": k["a"]["label"], "b": k["b"]["label"], "responses": len(choices), "unsure": choices.count("unsure"),
             "chose_a": a_n, "chose_b": len(decided) - a_n,
             "p_value": round(_binom_two_sided(a_n, len(decided)), 4) if decided else None,
             "mean_ratings": {s: {d: round(float(np.mean(v)), 2) for d, v in dims.items()} for s, dims in ratings.items()}}
        real = [s for s in ("a", "b") if k[s].get("kind") == "reference" or "reference" in k[s]]
        if real:
            hits = decided.count(real[0])
            t["identification_rate"] = round(hits / len(decided), 3) if decided else None
            t["interpretation"] = ("listeners could not reliably tell the render from the real recording"
                                   if decided and t["p_value"] > 0.05 else "listeners told them apart" if decided else "no data")
        out["trials"][tid] = t
    return out


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Listening test</title>
<style>
/* VOICE quiet, careful, like a lab listening booth. IDEA a printed answer sheet. PICTURE the players themselves.
   COLOUR moss green on paper / night. TYPE serif title, system sans body. LAYOUT one calm column. */
:root{color-scheme:light dark;--bg:light-dark(#f6f4ef,#141816);--ink:light-dark(#1d2321,#e8ece9);--muted:light-dark(#5d6763,#9aa5a0);
--line:light-dark(#d9d5cc,#2c3430);--accent:light-dark(#2f6b4f,#7cc4a0);--card:light-dark(#fffdf8,#1b201d)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
button:focus-visible,label:focus-within,textarea:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.credits{color:var(--muted);font-size:.8rem;margin-top:24px}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:680px;margin:0 auto;padding:28px 18px 80px}
h1{font:600 1.6rem/1.2 ui-serif,Georgia,serif;margin:0 0 8px}p.lede{color:var(--muted);margin:0 0 24px}
.trial{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px;margin:0 0 18px}
.n{font-size:.8rem;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
h2{font-size:1.1rem;margin:4px 0 6px}.ctx{color:var(--muted);margin:0 0 12px;font-size:.95rem}
.hp{display:inline-block;font-size:.75rem;border:1px solid var(--accent);color:var(--accent);border-radius:99px;padding:1px 8px;margin-bottom:8px}
.clips{display:grid;gap:10px;margin:8px 0 14px}.clip{border:1px solid var(--line);border-radius:10px;padding:10px}
.clip b{display:block;margin-bottom:6px}audio{width:100%}
.choice{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 10px}
.choice label{flex:1 1 120px;border:1px solid var(--line);border-radius:10px;padding:10px;text-align:center;cursor:pointer}
.choice input{position:absolute;opacity:0}.choice input:checked+span{color:var(--accent);font-weight:600}
.choice label:has(input:checked){border-color:var(--accent);background:color-mix(in srgb,var(--accent) 10%,transparent)}
.rate{margin:6px 0}.rate .lbl{font-size:.9rem;color:var(--muted)}.rate .row{display:flex;gap:6px;margin-top:4px}
.rate .row label{flex:1;text-align:center;border:1px solid var(--line);border-radius:8px;padding:6px 0;cursor:pointer;font-size:.9rem}
.rate .row input{position:absolute;opacity:0}.rate .row label:has(input:checked){border-color:var(--accent);color:var(--accent);font-weight:600}
textarea{width:100%;min-height:60px;border:1px solid var(--line);border-radius:10px;padding:8px;background:transparent;color:inherit;font:inherit}
button{background:var(--accent);color:var(--bg);border:0;border-radius:10px;padding:12px 18px;font:600 1rem system-ui;cursor:pointer}
#out{width:100%;min-height:120px;margin-top:12px;font:12px ui-monospace,monospace}
.done{color:var(--muted);font-size:.9rem;margin-top:8px}
</style></head><body><main>
<h1 id="title"></h1><p class="lede" id="intro"></p><div id="trials"></div>
<section class="trial"><h2>Finish</h2><p class="ctx">Your name or initials (optional), then copy the results and paste them back in the chat.</p>
<input id="who" placeholder="Name / initials" style="width:100%;padding:10px;border:1px solid var(--line);border-radius:10px;background:transparent;color:inherit;font:inherit;margin-bottom:10px">
<button id="copy">Copy results</button><div class="done" id="status"></div><textarea id="out" readonly></textarea></section>
<p class="credits" id="credits"></p>
</main>
<script>
const TEST=__TEST__;
const KEY="abtest:"+TEST.id;
let saved={};try{saved=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}
const answers=saved.answers||{};
function persist(){try{localStorage.setItem(KEY,JSON.stringify({answers}))}catch(e){}}
document.getElementById("title").textContent=TEST.title;
document.getElementById("intro").textContent=TEST.intro;
document.getElementById("credits").textContent=TEST.credits||"";
const root=document.getElementById("trials");
TEST.trials.forEach((t,i)=>{
  const a=answers[t.id]=answers[t.id]||{};
  const el=document.createElement("section");el.className="trial";
  const opts=t.kind==="identify"?[["clip1","Clip 1"],["clip2","Clip 2"],["unsure","Can't tell"]]:[["clip1","Clip 1"],["clip2","Clip 2"],["unsure","No preference"]];
  el.innerHTML=`<div class="n">Trial ${i+1} of ${TEST.trials.length}</div>${t.headphones?'<span class="hp">Headphones</span>':''}
  <h2></h2><p class="ctx"></p><div class="clips">${t.clips.map((c,j)=>`<div class="clip"><b>Clip ${j+1}</b><audio controls preload="none" src="${c}"></audio>
  ${t.rate.map(d=>`<div class="rate"><div class="lbl">${TEST.dimensions[d]||d}</div><div class="row">${[1,2,3,4,5].map(v=>`<label><input type="radio" name="${t.id}-c${j+1}-${d}" data-clip="clip${j+1}" data-dim="${d}" value="${v}">${v}</label>`).join("")}</div></div>`).join("")}</div>`).join("")}</div>
  <div class="choice">${opts.map(([v,l])=>`<label><input type="radio" name="${t.id}-choice" data-choice="1" value="${v}"><span>${l}</span></label>`).join("")}</div>
  <textarea placeholder="Anything you noticed? (optional)"></textarea>`;
  el.querySelector("h2").textContent=t.question;el.querySelector(".ctx").textContent=t.context;
  el.querySelectorAll('input[type=radio]').forEach(inp=>{
    if(inp.dataset.choice){if(a.choice===inp.value)inp.checked=true;inp.onchange=()=>{a.choice=inp.value;persist()};return}
    const clip=inp.dataset.clip,dim=inp.dataset.dim;
    if(a.ratings&&a.ratings[clip]&&a.ratings[clip][dim]==inp.value)inp.checked=true;
    inp.onchange=()=>{a.ratings=a.ratings||{};a.ratings[clip]=a.ratings[clip]||{};a.ratings[clip][dim]=+inp.value;persist()};
  });
  const ta=el.querySelector("textarea");ta.value=a.comment||"";ta.oninput=()=>{a.comment=ta.value;persist()};
  root.appendChild(el);
});
document.getElementById("copy").onclick=async()=>{
  const res=JSON.stringify({test:TEST.id,listener:document.getElementById("who").value||"anonymous",answers});
  const out=document.getElementById("out");out.value=res;
  const missing=TEST.trials.filter(t=>!answers[t.id]||!answers[t.id].choice).length;
  try{await navigator.clipboard.writeText(res);document.getElementById("status").textContent=(missing?missing+" trial(s) unanswered. ":"")+"Copied. Paste it in the chat."}
  catch(e){out.select();document.getElementById("status").textContent="Select the text below and copy it."}
};
</script></body></html>
"""
