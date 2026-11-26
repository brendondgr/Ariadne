# Era 2 Step 10, Phases D to G: tuning-side runs (2026-11-26)

Runs on the tuning data and the controls while the entity ladder, the relation choice, the reading
checks and the router were built. The measured half of the fresh set is not here and was not opened.

- `variants/`, `dev/`, `card/`: the three sets of EXP-2026-11-023 (copied with its reference capture).
- `fresh/`: the fresh rewording set's tuning half (390), built by `scripts/era2_step10.py build`.
- `scored_<posture>.json` in each: one `scripts/variant_harness.py compare --rewrite <posture>` run.
  Postures: `off`, `fast0` (both must equal EXP-2026-11-023's), `fast_ladder`, `fast_link`, `fast_all`.
- `ground.json`: the ladder alone, per wording and scope. `none_rule.json`: the "none" rule's fit.
  `rerank.json`: the shipped reranker as an orderer. `link_fit.json`: the relation choice alone.
  `checks.json`: the reading checks on the planted wrong readings.
- `pair_*.json`: question-by-question differences between two postures.
- `logs/model_calls.log`: connections to the model URL during the runs (a counting listener). Empty.

`TREE` is the commit the first runs started from; the code under test was the working tree of each
phase, committed at the phase's end.
