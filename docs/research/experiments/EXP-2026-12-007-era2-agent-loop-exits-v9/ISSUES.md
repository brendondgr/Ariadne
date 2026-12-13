# ISSUES — EXP-2026-12-007

## 2026-12-12 — one dev run re-taken (relay drops)
**Impact:** dev, ladder, repeat 1 had 10 of 284 rows without a model answer (3.52%), over the 3% bar in PROTOCOL.md. Its first take (175 exact, 17 confidently wrong) is not counted; the re-take (172 exact, 27 confidently wrong, 0 model-less) is.
**Cause:** nine HTTP 502 replies from the relay (upstream connect timeouts and read errors) and one runaway reply.
**Resolution:** the first take is kept in `retaken/` and its logs beside the re-take's; `queue_retake.txt` holds the one line re-run. No other run is above 1%.
**Paper implication:** n is still five repeats; the re-take lowered the dev ladder mean (173.6, where the first take would give 174.2).

## 2026-12-12 — H2 missed with the ladder
**Impact:** tuning-bank exact answers with the ladder are 5.3 below EXP-2026-12-005, against a bound of 5.
**Cause:** not established. V9 fired on no ladder question that has an answer; the losses are step-cap exits and wrong or partial answers.
**Resolution:** recorded as missed; the bound is not changed. No control run without V9 was taken the same day.
**Paper implication:** do not say V9 is free on the tuning banks with the ladder.

## 2026-12-12 — before and after at different concurrency and on different days
**Impact:** EXP-2026-12-005 ran 64 requests at a time on 2026-12-07; this record 32 on 2026-12-12. Wall times are not compared.
**Cause:** the operator's word for this run.
**Resolution:** stated in PROTOCOL.md before the runs.
**Paper implication:** say so if the two are quoted side by side.

## 2026-12-12 — seeds
**Impact:** no seed is set; the server samples at its defaults. Repeats show the spread.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote ranges over the repeats.
