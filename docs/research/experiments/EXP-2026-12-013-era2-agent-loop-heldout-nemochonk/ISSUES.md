# ISSUES — EXP-2026-12-013

## 2026-12-26 — the Qwen 4.0 35B arm is 13 days old
**Impact:** NemoChonk Nano (2026-12-26) is compared with EXP-2026-12-009's runs (2026-12-13), not with a back-to-back control.
**Cause:** both models are served as `default-model`, and only NemoChonk Nano was loaded. Stated in PROTOCOL.md.
**Resolution:** not resolved.
**Paper implication:** quote as a difference between two experiments, with the interval.

## 2026-12-26 — replies that run to the length limit
**Impact:** 40 of 2,020 thinking-on rows (7 to 9 a run) have no model answer; 35 are answerable and count as not exact. Every run is under the 5% rule.
**Cause:** the model with thinking on: 38 replies reached 16,384 tokens, 2 repeated themselves on two attempts. None with thinking off.
**Resolution:** counted as they fell; no run re-taken.
**Paper implication:** state the count beside the exact-answer figure.

## 2026-12-26 — thinking off is our construction
**Impact:** the server refuses `none`; the thinking-off arm opens the assistant's turn with an empty closed thinking block.
**Cause:** the server has no off value.
**Resolution:** the method was checked on the live server before the runs and is covered by a unit test.
**Paper implication:** say how thinking was turned off.

## 2026-12-26 — the model's name is the operator's word
**Impact:** the server reports only the alias. The end-of-turn id and prompt fingerprint were recorded at registration, from the same server; they show the model did not change, not what it is called.
**Cause:** the relay serves an alias.
**Resolution:** the operator confirmed the name.
**Paper implication:** confirm the exact release before quoting it.

## 2026-12-26 — the paired test is post hoc
**Impact:** PROTOCOL.md names no test. The question-by-question intervals were added after the means were seen.
**Cause:** the lead over Qwen 4.0 35B was small and against the prediction.
**Resolution:** labelled as post hoc in RESULTS.md and the manifest.
**Paper implication:** descriptive only.

## 2026-12-26 — a small proof run is not counted
**Impact:** none. Twenty questions an arm were run before the queue; the files are not in the record.
**Cause:** prove small before a long run.
**Resolution:** stated in PROTOCOL.md.
**Paper implication:** none.

## 2026-12-26 — seeds
**Impact:** no seed is set; the server samples at its defaults.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote per-run values.

## 2026-12-26 — "no model flags an ambiguous question" is a property of the test
**Impact:** RESULTS.md section 4 calls the 0 of 11 ambiguous questions flagged "the loop's gap". Every run was sent as non-interactive, so the loop did not offer the model its `ask_caller` tool. The exact status could not be reached.
**Cause:** `scripts/era2_step11.py` leaves `interactive` at its default, false. The same holds for EXP-2026-12-009 to -012.
**Resolution:** none for these runs; no figure changes. Step 12 measures the loop with asking available.
**Paper implication:** do not quote 0 of 11 as evidence that a model fails to notice ambiguity.
