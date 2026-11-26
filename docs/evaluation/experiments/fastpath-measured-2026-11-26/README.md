# EXP-2026-11-024 run outputs (Era 2 Step 10, Phase H), 2026-11-26

- `measured/`: the fresh rewording set's measured half (390), opened once for this experiment.
  `variants/`, `dev/`, `card/`: the regression sets of EXP-2026-11-023.
- `scored_fast0.json`, `scored_fast_all.json`, `scored_fast_strict.json` in each: Part 1's three
  no-model configurations. `measured/scored_fast_all_check.json`: the repeat run.
- `metrics_part1.json`, `pair_*.json`: `scripts/era2_step10.py score` and `pair`.
- `decider_d3_measured.json`: Part 2 (`scripts/era2_step10_decider.py`).
- `proof_variants/`, `proof_fresh/` and `measured/scored_T-*.json`: Part 3, the model path.
- `logs/`: the run scripts and their logs. `TREE` is the commit the runs started from; `RELOADED`
  is when the stores were reloaded.
