# RESULTS — EXP-2026-11-023 Era 2 Step 10 Phase A: what the rules-only path answers today, and where it loses the rest

## 1. Headline

**The baseline is the known one, and the fast path's own starting point is now measured.** Arm R
reproduces EXP-2026-11-018 exactly (0.3917, 0.3667, 0.1782, 0, 0). F0, the shipped deterministic
switches with no model, answers 0.3465 of exact-name questions and is otherwise equal to R.

**With an identifier written, almost every loss is a link loss:** 69 of 73 lost "id + synonym"
questions and 74 of 76 restructured ones found their entity and then chose no relation or the
wrong one. Six of nine predictions held. `find_schema` over the whole question is much weaker
than predicted (the right relation in the top 3 for 0.26 of restructured questions).

## 2. Results table

From `data/metrics.json` and the run's `metrics.json` (`scripts/era2_fastpath_inventory.py
label`). One deterministic run per configuration (`n_runs: 1`); the reference capture and the F0
run were each taken twice and were identical. No model was called: 0 connections at the listener.

**Reworded bank, `records_exact`, and where the rest was lost (F0).**

| Wording | n | R | F0 | Shipped, with the rewrite model (Sept.) | F0 losses: entity not found (L1/L6) | wrong entity (L2) | no link (L3) | wrong link (L4) | not exact (L5) |
|---|---|---|---|---|---|---|---|---|---|
| T1 id + synonym | 120 | 0.3917 | 0.3917 | 0.3917 | 4 | 0 | 36 | 33 | 0 |
| T2 id + restructured | 120 | 0.3667 | 0.3667 | 0.3667 | 2 | 0 | 40 | 34 | 0 |
| T3 exact name | 101 | 0.1782 | 0.3465 | 0.3762 | 5 | 6 | 14 | 34 | 7 |
| T4 paraphrased name | 104 | 0 | 0 | 0 | 91 | 12 | 0 | 0 | 1 |
| T5 description only | 104 | 0 | 0 | 0 | 94 | 9 | 0 | 1 | 0 |
| T6 negative control | 30 | 27 refused, 3 answered | 30 refused | — | | | | | |

Confidently wrong on T0–T5: R 51, F0 46.

**Dev (284), against the authored-plan answers.**

| | exact | abstained | confidently wrong | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|---|---|
| R | 65 (0.2289) | 84 | 4 | 45 | 18 | 52 | 70 | 34 |
| F0 | 66 (0.2324) | 93 | 0 | 54 | 12 | 51 | 68 | 33 |

Of the 77 questions the rules planner lost in EXP-2026-11-009, F0 answers 13 exactly here; the
rest split L1 33, L4 12, L3 10, L2 5, L5 4.

**Step 6 tuning banks (F0).**

| Wording | n | exact | L1/L6 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|---|
| grounding: identifier | 69 | 10 | 14 | 0 | 30 | 13 | 2 |
| grounding: name | 69 | 11 | 2 | 0 | 18 | 34 | 4 |
| grounding: reworded name | 69 | 0 | 59 | 9 | 1 | 0 | 0 |
| grounding: description | 61 | 0 | 49 | 11 | 1 | 0 | 0 |
| relation choice: paraphrased schema | 69 | 14 | 17 | 1 | 18 | 17 | 2 |
| relation choice: synonym relation | 47 | 5 | 2 | 0 | 25 | 14 | 1 |

Exit items (49): 32 refused, 17 answered. Of the 11 ambiguous ones, 8 were answered.

**The look-ups on their own.**

| Measure | Result |
|---|---|
| Name index, gold entity in the top 10, whole question | T3 101/101; T4 75/104 (0.7212); T5 93/104 (0.8942) |
| Name index, top 8, Step 6 reworded names and descriptions | 106/130 (0.8154) |
| Accept rule on the whole question, T4 + T5 | 77 accepted and right, 40 accepted and wrong (0.658 precision) |
| `find_schema`, gold relation in the top 3, whole question | T1 25/39 (0.641); T2 10/39 (0.2564); Step 6 synonym relation 33/47; paraphrased schema 59/69 |
| `resolve_entity` on the entity phrase alone, reported `found` by a ranked match | 46 right, 6 wrong (0.8846) |
| `resolve_entity`, an exact name found inside a paraphrase or description | 17, all 17 the wrong entity |
| Aliases (ATT&CK) | 272 nodes, 695 distinct aliases; 10 shared by two nodes, 7 equal to another node's name, 468 one word. CAPEC: none |

Latency, 8 workers: p50 0.5–0.9 s and p95 1.2–5.7 s per question, both configurations.

**Predictions.**

| | Prediction | Outcome | Held |
|---|---|---|---|
| H1 | R reproduces EXP-2026-11-018 | identical on T1–T6 | yes |
| H2 | F0 = R on T1, T2 | identical rates and labels | yes |
| H3 | F0 T3 in (0.1782, 0.3762] | 0.3465 | yes |
| H4 | F0 T4/T5 exact 0, abstains ≥ 0.80 | 0; 0.875 and 0.913 | yes |
| H5 | ≥ 0.80 of T1/T2 losses are link losses | 69/73 and 74/76 (Amendment 1) | yes |
| H6 | ≥ half of F0's T3 losses have the entity found | 55 of 66 | yes |
| H7 | recall at 10 ≥ 0.65 (T4), ≥ 0.85 (T5); Step 6 at 8 in 0.65–0.80 | 0.7212, 0.8942; 0.8154 | no (Step 6 above the range) |
| H8 | `find_schema` top 3 ≥ 0.70 on T1 and T2 | 0.641, 0.2564 | no |
| H9 | ranked `found` right < 0.80 | 0.8846 | no |

**Validation (Step 10 plan, Phase A).**

| Check | Bar | Result | Pass |
|---|---|---|---|
| R reproduces EXP-2026-11-018's row | equal | equal | yes |
| One loss label per non-exact question | 100% | 100%, 0 errors in 2,832 rows | yes |
| Hand read of 40 | ≥ 36 | 36 (2 of the known mislabel in ISSUES; 2 judgment calls on extra relations) | yes |
| Captures taken twice | identical | reference byte-identical; F0 identical apart from timing | yes |
| Model calls | 0 | 0 connections | yes |
| Sealed banks opened | 0 | 0 (allowlist, tested) | yes |

## 3. Figures

None.

## 4. Interpretation

- **Link choice is the first thing to build.** With an identifier written, the entity is found
  and the link is not: 143 of 149 losses on T1 and T2. On exact names, 48 of 66. On Step 6's
  identifier and name wordings, 95 of 101 losses with the entity found are link losses.
- **Searching the catalog with the whole question is not enough.** The right relation is in
  `find_schema`'s top 3 for 0.64 of synonym questions and 0.26 of restructured ones. Phase E
  cannot simply hand the question to that search; it has to search with the part of the question
  that names the link, or use the entity's kind to narrow the options first.
- **Paraphrased names stay out of the fast path.** Nothing is answered, the right entity is in the
  top 10 for 0.72 to 0.89, and accepting the top match on the whole question is right 0.66 of the
  time, as in August.
- **The look-up's accept is better than the rules path's on a clean phrase, and has one sharp
  defect.** Given only the entity phrase, a ranked `found` is right 46 of 52 times. But an exact
  name found inside a longer phrase was wrong 17 of 17 times: the look-up does not apply the
  written-as-a-name rule the builders use.
- **F0 is safer than R, not just better on names.** Confidently wrong falls 51 → 46 on the
  reworded bank and 4 → 0 on dev, and no negative control is answered.
- No claim in `../../CLAIMS.md` moves.

## 5. Threats to validity

- **Labels on the reworded bank lean on the reference's own queries** (Amendment 1) for 81 of
  120 cases. A variant that reaches the right answer through other relations is exact and never
  labelled, but a variant that names an extra relation is labelled a wrong link.
- **L1 on identifier wordings is an upper bound** (ISSUES): 15–16 questions per configuration
  named the right relation and returned no rows.
- **Dev exactness is strict.** It compares id sets with the authored-plan answer, so a correct
  answer with an extra intermediate node is not exact. 11 of the 33–34 L5 questions are supersets
  of the gold.
- **The look-up measurement uses the gold phrase,** not a phrase a model chose. It bounds what
  the look-up can do with a clean input; it is not the rate the model path sees.
- **The reworded bank is exposed.** Every figure here is a baseline, not a held-out result.

## 6. What surprised us

- `find_schema` on restructured questions: 0.26 in the top 3. The model path does better because
  the model picks the words to search with.
- The look-up accepted a ranked match more accurately (0.88) than the 68% the rules path
  measured, because it sees the phrase and not the whole question.
- All 17 exact names found inside a longer phrase were wrong.
- 8 of 11 ambiguous exit questions are answered by the rules path without saying so.

## 7. Follow-ups

- For Phase D: the look-up's exact-name step should use the written-as-a-name rule; the ranked
  accept is worth keeping as a strong candidate signal, not as `found`.
- For Phase E: search for the link with the question minus the entity, restricted to the links
  the entity's kind allows.
- For Phase G: an ambiguity rule, since the rules path answers most ambiguous questions.
- The harness should record the bound anchor when the rewrite stage is off, to remove the L1
  mislabel.

## 8. Reproduction

```bash
uv run pytest -q
uv run main.py --dataset attack --graph neo4j && uv run main.py --dataset capec --graph gremlin
D=docs/evaluation/experiments/fastpath-baseline-2026-11-25
uv run python scripts/era2_fastpath_inventory.py build --out $D
uv run python scripts/variant_harness.py capture --out $D/variants --name reference.json
for cfg in off fast0; do for s in variants dev card; do
  uv run python scripts/variant_harness.py compare --out $D/$s --rewrite $cfg --name scored_$cfg.json
done; done
uv run python scripts/era2_fastpath_inventory.py components --out $D
uv run python scripts/era2_fastpath_inventory.py label --out $D
```
