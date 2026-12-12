"""CLI.

  python -m soundscape validate <manifest.json> [...] [--strict] [--json] [--profile aura]
  python -m soundscape timeline <manifest.json> [--duration S]           # planned events as JSON
  python -m soundscape render   <manifest.json> -o out.wav [--duration S] [--report r.json] [--catalogue c.json] [--binaural]
  python -m soundscape plan     <manifest.json> --from 0 --to 3600 [--seed N] [--sample-rate SR] -o plan.json   # every engine decision
  python -m soundscape stream   <manifest.json> -o out.wav --seconds 3600 [--then other.json --at 600 --transition 60] [--state s.json] [--resume s.json]
  python -m soundscape inaturalist fetch <manifest> [--dry-run] [--layer ID --ids OBS,OBS]   # CC0/CC-BY animal calls, no key
  python -m soundscape freesound login                                    # prints `export FREESOUND_OAUTH_TOKEN=...`
  python -m soundscape soundtrack analyse <file> --id ID | compare <render> --id ID [--asset]   # replicate, not copy (ADR-029)
  python -m soundscape music fit <loop.wav> -o <take.wav>                    # a composed loop -> a music layer's take (ADR-028)
  python -m soundscape catalogue fetch [--ids a,b]                         # download catalogued audio (not in git)
  python -m soundscape catalogue add <file> --id ID --tags a,b --licence CC0 [--segments auto] [--species ...]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import os
import sys

from .manifest import validate_file


def _validate(args) -> int:
    failed = False
    results = []
    for path in args.paths:
        rep = validate_file(path, partial=args.partial, profile=args.profile)
        ok = rep.ok(strict=args.strict)
        failed |= not ok
        if args.json:
            results.append({"path": path, "ok": ok, "issues": [vars(i) for i in rep.issues]})
        else:
            print(f"{'PASS' if ok else 'FAIL'} {path} ({len(rep.errors)} errors, {len(rep.warnings)} warnings)")
            for i in rep.issues:
                print(f"  {i}")
    if args.json:
        print(json.dumps(results, indent=2))
    return 1 if failed else 0


def _load_valid(path: str) -> dict:
    rep = validate_file(path)
    if rep.errors:
        for i in rep.errors:
            print(f"  {i}", file=sys.stderr)
        raise SystemExit(f"{path}: manifest invalid; fix errors before rendering")
    with open(path) as f:
        return json.load(f)


def _timeline(args) -> int:
    from .render.timeline import compile_timeline
    print(json.dumps(compile_timeline(_load_valid(args.manifest), args.duration).to_json(), indent=1))
    return 0


def _plan(args) -> int:
    from .render.assets import Catalogue
    from .render.plan import plan
    m = _load_valid(args.manifest)
    cat = Catalogue.load(args.catalogue) if args.catalogue else Catalogue.load()
    out = plan(m, args.from_s, args.to_s, seed=args.seed, sample_rate=args.sample_rate, catalogue=cat)
    text = json.dumps(out, indent=1) + "\n"
    if args.output:
        Path(args.output).write_text(text)
        print(f"wrote {args.output} ({out['manifest_id']} rev {out['revision']}, seed {out['seed']}, "
              f"[{args.from_s:g}, {args.to_s:g}) s, decisions v{out['engine_decisions_version']})")
    else:
        sys.stdout.write(text)
    return 0


def _render(args) -> int:
    from .render.analysis import analyse
    from .render.assets import Catalogue
    from .render.engine import Engine
    m = _load_valid(args.manifest)
    cat = Catalogue.load(args.catalogue) if args.catalogue else Catalogue.load()
    res = Engine(m, cat, binaural=True if args.binaural else None).render(args.duration, keep_stems=True)
    res.write(args.output, m["mix"]["output"]["bit_depth"])
    analysis = analyse(res.audio, res.sample_rate, m, res.timeline, res.stems)
    report = {"render": res.report, "analysis": analysis}
    if args.report:
        with open(args.report, "w") as f:
            json.dump(report, f, indent=1)
    print(f"wrote {args.output} ({res.timeline.duration_s:.0f} s)")
    if res.report["missing_layers"]:
        print(f"  not rendered (no usable source): {', '.join(res.report['missing_layers'])}")
    for c in analysis["checks"]:
        val = f" = {c['value']}" if "value" in c else ""
        print(f"  {c['status'].upper():12} {c['id']}{val}")
    return 1 if any(c["status"] == "fail" for c in analysis["checks"]) and args.strict else 0


def _stream(args) -> int:
    import time
    from .render.assets import Catalogue
    from .render.stream import Player, evaluate, save_state, stream_to_file
    m = _load_valid(args.manifest)
    cat = Catalogue.load(args.catalogue) if args.catalogue else Catalogue.load()
    kw = dict(sample_rate=args.sample_rate, binaural=True if args.binaural else None)
    if args.resume:
        player = Player.resume(m, json.loads(open(args.resume).read()), cat)
    else:
        player = Player(m, cat, **kw)
    if args.then:
        player.transition_to(_load_valid(args.then), at_s=args.at, duration_s=args.transition, catalogue=cat)
    start = time.time()
    summary = stream_to_file(player, args.output, args.seconds,
                             progress=lambda d: print(f"  {d:7.0f} s rendered ({d / max(1e-9, time.time() - start):.1f}x real time)", flush=True)
                             if int(d) % 300 == 0 else None)
    checks = evaluate(player.manifest if not args.then else m, summary)
    report = {"summary": summary, "checks": checks, "state": player.state()}
    if args.report:
        with open(args.report, "w") as f:
            json.dump(report, f, indent=1)
    if args.state:
        save_state(player, args.state)
    rep = summary["repetition"] or {}
    print(f"wrote {args.output}: {summary['duration_s']:.0f} s, {summary['integrated_lufs']} LUFS, "
          f"repetition max {rep.get('max_similarity')} ({len(rep.get('repeats', []))} repeats)")
    for c in checks:
        print(f"  {c['status'].upper():12} {c['id']}" + (f" = {c['value']}" if "value" in c else ""))
    return 0


def _freesound(args) -> int:
    from .freesound import fetch, fetch_ids, key_from_env, login
    if args.action == "login":
        client_id = os.environ.get("FREESOUND_CLIENT_ID")
        if not client_id:
            raise SystemExit("set FREESOUND_CLIENT_ID (the client id of your API credential, https://freesound.org/apiv2/apply)")
        def ask(prompt):   # prompts on stderr: stdout carries only the export line (`login > token.sh`)
            print(prompt, end="", file=sys.stderr, flush=True)
            return input()
        import urllib.error
        try:
            tok = login(client_id, ask=ask, log=lambda s: print(s, file=sys.stderr))
        except urllib.error.HTTPError as e:
            raise SystemExit(f"token exchange failed: HTTP {e.code} {e.read().decode(errors='replace')[:300]}")
        if "access_token" not in tok:
            raise SystemExit(f"token exchange failed: {tok}")
        print(f"# valid {int(tok.get('expires_in', 86400)) // 3600} h; never commit it", file=sys.stderr)
        print(f"export FREESOUND_OAUTH_TOKEN={tok['access_token']}")
        return 0
    if not args.manifest:
        raise SystemExit("freesound fetch needs a manifest")
    kw = {"catalogue_path": args.catalogue} if args.catalogue else {}
    oauth = os.environ.get("FREESOUND_OAUTH_TOKEN")
    if args.ids:
        if not args.layer:
            raise SystemExit("--ids needs --layer")
        added = fetch_ids(_load_valid(args.manifest), args.layer, [int(i) for i in args.ids.split(",")],
                          key_from_env(oauth), oauth=oauth, **kw)
    else:
        added = fetch(_load_valid(args.manifest), key_from_env(), per_layer=args.per_layer,
                      oauth=oauth, dry_run=args.dry_run, **kw)
    print(f"added {len(added)} assets")
    return 0


def _inaturalist(args) -> int:
    from .inaturalist import fetch, fetch_ids
    kw = {"catalogue_path": args.catalogue} if args.catalogue else {}
    if args.ids:
        if not args.layer:
            raise SystemExit("--ids needs --layer")
        added = fetch_ids(_load_valid(args.manifest), args.layer, [int(i) for i in args.ids.split(",")], **kw)
    else:
        added = fetch(_load_valid(args.manifest), per_layer=args.per_layer, dry_run=args.dry_run, **kw)
    print(f"added {len(added)} assets")
    return 0


def _abtest(args) -> int:
    from . import abtest
    if args.action == "build":
        out = abtest.build(args.path)
        print(f"built {out} (open index.html; key.json holds the answers)")
    else:
        print(json.dumps(abtest.analyse(args.path), indent=2))
    return 0


def _benchmark(args) -> int:
    from .benchmark import run
    res = run(update=args.update)
    return 1 if any(res.values()) else 0


def _catalogue(args) -> int:
    from .catalogue import add
    from .render.assets import Catalogue
    path = args.catalogue or None
    if args.action == "fetch":
        from .freesound import fetch_audio
        from .render.assets import DEFAULT_CATALOGUE, REFERENCE_CATALOGUE
        failed = 0
        for cp in [path] if path else [DEFAULT_CATALOGUE, REFERENCE_CATALOGUE]:
            res = fetch_audio(cp, os.environ.get("FREESOUND_API_KEY"), os.environ.get("FREESOUND_OAUTH_TOKEN"),
                              ids=set(args.ids.split(",")) if args.ids else None)
            print(f"{cp}: {len(res['ok'])} already cached, {len(res['fetched'])} fetched, {len(res['failed'])} missing")
            for aid, why in res["failed"]:
                print(f"  MISSING {aid}: {why}")
            failed += len(res["failed"])
        return 1 if failed else 0
    if args.action == "check":
        cat = Catalogue.load(path) if path else Catalogue.load()
        print(f"OK {len(cat.assets)} assets")
        # beds and textures play for minutes: noise problems in them are heard (ab-003: "hum", ab-002: "generator")
        noisy = {a["id"]: set(a.get("quality", {}).get("issues", [])) & BED_ISSUES for a in cat.assets}
        warn = 0
        for mp in sorted(Path("examples").glob("*/manifest.json")):
            m = json.loads(mp.read_text())
            for l in m["layers"]:
                if l.get("timing", {}).get("mode", "continuous") != "continuous" or "wind" in l["id"]:
                    continue   # wind layers are meant to carry wind
                hp = l.get("processing", {}).get("highpass_hz", 0)
                for aid in l.get("source", {}).get("asset_ids", []):
                    flags = noisy.get(aid, set()) - ({"hum", "wind-noise"} if hp >= 150 else set())   # low end filtered out
                    if flags:
                        noisy_here = flags
                        warn += 1
                        print(f"  WARN {mp.parent.name}/{l['id']} uses {aid} ({', '.join(sorted(noisy_here))})")
        # a composed loop must join on its bar line (ADR-028): an error, not a warning
        import soundfile as sf
        from .music import check_layer
        by_id = {a["id"]: a for a in cat.assets}
        bad = 0
        for mp in sorted(Path("examples").glob("*/manifest.json")):
            m = json.loads(mp.read_text())
            for l in m["layers"]:
                for aid in l.get("source", {}).get("asset_ids", []):
                    a = by_id.get(aid)
                    if not a or a.get("origin") != "composed":
                        continue
                    f = cat.base / a["path"]
                    info = sf.info(str(f)) if f.exists() else None
                    for problem in check_layer(l, a, m, info.frames if info else None, info.samplerate if info else None):
                        bad += 1
                        print(f"  FAIL {mp.parent.name}/{l['id']} ({aid}): {problem}")
        return 1 if bad or (warn and args.strict) else 0
    if not (args.file and args.id and args.tags and args.licence):
        raise SystemExit("catalogue add needs FILE --id --tags --licence")
    kw = {"catalogue_path": path} if path else {}
    composition = None
    if args.origin == "composed":
        if not args.project:
            raise SystemExit("a composed asset needs --project (the music project's folder in this repo; ADR-028)")
        import soundfile as sf
        from .render.engine import SEGMENT_XFADE_S
        info = sf.info(args.file)
        composition = {"project": args.project,
                       "loop_seconds": round((info.frames - round(SEGMENT_XFADE_S * info.samplerate)) / info.samplerate, 6)}
        composition.update({k: v for k, v in (("tool", args.tool), ("bars", args.bars), ("bpm", args.bpm)) if v})
    a = add(args.file, args.id, [t.strip() for t in args.tags.split(",")], args.licence, origin=args.origin,
            description=args.description or "", species=args.species, attribution=args.attribution,
            source_url=args.source_url, segments=args.segments, composition=composition, **kw)
    print(json.dumps(a, indent=2))
    if a["quality"]["issues"]:
        print(f"  issues: {', '.join(a['quality']['issues'])}", file=sys.stderr)
    return 0


def _soundtrack(args) -> int:
    from . import soundtrack as T
    base = Path(args.dir) if args.dir else T.HOME
    if args.action == "analyse":
        p = T.analyse(args.file, args.id, out_dir=base / args.id)
        if args.json:
            print(json.dumps({k: v for k, v in p.items() if k != "fingerprints"}, indent=1))
            return 0
        m = p["music"]
        print(f"{args.id}: {p['duration_s']:g} s, {p['integrated_lufs']} LUFS, LRA {p['loudness_range_lu']} LU; "
              f"key {m['key']} {m['mode']} ({m['confidence']}), tempo {m['tempo']['bpm']} BPM (pulse {m['tempo']['strength']})")
        for sec in p["sections"]:
            likely = [k for k, v in sec["hints"].items() if v["likely"]] or ["nothing clear"]
            print(f"  {sec['start_s']:7.1f}-{sec['end_s']:7.1f} s  {sec['lufs_mean']} LUFS  {', '.join(likely)}")
        print(f"profile and spectrogram: {base / args.id}/ (hints are heuristics: check them on spectrogram.png)")
        return 0
    r = T.compare(args.file, T.load_profile(args.id, base), asset=args.asset)
    if args.json:
        print(json.dumps(r, indent=1))
    else:
        print(f"{r['file']} against {r['reference']}: {'; '.join(r['verdict'])}")
        print(f"  audio similarity {r['audio_similarity']['max']} (copy >= {T.AUDIO_COPY}, review >= {T.AUDIO_REVIEW})")
        if "chroma_similarity" in r:
            print(f"  melody/harmony similarity {r['chroma_similarity']['max']} (copy >= {T.CHROMA_COPY}, review >= {T.CHROMA_REVIEW})")
            for f in r["character"]["findings"]:
                print(f"  character: {f}")
    return 2 if any(v.startswith("COPY") for v in r["verdict"]) else 1 if any(v.startswith("REVIEW") for v in r["verdict"]) else 0


def _music(args) -> int:
    from .music import fit
    try:
        r = fit(args.loop, args.output)
    except ValueError as e:
        raise SystemExit(f"music fit: {e}")
    print(f"wrote {args.output}: {r['take_frames']} frames ({r['take_seconds']:g} s) at {r['sample_rate']} Hz = "
          f"loop {r['loop_seconds']:g} s + head; stretched {r['loop_frames_in']} -> {r['loop_frames']} frames "
          f"({r['stretch_ppm']:+.2f} ppm, {r['pitch_cents']:+.4f} cents)")
    return 0


BED_ISSUES = {"hum", "machine-tone", "wind-noise", "traffic", "background-voices", "handling-noise"}


def _prefs(args) -> int:
    from . import preferences as P
    prefs = P.load(args.listener)
    if args.action == "show":
        print(f"{P.path_for(args.listener)}")
        for p in prefs["preferences"]:
            print(f"  [{p['status']}] {p['id']}: {p['rule']['kind']} {p['rule'].get('value', p['rule'].get('tags', p['rule'].get('assets', '')))}"
                  f"  ({len(p['evidence'])} for, {len(p.get('against', []))} against)  \"{p['statement']}\"")
        print(f"  {len(prefs.get('observations', []))} observations waiting")
        return 0
    if args.action == "evidence":
        if args.key:   # loose files: stage them as a test folder (the layout abtest writes)
            import shutil, tempfile
            folder = Path(tempfile.mkdtemp(prefix="prefs-evidence-"))
            (folder / "results").mkdir()
            shutil.copy(args.key, folder / "key.json")
            if args.spec:
                shutil.copy(args.spec, folder / "spec.json")
            if not args.results:
                raise SystemExit("--key needs --results")
            shutil.copy(args.results, folder / "results" / Path(args.results).name)
            files = [Path(args.results).name]
        elif args.target:
            folder = Path(args.target)
            files = [args.results] if args.results else sorted(f.name for f in (folder / "results").glob("*.json"))
        else:
            raise SystemExit("prefs evidence needs a listening-test folder, or --key and --results")
        n = 0
        for f in files:
            n += P.add_observations(prefs, P.decode_results(folder, f))
        P.save(prefs)
        print(f"{n} new observations from {folder.name} -> {P.path_for(args.listener)}")
        for o in prefs["observations"][-n:] if n else []:
            verb = "judged real" if o.get("kind") == "identify" else "preferred"
            print(f"  {o['trial']}: {verb} {o.get('choice', '?')!r}" + (f"  \"{o['comment']}\"" if o.get("comment") else ""))
        return 0
    if args.action == "apply":
        if not args.target:
            raise SystemExit("prefs apply needs a manifest")
        m = json.loads(Path(args.target).read_text())
        new, changes = P.apply(m, prefs, P.load_catalogue())
        for c in changes:
            print(f"  {'APPLIED' if c['applied'] else 'SUGGEST'} [{c['preference']}] {c['change']}")
        if not changes:
            print("  no preference applies")
        if args.output and any(c["applied"] for c in changes):
            Path(args.output).write_text(json.dumps(new, indent=2) + "\n")
            print(f"wrote {args.output} (revision {new['provenance']['revision']}, status {new['status']})")
        return 0
    return 1


def _aura(args) -> int:
    from .aura import Refused, check, export
    if args.action == "check":
        problems = check(json.loads(Path(args.manifest).read_text()), args.draft)
        print("\n".join(f"  {p}" for p in problems) or "ready for AURA")
        return 1 if problems else 0
    try:
        export(Path(args.manifest), Path(args.output) if args.output else None, args.draft,
               args.reference_start, args.reference_seconds)
    except Refused as err:
        print(f"not packaged:{err}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="soundscape")
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="validate composition manifests")
    v.add_argument("paths", nargs="+")
    v.add_argument("--strict", action="store_true", help="treat warnings as failures")
    v.add_argument("--json", action="store_true", help="machine-readable output for agents")
    v.add_argument("--partial", action="store_true", help="in-progress manifest: missing sections allowed, present ones checked")
    v.add_argument("--profile", choices=["aura"], help="also warn about what this player can't play yet")
    v.set_defaults(fn=_validate)

    t = sub.add_parser("timeline", help="compile a manifest to its planned event timeline")
    t.add_argument("manifest")
    t.add_argument("--duration", type=float)
    t.set_defaults(fn=_timeline)

    pl = sub.add_parser("plan", help="export every engine decision for a time range (for ports of the engine)")
    pl.add_argument("manifest")
    pl.add_argument("--from", dest="from_s", type=float, default=0.0, help="window start (s, absolute)")
    pl.add_argument("--to", dest="to_s", type=float, required=True, help="window end (s, exclusive)")
    pl.add_argument("--seed", type=int, help="override the manifest's seed")
    pl.add_argument("--sample-rate", type=int, help="default: the manifest's output rate")
    pl.add_argument("--catalogue")
    pl.add_argument("-o", "--output", help="default: stdout")
    pl.set_defaults(fn=_plan)

    r = sub.add_parser("render", help="render a manifest to WAV and run quality checks")
    r.add_argument("manifest")
    r.add_argument("-o", "--output", required=True)
    r.add_argument("--duration", type=float, help="override length (seconds)")
    r.add_argument("--report", help="write render + analysis report JSON")
    r.add_argument("--catalogue", help="asset catalogue (default assets/catalogue.json)")
    r.add_argument("--strict", action="store_true", help="exit 1 if any quality check fails")
    r.add_argument("--binaural", action="store_true", help="headphone (HRTF) render, overriding mix.output.channels")
    r.set_defaults(fn=_render)

    st = sub.add_parser("stream", help="endless playback: render a long session window by window")
    st.add_argument("manifest")
    st.add_argument("-o", "--output", required=True)
    st.add_argument("--seconds", type=float, default=600)
    st.add_argument("--sample-rate", type=int)
    st.add_argument("--binaural", action="store_true")
    st.add_argument("--then", help="manifest to transition to")
    st.add_argument("--at", type=float, default=300, help="transition start (s)")
    st.add_argument("--transition", type=float, default=60, help="transition length (s)")
    st.add_argument("--report")
    st.add_argument("--state", help="write playback state here when done (for --resume)")
    st.add_argument("--resume", help="continue from a saved state")
    st.add_argument("--catalogue")
    st.set_defaults(fn=_stream)

    fs = sub.add_parser("freesound", help="fill recording gaps from Freesound (needs FREESOUND_API_KEY); "
                                          "login: OAuth sign-in for originals (needs FREESOUND_CLIENT_ID)")
    fs.add_argument("action", choices=["fetch", "login"])
    fs.add_argument("manifest", nargs="?")
    fs.add_argument("--per-layer", type=int, default=3)
    fs.add_argument("--layer", help="with --ids: the layer these sounds are for")
    fs.add_argument("--ids", help="comma-separated Freesound sound ids chosen by a curator")
    fs.add_argument("--dry-run", action="store_true")
    fs.add_argument("--catalogue")
    fs.set_defaults(fn=_freesound)

    na = sub.add_parser("inaturalist", help="fill animal-call gaps from iNaturalist (CC0/CC-BY, research grade; no key)")
    na.add_argument("action", choices=["fetch"])
    na.add_argument("manifest")
    na.add_argument("--per-layer", type=int, default=3)
    na.add_argument("--layer", help="with --ids: the layer these sounds are for")
    na.add_argument("--ids", help="comma-separated iNaturalist observation ids chosen by a curator")
    na.add_argument("--dry-run", action="store_true")
    na.add_argument("--catalogue")
    na.set_defaults(fn=_inaturalist)

    ab = sub.add_parser("abtest", help="blind A/B listening tests: build clips + page, analyse results")
    ab.add_argument("action", choices=["build", "analyse"])
    ab.add_argument("path", help="build: spec.json; analyse: test folder with key.json and results/*.json")
    ab.set_defaults(fn=_abtest)

    bm = sub.add_parser("benchmark", help="audio regression benchmarks against stored baselines")
    bm.add_argument("--update", action="store_true", help="accept current renders as baselines")
    bm.set_defaults(fn=_benchmark)

    pr = sub.add_parser("prefs", help="listener preferences: show, collect evidence from listening tests, apply to a manifest")
    pr.add_argument("action", choices=["show", "evidence", "apply"])
    pr.add_argument("target", nargs="?", help="evidence: listening-test folder; apply: manifest")
    pr.add_argument("--listener", required=True, help="lowercase id, e.g. ben")
    pr.add_argument("--results", help="evidence: one results file (name inside the folder, or a path with --key)")
    pr.add_argument("--key", help="evidence: key.json given as a loose file")
    pr.add_argument("--spec", help="evidence: spec.json given as a loose file (records identify vs prefer)")
    pr.add_argument("-o", "--output", help="apply: write the changed manifest here")
    pr.set_defaults(fn=_prefs)

    so = sub.add_parser("soundtrack", help="a soundtrack to replicate without copying (ADR-029)")
    so.add_argument("action", choices=["analyse", "compare"])
    so.add_argument("file", help="analyse: the soundtrack (local file); compare: a render or a candidate recording")
    so.add_argument("--id", required=True, help="the soundtrack's id (its profile: ~/.soundscape/soundtracks/<id>/)")
    so.add_argument("--asset", action="store_true", help="compare: a candidate recording; only the copy check runs")
    so.add_argument("--dir", help="where profiles live (default ~/.soundscape/soundtracks)")
    so.add_argument("--json", action="store_true")
    so.set_defaults(fn=_soundtrack)

    mu = sub.add_parser("music", help="fit a composed loop for a music layer (ADR-028)")
    mu.add_argument("action", choices=["fit"])
    mu.add_argument("loop", help="one period of the loop, as rendered (e.g. music-production's loop.wav)")
    mu.add_argument("-o", "--output", required=True, help="the take: the loop at a whole multiple of 60 s plus its first 10 s")
    mu.set_defaults(fn=_music)

    au = sub.add_parser("aura", help="package a signed-off piece for the AURA app to import (ADR-032)")
    au.add_argument("action", choices=["export", "check"])
    au.add_argument("manifest")
    au.add_argument("-o", "--output", help="default: dist/<id>.aura.zip")
    au.add_argument("--draft", action="store_true", help="a piece still in review, for development only (AURA never ships it)")
    au.add_argument("--reference-start", type=float, default=1000.0, help="the reference render's start (s)")
    au.add_argument("--reference-seconds", type=float, default=120.0, help="the reference render's length (s)")
    au.set_defaults(fn=_aura)

    c = sub.add_parser("catalogue", help="add recordings to / check the asset catalogue")
    c.add_argument("action", choices=["add", "check", "fetch"],
                   help="fetch: download catalogued audio into the local cache (never committed), checked by sha256")
    c.add_argument("--ids", help="fetch: only these asset ids (comma-separated)")
    c.add_argument("--strict", action="store_true", help="check: fail when a bed uses a recording flagged for hum, wind or traffic")
    c.add_argument("file", nargs="?")
    c.add_argument("--id")
    c.add_argument("--tags", help="comma-separated")
    c.add_argument("--licence", help="CC0 | CC-BY | owned | licensed | commercial-generated")
    c.add_argument("--origin", default="field-recording", choices=["field-recording", "generated", "procedural-bake", "library", "composed"])
    c.add_argument("--project", help="composed: the music project's folder in this repo (compose.py, song.json)")
    c.add_argument("--tool", help="composed: what rendered it, e.g. 'music-production 0.11.0'")
    c.add_argument("--bars", type=int, help="composed: bars in the loop")
    c.add_argument("--bpm", type=float, help="composed: tempo")
    c.add_argument("--description")
    c.add_argument("--species")
    c.add_argument("--attribution")
    c.add_argument("--source-url")
    c.add_argument("--segments", choices=["auto"], help="detect usable events inside the file")
    c.add_argument("--catalogue")
    c.set_defaults(fn=_catalogue)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
