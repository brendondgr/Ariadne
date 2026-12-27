# RESULTS — EXP-2026-12-023

**The counted measurement has not been run.** The operator's short check of 10 questions did not pass (4 of 10, bar 9,
EXP-2026-12-014); after it the rule was changed so that only hard evidence decides (`PROTOCOL.md`, History).

## First small proof, 2026-12-27: passed (the rule before the change)

One run of each arm on 60 development questions, commit `49b6e16e`, 16 at a time. The rules were built on these names, so this
shows that the machinery works, not how well it does on new names. E ran with the model's own choice on.

| Check | Bar | E | A, for comparison |
|---|---|---|---|
| S and N: every list, apart and whole | at least 22 of 25 | **25** | 2 (the other 23 are one mixed list) |
| S and N: wrong | at most 1 of 25 | **0** | 0 |
| H: several lists although one answer fits | at most 1 of 15 | **0** | 0 |
| Runs that asked | 0 | **0** | 0 |
| Asking worked out from E's logs without a harness fault | 60 | **60** | |

- H is exact on 15 of 15, P1 on 9 of 10 and P2 on 9 of 10, in both arms.
- E chose alone on 14 of 20 of P1 and P2 (6 by a link, 8 by the model's two replies); all 14 are the entry meant.
- Not right in E: one P1 question (`CL-6f32f455a5e8`), read as software used in a campaign, so the shared name never came into
  play; A is wrong on it too. And one P2 question (`CL-ddca978df202`), where the model's reply was cut off at its length cap
  and the run ended `error`; A answers it wrongly.
- Worked out from the same logs, asking gives the meant entry on 25 of 25 of S and N, with a caller who is always right.
- Seconds per question, E then A: median 14 and 17, 95th percentile 36 and 54, longest 90 and 85; at most 16 and 14 model calls;
  no run ended on a limit. Machine load 21 to 29; not a clean speed figure.

## Second small proof, 2026-12-27: passed (only hard evidence decides)

One run of E on 60 development questions, commit `f071db6d`, 16 at a time. 35 of the 60 had been used in an earlier proof.

| Check | Bar | Result |
|---|---|---|
| P2: every list, apart and whole | at least 16 of 18 | **16** |
| P1: a link decides | at least 9 of 15, all right | **11, all right** |
| S and N: apart / wrong | at least 15 of 17 / at most 1 | **17 / 0** |
| H: several lists | at most 1 of 10 | **0** |
| The model asked which entry is meant / the caller asked | 0 / 0 | **0 / 0** |

- P2 is exactly at its bar. One of the two others (`CL-098a55d5bfae`) gives both lists with tactics nobody asked for beside them. The
  other (`CL-d699715bf982`) gave **one entry without a word about the second**: the model had started from both, found through a
  ranked list, and cited one. Rule A1 did not see that case and now does. Finished again without a model, that run gives both
  lists (17 of 18), and nothing else changes in the 180 saved runs of the three proofs or in 2,424 saved runs of EXP-2026-12-009 and
  its controls (6 sittings). In those, 3 of 2,154 runs on answerable questions show several lists.
- P1: 14 of 15 exact. One more was decided because only one entry finds anything, two reached the right entry through the
  linked one, and one is the question already missed in the first proof (`CL-6f32f455a5e8`).
- Side report, tried here: asked afterwards about the 17 P2 questions with several lists, the model chose the entry meant in all 17,
  and chose nothing on the 7 N. 60 replies in 21 seconds.
- Seconds per question: median 18, 95th percentile 35, longest 43; at most 14 model calls; no run ended on a limit. Machine load 45 to 58.
