# ISSUES — EXP-2026-12-005

## 2026-12-07 — two over-cap sittings are above the 3% model-less bar and were not re-taken
**Impact:** `form-rows_labelled`, repeats 3 and 4: 2 and 3 of 43 rows ended in `error` (4.7% and 7.0%). On 43 questions one row is 2.3%, so the bar is crossed by two rows. The form's figures (complete lists 1.4, recall 0.2923) include these sittings.
**Cause:** each row is "the model's reply was cut off at the token cap": with labelled rows in the prompt and thinking at high the model wrote past 16,384 tokens.
**Resolution:** not re-taken; reported. The form is an ablation and its reading (row forms do not give complete lists) does not depend on five rows.
**Paper implication:** none; if the row forms are quoted for this model, say so.

## 2026-12-07 — the comparison with EXP-2026-12-004 is not like for like
**Impact:** Qwen 3.8 27B ran with thinking off at 32 workers on a shared relay; Qwen 4.0 35B ran with thinking at high at 64 workers, alone. Only the thinking-off dev arm separates model from thinking.
**Cause:** the operator's settings for the new model.
**Resolution:** stated in PROTOCOL.md and RESULTS.md § 5; the thinking-off arm was added.
**Paper implication:** do not quote a model-against-model difference from the thinking-high arms.

## 2026-12-07 — the protocol was written after the sittings were queued
**Impact:** none on the figures; no bound was set and none is claimed.
**Cause:** an exploratory model check asked for and run the same evening.
**Resolution:** stated at the top of PROTOCOL.md.
**Paper implication:** a model check, not a measurement.

## 2026-12-07 — the model's identity rests on the operator's word
**Impact:** the server's envelope answers "default-model". The end-of-turn id (248046) is shared with Qwen 3.8 27B; the registry's prompt fingerprint (default thinking level high) separates the two and was checked in every sitting.
**Cause:** the relay does not name the weights.
**Resolution:** recorded in `utils/llm/models.yaml`.
**Paper implication:** name the model as the operator does and give the date served.

## 2026-12-07 — seeds
**Impact:** no seed is set; the server samples at its defaults. Repeats show the spread.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote ranges over the repeats.
