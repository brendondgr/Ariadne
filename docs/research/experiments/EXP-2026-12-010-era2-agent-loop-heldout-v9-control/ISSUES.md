# ISSUES — EXP-2026-12-010

## 2026-12-14 — the first-diverging-step metric was reduced to the first tool call
**Impact:** PROTOCOL.md named "the first step at which the two arms' tool calls differ". With no fixed pairing between runs of the two arms, the record reports, per question and arm, how many distinct first tool calls there were and whether the most common one is the same.
**Cause:** runs are sampled independently; there is no run-to-run pairing to diverge from.
**Resolution:** recorded as a deviation in PROTOCOL.md.
**Paper implication:** none.

## 2026-12-14 — Part C is a third take of two runs
**Impact:** repeats 4 and 5 of the decision-stop arm with today's look-up were void twice in EXP-2026-12-009 (decision server down). The takes here have no decision-log error. EXP-2026-12-009's record keeps n=3; the five-repeat mean is quoted here only.
**Cause:** the decision server (port 7500) was unreliable on 2026-12-13.
**Resolution:** operator asked for the runs on 2026-12-14.
**Paper implication:** say that repeats 4 and 5 ran a day later on the same code.

## 2026-12-14 — the full test suite was not re-run
**Impact:** none expected. No code changed since the suite passed before EXP-2026-12-009; both stores were reloaded before the runs.
**Cause:** stated in PROTOCOL.md before the runs.
**Resolution:** none needed.
**Paper implication:** none.

## 2026-12-14 — seeds
**Impact:** no seed is set; the server samples at its defaults.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote per-run values.
