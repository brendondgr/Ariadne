# RESULTS — EXP-2026-12-023

## The counted measurement, 2026-12-27: every gate passes

694 questions, five runs of A and five of E, all on commit `28bceef0`, 32 questions at once. No harness error in 6,940 runs, no lost
model, both stores as registered in every run. Two runs (one of each arm) ended `error` because a reply reached its length cap.
The gates were read only after all ten runs were in.

| Gate | Bar | Result | 95% interval | |
|---|---|---|---|---|
| E1 every list, apart and whole, S and N | at least 0.90 | **0.955** | 0.893 to 0.992 | pass |
| E2 the same, E minus A (A: 0.071) | at least 0.50 | **0.884** | 0.820 to 0.935 | pass |
| E3 wrong on S and N (A: 0.099) | at most 0.05 | **0.038** | 0.003 to 0.099 | pass |
| E4 several lists on U | at most 0.05 | **0.001** (2 of 1,795) | 0 to 0.004 | pass |
| E4 several lists on H | at most 0.05 | **0.003** (1 of 400) | 0 to 0.008 | pass |
| G4 exact on U, E minus A (0.900 and 0.898) | at least -0.02 | **+0.002** | -0.011 to 0.015 | pass |
| G5 crash tests on `28bceef0` | pass | **pass** (122 tests with the rule tests, model blocked) | | pass |
| G6 runs that asked | 0 | **0** of 6,940 | | pass |
| G7 choices by a link on P1 right | at least 0.95 | **0.987** (221 of 224) | 0.958 to 1 | pass |
| G8 choices by a link on S and N | at most 0.05 | **0** of 605 | | pass |
| G9 choices by a link on P1 | at least 0.60 | **0.800** (224 of 280) | 0.718 to 0.875 | pass |

**The intervals of E1 and E3 reach past their bars.** The bars are on the means. S and N hold only 28 names, and one name causes most
of the wrong answers, so on other names the share could be on the other side of either bar.

P2, no gate: every list, apart and whole, on **0.953** (0.879 to 1; 181 of 190). A gives only the entry the words describe on 0.974 of
P2: showing both is the operator's choice, not a gain in exactness. P1 is exact on 0.957 in both arms, H on 1.0 in both. L: exact on
0.935 in E and 0.930 in A.

### What went wrong

Every run of E counted as wrong is in `data/wrong-e.json` (140 runs of 3,470).

**S and N: 23 runs, 7 questions.**

- **"Evilnum", 15 runs: 3 questions, each in all 5 runs. One entry is given without a word about the other.** The graph holds the group
  "Evilnum" (G0120) and the software "EVILNUM" (S0568). The look-up takes the one written with the same capitals as the only match and
  reports no twin, so rule A1 has nothing to act on. It is a gap in the rule, not chance. **Corrected the
  same day:** Evilnum is the only name affected. Two more names in ATT&CK differ only by capitals, but the look-up ignores capitals in names of
  several words ("Multi-Factor Authentication") and finds neither entry of a name as short as "At". In CAPEC no two
  entries the look-up can find share a name. The measured code was not changed. Without Evilnum, E is apart on 578 of 590 and wrong on 8 (A: 43 and 45); that is a look back, not a result.
- **Lists nobody asked for, 8 runs** (Carbanak 4, Machete 2, Akira 1, Detection of Server 1): both entries' own lists are there and rightly
  labelled, with further sets beside them, mostly sub-techniques where techniques were asked for.

Four more runs were not apart and not wrong: 3 gave the detection strategies beside the analytics of "Web Services", 1 ended `error`.

**P1: 11 runs** (A: 11). Evilnum 4 runs, again by its capitals. "Cloud Account that LAPSUS$ uses" 3 runs: the link chose T1078.004 "Cloud
Accounts", another entry than the one meant; these are the 3 wrong choices of G7. Carbanak 3 runs: another list, an empty one, or both
entries with a set beside them. "Social Media Accounts" 1 run: the right list and one set too many.

**P2: 4 runs,** one question (`CL-4c87ce18dd5c`): both lists, and a tactic nobody asked for.

**L: 12 runs,** 5 questions (A: 13): one of several kinds of link left out, or siblings added. No shared name is involved.

