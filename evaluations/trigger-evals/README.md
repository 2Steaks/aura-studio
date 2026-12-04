# Trigger tests

Does each skill load for its own requests and stay quiet for its siblings'? `pool.json` holds 27 realistic requests, each labelled with the skill that should handle it (or `none`). `<skill>.json` is the same pool seen from one skill: its own requests `should_trigger: true`, every other one `false` (siblings make the near-misses).

Run (needs Claude Code signed in; uses the skill-creator skill's scripts):

```bash
SC=<path to skill-creator>
for s in $(ls evaluations/trigger-evals/*.json | grep -v pool); do
  name=$(basename $s .json)
  (cd $SC && python -m scripts.run_eval --eval-set $OLDPWD/$s --skill-path $OLDPWD/skills/$name --runs-per-query 3 --num-workers 6) > evaluations/trigger-evals/results-$name.json
done
```

To improve a description that misfires: `python -m scripts.run_loop --eval-set <file> --skill-path skills/<name> --max-iterations 5` (holds out 40 % of queries; picks by held-out score).

Results: `results-2026-12-04-routing.json`, 27/27 (routing across all 10 skills, 1 run per request).
