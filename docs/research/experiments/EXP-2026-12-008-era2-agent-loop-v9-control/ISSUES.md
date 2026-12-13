# ISSUES — EXP-2026-12-008

## 2026-12-13 — the cause of the drop is not found
**Impact:** the record shows that exact answers fall with V9 on, not why. The rule fired on one question-run with an answer in five runs; the rest of the loss is runs that hit the step cap before any finish.
**Cause:** unknown. Prompts, tool results and model-call statistics do not differ between the arms.
**Resolution:** not resolved. The held-out run waits.
**Paper implication:** V9 cannot be described as free, or as understood, on the tuning banks.

## 2026-12-13 — four runs added after the first six were scored
**Impact:** H1 is judged on the first six runs only. The ten-run figures are reported beside it.
**Cause:** in the first six the V9-off run always came first; the added runs reverse the order.
**Resolution:** stated in PROTOCOL.md Deviations before the added runs started.
**Paper implication:** quote the first-six figure for the bound.

## 2026-12-13 — seeds
**Impact:** no seed is set; the server samples at its defaults.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote per-run values.
