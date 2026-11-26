# PROTOCOL — EXP-2026-11-024 Era 2 Step 10 Phase H: the routed fast path on questions nothing was fitted to

Written 2026-11-26, before the measured half of the fresh rewording set was opened and before any
run of this experiment. The only figures seen are the tuning-side ones quoted below.

## Question

With no language model called anywhere, does the routed fast path (the entity ladder, the relation
choice, the kind check and the router, `docs/era-2-expansion/grounding-and-routing.md`) answer more
questions correctly than today's fast path (F0) without answering more of them wrongly, on a
question set that no rule or threshold was fitted to?

Part 3 asks a second question: does putting the ladder behind the model path's entity look-up harm
the model path?

## What was looked at before writing

Tuning side only (`docs/evaluation/experiments/fastpath-step10-2026-11-26`):

| Set | Measure | F0 | Default (`fast_all`) | Strict (`fast_strict`) |
|---|---|---|---|---|
| Fresh tuning half (390) | right | 122 | 245 | 249 |
| | fast answers right / fast answers | — | 195 / 233 (0.837) | 194 / 223 (0.870) |
| | confidently wrong | 24 | 4 | 0 |
| | negative controls answered (of 30) | 4 | 4 | 0 |
| Reworded bank (699) | exact; controls lost | 276 | 276; 0 | 248; 28 |
| | confidently wrong | 46 | 25 | 25 |
| Dev (284) | exact; controls lost | 66 | 75; 0 | 75; 0 |
| Step 6 tuning items (433) | exact; controls lost | 72 | 187; 0 | 186; 1 |

The measured half (`docs/evaluation/banks/reword-2026-11-25-measured`) is sealed. It is opened once,
by `scripts/era2_step10.py build --measured`, after this protocol is committed.

## Configurations

All three set `variant_harness.BASE_ENV` (every `*_LLM_ENABLED` false) and call no model. Model
calls are counted at a listener the model URL points to; the count must be 0.

- **F0:** the `fast0` posture of EXP-2026-11-023 (the shipped deterministic switches, no model).
- **Default:** `fast_all`. F0 plus `ARIADNE_GROUND_LADDER`, `ARIADNE_LINK_BY_MEANING`,
  `ARIADNE_READING_CHECK` and `ARIADNE_FAST_ROUTER`. No answer of today's rules is withheld for a
  found entity (amendment 9).
- **Strict:** `fast_strict`. Default plus `ARIADNE_FAST_STRICT`: an answer of today's rules that
  fails the kind check, or is the entity alone for a question about its links, is withheld.

No fitted value is changed after the measured half is opened. § 7 of the rules document holds them.

## Data

| Set | n | Gold | Role |
|---|---|---|---|
| Fresh measured half | 390 (60 base questions × 6 wordings, 30 negative controls) | computed from the graphs when the set was built | the judgment |
| Reworded bank | 699 | EXP-2026-11-023's reference capture | regression (already run on this tree; re-run here) |
| Dev | 284 | the authored-plan answers | regression |
| Step 6 tuning items | 433, of which 49 exit items | `card_gen.gold_ids` | regression; the exit items for decline and ask |

## Metrics

- **right (fresh sets):** the entity ids returned beyond the question's own entity equal the gold
  ids. An ATT&CK taxonomy entry's storage id and the ATT&CK id the pipeline reports for it are one
  id. For a "what is X" question: the entity itself is returned and the answer is not an
  abstention (its dossier may list neighbours). For a negative control: nothing beyond the
  entity is returned.
- **exact (reworded bank, dev, Step 6):** as EXP-2026-11-023.
- **fast answer:** a row whose route is `answer_now`. **Fast accuracy:** right fast answers over
  fast answers, on the answerable questions and the negative controls together, with a Wilson 95%
  interval.
- **confidently wrong, abstained, negative answered:** as EXP-2026-11-023.
- **control lost:** exact under F0 and not exact under the treatment, question by question.
- **route shares per wording:** answered fast, declined or asked.
- **latency:** per-question wall time, p50 and p95, 8 workers. Reported, not compared.

## Hypotheses (predictions)

- **H1 — more right answers.** On the measured half Default is right on 0.53 to 0.72 of the 390
  (tuning: 0.628) and F0 on 0.24 to 0.38 (tuning: 0.313). The paired difference is above 0.
- **H2 — the accuracy gate fails.** Fast accuracy on the measured half is between 0.76 and 0.90 for
  Default and between 0.80 and 0.93 for Strict. Neither reaches 0.98.
