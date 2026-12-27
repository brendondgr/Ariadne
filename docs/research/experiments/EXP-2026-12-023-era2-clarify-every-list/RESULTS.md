# RESULTS — EXP-2026-12-023

**The counted measurement has not been run.** It is on hold: the operator's short check of 10 questions did not pass (4 of 10, bar 9,
EXP-2026-12-014), and whether descriptive words may decide is open.

## Small proof, 2026-12-27: passed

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
