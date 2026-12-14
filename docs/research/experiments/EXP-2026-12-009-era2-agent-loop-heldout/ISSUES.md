# ISSUES — EXP-2026-12-009

## 2026-12-13 — four `validator+decision` takes are void; that arm with today's look-up has three repeats
**Impact:** loop with `validator+decision` and today's look-up is reported over repeats 1–3, not five. No bound rests on it.
**Cause:** the decision server (port 7500) stopped answering during repeats 4 and 5 (331 and 84 errors in the decision logs), and again during the re-take of both (245 and 320). The first take of repeat 4 had also lost the model on 231 of 404 rows.
**Resolution:** all five files are kept under `retaken/` (`void-decision/`, `void-decision-2/` and the top level) and excluded, as PROTOCOL.md's rule says. No third take was made. `build_metrics.py` asserts that no counted run holds a decision error.
**Paper implication:** quote that arm as n=3.

## 2026-12-13 — the model server dropped; runs re-taken or started late
**Impact:** none on a counted figure. Fast-path-then-loop, ladder, repeat 3 had 140 of 404 model-less rows; its re-take has 1. Primary repeat 5 and nine other runs did not start on the first pass and ran later the same day.
**Cause:** the SSH tunnel to the relay closed at about 13:36, 16:52 and 21:00. A session ending at about 13:36 also killed the first attempt at primary repeat 5 mid-run; its log directory had to be renamed (`.first`) before the harness would start it again.
**Resolution:** re-taken once each, per the protocol. First takes are under `retaken/`. The queue was split (`queue_main.txt`, `queue_decision.txt`, `queue_rest.txt`, `queue_decision_retake.txt`) so the decision arms ran last; the lines are those of `queue.txt`.
**Paper implication:** none.

## 2026-12-13 — runs carry four commit ids
**Impact:** none. Primary repeats 1–3 record 89739913, later runs f098204b, 42e56091 or 058dd14c.
**Cause:** data was committed while the queue ran (operator: commit along the way).
**Resolution:** `git diff --stat 89739913 058dd14c` touches only `docs/changelog.jsonl` and files under `docs/evaluation/experiments/agent-loop-2026-12-13-heldout/`. No code, prompt, validator, look-up or scorer changed after the sealed banks were read.
**Paper implication:** none.

## 2026-12-13 — tests were run between an earlier reload and the final one
**Impact:** none. After the host restarted, the test suite and 89 re-run tests came before a reload; both stores were then reloaded again at 11:56, with no test after it and before the runs.
**Cause:** the Gremlin store was empty after the restart.
**Resolution:** the order in PROTOCOL.md holds for the final reload.
**Paper implication:** none.

## 2026-12-13 — seeds
**Impact:** no seed is set; the server samples at its defaults.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote per-run values.
