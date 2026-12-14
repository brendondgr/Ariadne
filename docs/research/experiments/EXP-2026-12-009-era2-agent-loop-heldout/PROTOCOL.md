# PROTOCOL — EXP-2026-12-009 Era 2 Step 11: the agent loop on the sealed held-out banks

> Written on 2026-12-13 before any sealed bank was read. The protocol is A2.3 of the Step 11
> plan (pre-registered 2026-12-12, kept privately) with the three amendments listed under
> Setup, each made before opening.

## Question

Does the Step 11 agent loop, as built and with rule V9, carry from the tuning banks to questions
nobody has looked at?

## Hypothesis

Primary arm, mean of five repeats. The reference is the tuning banks with V9 on, same model and
look-up (EXP-2026-12-008, five runs).

| | Tuning-bank figure (V9 on) | Bound | Reading if missed |
|---|---|---|---|
| H1 exact answers, of answerable questions | 0.9016 | ≥ 0.80 | the loop does not carry to unseen questions at this level |
| H2 confidently wrong, of all questions | 0.0582 | ≤ 0.12, and not above the rules-only path's on the same set | the loop is less safe on unseen questions |
| H3 exact, of answers given | 0.9596 | the plan's gate, ≥ 0.90; 0.85 to 0.90 is recorded as "gate missed, inside tolerance" (operator); below 0.85 is a plain miss | as the plan's gate |
| H4 gap to the tuning banks on H1 | — | held-out within 0.10 of the tuning figure, so ≥ 0.8016 | the tuning banks were fitted |
| H5 exits ending in the exact status | 0.4735 | no bound; predicted between 0.30 and 0.65, and well below H1 | reported |
| H6 the model-planned arm against the loop | — | no bound; predicted lower on exact answers | reported |

The bounds are A2.3's, unchanged. The reference figures and H5's predicted range are restated
for V9 (A2.3 quoted the figures without it: 0.917, 0.064, 0.968, 0.306; range 0.15 to 0.55).

## Setup

| | |
|---|---|
| Model | Qwen 4.0 35B on `:9090 default-model`, thinking high |
| Loop | step cap 16, 600 s a question, result form `views`, commit recorded per run |
| Primary arm | loop alone, ladder look-up, stop rule `validator`. Every bound is on this arm. |
| Other model arms | loop alone with today's look-up; loop with `validator+decision` (both look-ups; the pplx decision server answered on 2026-12-12 after A2.3 was written); fast path then loop (both look-ups, three repeats, no bound); the model-planned arm (both look-ups) |
| Model-free arms | rules-only path; today's fast path; the ladder fast path. One run each. |
| Repeats | five per model arm unless stated |

Amendments to A2.3, made before opening:

1. **V9 is on** (operator, D-042). A2.3 was written before V9 existed.
2. **32 requests at a time** for the loop arms (operator, 2026-12-12); A2.3 said 64. The
   model-planned arm runs 16 at a time, as in EXP-2026-12-006.
3. **Reference figures** are the tuning banks with V9 on (above).

Nothing changes after opening: no change to the prompt, tools, validator, look-ups or scorer
once a sealed bank has been read. A harness fault (a crash, a dropped connection) may be fixed
and the run re-taken.

## Data

The six `card-sonnet-2026-11-16-*-heldout` banks (ATT&CK and CAPEC × grounding, relation choice,
exit), built into one set file by `era2_step11_h.py sets --heldout`. Their sizes are read at
opening. The six `card-2026-11-16-*-heldout` banks stay sealed.

## Metrics

EXP-2026-12-004's, from `scripts/era2_step11_h.py score` and `agg`.

## Baselines

The rules-only path and the two fast paths on the same set; the tuning-bank figures above.

## Procedure

Full test suite → reload both stores and verify → build the held-out set file (the first read
of the sealed banks) → model-free arms → primary arm → the other arms. No test run between the
reload and the runs.

Stop rules:

- A run with more than 5% model-less rows is re-taken once.
- A run with harness errors on more than 2% of rows: stop, fix the harness, re-take.
- Stop the model arms only if the first primary repeat's confidently wrong share is more than
  0.05 above the rules-only path's on the same set. Otherwise every arm runs to the end.
- A `validator+decision` run whose decision log holds any error is void.
- If the pplx decision server (port 7500) is down at run time, those arms are dropped and said so.

## Deviations

- Held-out set sizes, read at opening: 404 questions, 359 with gold, 45 exits.
- Loop with `validator+decision` and today's look-up: three repeats, not five. Repeats 4 and 5 and
  their re-takes are void under the rule above (decision-log errors); see ISSUES.md.
- Two runs were re-taken once for model-less rows over 5% (ISSUES.md).
- Data files were committed while the queue ran, so runs record four commit ids; no code changed.