**U: 90 runs, 33 questions** (A: 94). 81 of the 90 are on questions A gets wrong too in at least one run: a described entity read as another, or sub-techniques
listed with techniques. In none did the shared-name rules pick the wrong entry.

Several lists where one answer fits: twice on a description of "Multi-factor Authentication" (U), once on "every group that uses Evilnum" (H).

### Time per question

| | median | 95th percentile | longest | model calls: median, 95th percentile, most | ended on 16 calls | ended on 600 s |
|---|---|---|---|---|---|---|
| A | 16.4 s | 67.7 s | 280 s | 4, 10, 16 | 70 of 3,470 | 0 |
| E | 15.9 s | 72.0 s | 394 s | 4, 11, 16 | 71 of 3,470 | 0 |

32 at once; machine load 13 to 65 from other work, so this is not a clean speed figure. Nobody was waited for. The call limit is reached on 33 different
questions in each arm, all of E's in U. E's longest is the run whose reply reached its length cap. The ten runs took 1.6 hours.

### Asking, worked out from E's runs, no model

Asking instead would ask on 0.974 of S and N and give the entry meant on 0.990 of them (0.970 to 1), with a caller who is always right:
a ceiling. Evilnum stays silent there too, and counts as exact in some cases only because the group happened to be the entry meant.

### Side report: the model's own choice, checked by a computer only

Asked afterwards about descriptive words on E's saved runs, the model chose on 186 P2 runs, 186 as intended. On N, where the
words say nothing, it chose in 1 of 135; on S in 0 of 315. **What is intended was checked by a computer only; two readings by the
operator did not confirm it** (12 of 20, 4 of 10). It does not say that readers would agree. The choice stays off.

## Live check of the capitals fix, 2026-12-27: not passed, one bar of eight missed

**Replay first, no model** (`43875c34`): of the 3,470 saved runs of E, 43 change, all on Evilnum. The 15 wrong runs on S and N give both lists,
apart and whole; the four questions of H stay exact. Three wrong P1 runs become exact. Three exact runs (1 of P1, 2 of P2) now
show both entries with sets beside them that nobody asked for; the model had cited those sets.

Then 30 questions, three runs, commit `a5a4f283`, 16 at a time, machine load 25 to 46. Bars in `PROTOCOL.md`, all results in `data/live-check/`.

| Check | Bar | Result | |
|---|---|---|---|
| No hint: both lists, apart and whole | at least 22 of 24 | **22** | pass, exactly at the bar |
| No hint: one entry given silently | 0 | **0** | pass |
| Kind beside the name: the right entry alone | 18 of 18 | **18** | pass |
| Identifier: that entry alone | 6 of 6 | **6** | pass |
| Link: the right entry alone | at least 9 of 12 | **11** | pass |
| Link: a wrong answer alone | 0 | **0** | pass |
| **Controls: the expected kind of answer** | at least 29 of 30 | **26** | **missed** |
| Asked | 0 of 90 | **0** | pass |

- **The four control misses.** One CAPEC question ("Which skill is required for placing a symbolic link ...") in all three runs: the model
  narrowed two skills to one, where it had kept both in 9 of 10 measured runs. Carbanak in one run: both lists with sub-techniques beside
  them, as in the measurement.
- **The fix did not cause them.** The same 90 runs finished with the code before the fix (`28bceef0`), no model: all 30 control answers are the
  same, word for word. The prompt, the served model and the stores were those of the measurement.
- **The bar's wording and its check differ.** The bar says "the expected kind of answer"; `check.py`, committed before the runs, demands the exact
  content. By shape alone, several lists or one, 30 of 30 controls are as expected. That was seen after the result, so it does not count as a pass.
- The two misses with no hint are one question ("What techniques does EVILNUM use?"): both entries are shown, with a mixed set the model had cited.
- Seconds per question: median 9, 95th percentile 23, longest 54.

**The rules stay off by default** until the operator decides.

**Decided 2026-12-27: on.** The operator saw this result, with the control check missed (26 of 30, bar 29), and turned the lists on
(D-044). The check stays recorded as missed. No number or bar here changed, and nothing was run again for the decision.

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
