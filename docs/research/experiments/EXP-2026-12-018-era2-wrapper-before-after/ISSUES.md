# ISSUES — EXP-2026-12-018

## 2026-12-27 — not started
**Impact:** no result.
**Cause:** EXP-2026-12-017 missed its first gate the same day. A fix would change what this experiment measures.
**Resolution:** waits for the operator's decision on the protection.

## 2026-12-28 — still not started
**Impact:** the cost of the protection in accuracy is not known.
**Cause:** this experiment was tied to both gates of EXP-2026-12-024, and the first was missed.
**Resolution:** not run. The protection stays off.

## 2026-12-29 — to be run after all, only to measure
**Impact:** the result can no longer lead to switching the protection on: it only says what it costs.
**Cause:** the operator's decision of 2026-12-29, made knowing that the first limit of EXP-2026-12-024 was missed.
**Resolution:** Amendment 1 of `PROTOCOL.md`. Not started: it waits for its turn on the model server.

## 2026-12-29 — the run script turns the shared-name lists off, the protocol says on
**Impact:** none yet, because nothing has run. Both arms would have measured a loop that is not the default.
**Cause:** `scripts/era2_step11.py` sets `ARIADNE_AGENT_CLARIFY` to `off` for every command since D-044, to keep the loop
Step 11 measured. The protocol was written the same day and did not take that into account.
**Resolution:** the lists are on, as the protocol says. The script takes `run --shared-names on`, and each sitting records
the state it ran with (Amendment 2 of `PROTOCOL.md`).

## 2026-12-29 — the model server went away during the ninth round
**Impact:** `off` repeat 5 lost 15 of 404 rows (3.7%). The check before round ten found no server, so the runs stopped there. Round ten (`on` repeat 5) started at 00:18 local time instead of about 00:15. No row of it was lost.
**Cause:** the connection to the model server on `localhost:9090` broke and was refused for a few minutes. Why is not known.
**Resolution:** it came back without our doing. By the protocol a round is taken again above 5%, so round nine stands. Round ten ran on the same commit after an identity check. `RESULTS.md` § 5 gives the result without the lost rows and without repeat 5.

## 2026-12-29 — four rows an arm at most lost to a reply cut off at its limit
**Impact:** 4 rows of `off` and 3 of `on` have no answer because the reply reached 16,384 tokens.
**Cause:** the model thought until its limit, as in earlier experiments.
**Resolution:** counted as not answered, in both arms alike.