- **H3 — confidently wrong does not rise.** On every set, Default's count is at or below F0's.
- **H4 — no control lost under Default.** 0 on the reworded bank, dev and Step 6's items (already
  measured on this tree; this is a reproduction). Strict loses 28, 0 and 1.
- **H5 — negative controls.** On the measured half Strict answers 0 of 30. Default answers as many
  as F0 does (the wrong-kind controls today's rules answer), and no more.
- **H6 — paraphrases are not answered fast.** On the paraphrased-name and description-only wordings
  Default answers fast on at most 0.05 of the questions.
- **H7 — every answer from the relation choice is right.** Of the fast answers that came from the
  chosen option (`by = link`), at least 0.98 are right.
- **H8 — the run repeats.** Default run twice on the measured half gives identical rows.

## Gates (from the Step 10 plan, § 6; fixed here)

| Gate | Bar | On fail |
|---|---|---|
| Fast-path accuracy | measured half: ≥ 0.98 of fast answers right, lower end of the 95% interval ≥ 0.95 | the router switch stays off |
| Confidently wrong does not rise | every set: treatment ≤ F0 | the switch that caused it stays off |
| Nothing answered today is lost | 0 controls lost | fix; not a trade |
| Negative controls | 0 answered | fix |
| Model calls | 0 | fix |

## Procedure

```bash
uv run pytest -q                                   # full suite first
uv run main.py --dataset attack --graph neo4j && uv run main.py --dataset capec --graph gremlin
# no test run from here on
D=docs/evaluation/experiments/fastpath-measured-2026-11-26
uv run python scripts/era2_step10.py build --out $D --measured     # opens the measured half, once
for cfg in fast0 fast_all fast_strict; do for s in measured variants dev card; do
  uv run python scripts/variant_harness.py compare --out $D/$s --rewrite $cfg --name scored_$cfg.json
done; done
uv run python scripts/variant_harness.py compare --out $D/measured --rewrite fast_all --name scored_fast_all_check.json
uv run python scripts/era2_step10.py score --out $D --configs fast0,fast_all,fast_strict --sets measured,variants,dev,card --name metrics_part1.json
uv run python scripts/era2_step10.py pair --out $D --a fast0 --b fast_all --sets measured,variants,dev,card
uv run python scripts/era2_step10.py pair --out $D --a fast0 --b fast_strict --sets measured,variants,dev,card
```

## Part 2 — the decision model's second opinion

pplx-decider on `:7500` was not listening when this was written. The fallback, d3-lite on `:5107`,
is used alone (one decision model at a time). For every measured-half question whose status is
`candidates`, d3-lite is shown the candidates and "none of these" in two option orders, averaged
(rule L10). Reported: how often the gold entity is first in the hint with and without it. It changes
no answer, so no gate applies. Kept only if the paired difference is above 0 with its interval.

## Part 3 — the model path

Run only if Part 1's model-call and determinism checks pass. Three setups: `T-lazy` (Qwen 3.8 27B,
brief), `T-full` (Qwen, full), `T-lazy-G` (Gemma 4 31B, brief). Each model is identified by token id
before its sitting (Qwen 248046, Gemma 106) and every sitting waits for the relay.

- **Treatment:** `--lookups ladder`, which turns on `ARIADNE_GROUND_LADDER` so `resolve_entity`
  answers by the ladder in phrase scope. Nothing else changes: same prompt, same tool list.
- **Small proof first:** the 120 gold questions of the reworded bank plus the fresh tuning half's
  name, paraphrased and described wordings (180), on all three setups, off against on. A control
  lost to the changed look-up is fixed before any sitting, at most three rounds.
- **Sittings,** on the measured half (390), one setup at a time: off-A, off-B, then on.
- **Stop rule:** on any setup, if confidently wrong rises by more than 5 or right answers fall by
  more than 10 against the lower off run, stop and report.
- **Model-less answers** are counted per run (`scripts/era2_modelless.py`); a run with more than 12
  is re-taken once the relay is steady.

**Gate (model path not harmed):** per setup, right(on) ≥ min(right(off-A), right(off-B)) minus
|right(off-A) − right(off-B)|, and confidently wrong(on) ≤ max of the two off runs.

**Prediction H9:** on each setup the gate holds, and on the paraphrased-name and description-only
wordings `on` has no more confidently wrong answers than the lower off run plus 2.

## What would falsify this

Each hypothesis fails on its stated bound. H2 is a prediction that a gate fails; if it holds, the
router switch stays off by the plan's own rule and the ladder and link switches are judged on H1,
H3, H4 and H7.
