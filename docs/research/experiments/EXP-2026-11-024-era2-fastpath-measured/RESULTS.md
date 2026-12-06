# RESULTS — EXP-2026-11-024 Era 2 Step 10 Phase H: the routed fast path on questions nothing was fitted to

## 1. Headline

**With no model, the routed fast path is right on 213 of 390 sealed questions where today's fast
path is right on 112** (0.546 against 0.287; paired difference +0.259, 95% interval 0.216 to
0.303), and it loses no question today's path answers. Confidently wrong answers fall from 25 to 9.

**The accuracy gate fails, as predicted.** Of the answers the fast path gives, 191 of 242 are right
(0.789, interval 0.734 to 0.836) against a bar of 0.98. By the plan's rule the router switch stays
off. Of the 51 wrong fast answers, 46 are answers today's rules give and the new rules pass through;
5 come from the new relation choice, and 4 of those 5 are one base question whose right entry was
reported under another spelling of its id.

**The model path is not harmed** when its entity look-up answers by the ladder: the gate holds on
all three setups (§ 5). The tighter prediction H9 fails on two of them, on one wording each.

## 2. Results table

From `data/metrics.json` and `docs/evaluation/experiments/fastpath-measured-2026-11-26/metrics_part1.json`
(`scripts/era2_step10.py score`). One deterministic run per configuration (`n_runs: 1`); Default was
run twice on the measured half and all 390 rows were identical. No model was called: 0 connections
at the listener during the runs.

**Measured half (390, sealed until this run): right answers, and fast answers that are right.**

| Wording | n | F0 right | Default right | Default: answered fast | of those, right | Strict right | Strict: answered fast | of those, right |
|---|---|---|---|---|---|---|---|---|
| Original (id) | 60 | 24 | 53 | 58 | 53 | 53 | 58 | 53 |
| Id + everyday words for the link | 60 | 17 | 39 | 59 | 39 | 39 | 56 | 39 |
| Id + another sentence shape | 60 | 25 | 50 | 57 | 50 | 50 | 57 | 50 |
| Exact name | 60 | 24 | 49 | 58 | 49 | 49 | 57 | 49 |
| Paraphrased name | 60 | 0 | 0 | 2 | 0 | 0 | 2 | 0 |
| Description only | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Negative: missing id | 10 | 10 | 10 | 0 | — | 10 | 0 | — |
| Negative: invented name | 10 | 10 | 10 | 0 | — | 10 | 0 | — |
| Negative: wrong kind | 10 | 2 | 2 | 8 | 0 | 10 | 0 | — |
| **All** | **390** | **112** | **213** | **242** | **191 (0.789)** | **221** | **230** | **191 (0.830)** |

| Measured half | F0 | Default | Strict |
|---|---|---|---|
| Right | 112 (0.287) | 213 (0.546) | 221 (0.567) |
| Paired against F0: gained, lost | — | 101, 0 | 109, 0 |
| Fast accuracy, 95% interval | — | 0.789 (0.734 to 0.836) | 0.830 (0.777 to 0.873) |
| Confidently wrong | 25 | 9 | 1 |
| Negative controls answered (of 30) | 8 | 8 | 0 |
| Latency p50 / p95, 8 workers | 0.69 s / 1.14 s | 1.07 s / 2.62 s | — |

**Where Default's fast answers come from (measured half).**

| Source | Fast answers | Right | Wrong, and why |
|---|---|---|---|
| Today's rules, passed through | 138 | 92 | 46: other entities 13, wider than asked 12, a negative control answered 8, the entity alone 8, a what-is answer carrying an abstention note 4, a what-is answer without the entity 1 |
| The relation choice (rule K3), as one typed step | 104 | 99 | 5: one base question in four wordings whose taxonomy entry is reported as `OWASP ATTACKS:…` where the gold holds its storage id; one wrong entity on a paraphrased name |

**Regression sets (exact, as EXP-2026-11-023).**

| Set | n | F0 exact | Default exact | Controls lost | Strict exact | Controls lost | Confidently wrong: F0, Default, Strict |
|---|---|---|---|---|---|---|---|
| Reworded bank | 699 | 276 | 276 | 0 | 248 | 28 | 46, 25, 25 |
| Dev | 284 | 66 | 75 | 0 | 75 | 0 | 0, 0, 0 |
| Step 6 tuning items | 433 | 72 | 187 | 0 | 186 | 1 | 29, 3, 3 |

Step 6's 49 exit items: F0 answers 17 and refuses 32; Default answers 11 and refuses 38. Of the 11
ambiguous ones, F0 answers 8 and Default 2.

**Part 2: the decision model's second opinion** (d3-lite alone on 2026-11-26; pplx added below). On the 119
measured-half questions whose status is `candidates`:

| Wording | n | Gold entity in the list | Gold first, ladder's order | Gold first, after d3-lite | Improved, harmed |
|---|---|---|---|---|---|
| Paraphrased name | 59 | 33 | 14 | 22 | 12, 4 |
| Description only | 60 | 53 | 37 | 38 | 9, 8 |
| Both | 119 | 86 | 51 | 60 | 21, 12 |

Paired difference, both wordings: +0.076 (95% interval −0.018 to 0.169). On paraphrased names alone:
+0.136 (0.007 to 0.264). Mean latency 0.33 to 0.51 s per question (two option orders).

**Added 2026-12-06: the same test with pplx-decider,** which was not listening on 2026-11-26. It
ran alone, on the same 119 questions and the same candidate lists (`decider_pplx_measured.json`):

| Wording | n | Gold first, ladder's order | Gold first, after pplx | Improved, harmed |
|---|---|---|---|---|
| Paraphrased name | 59 | 14 | 23 | 13, 4 |
| Description only | 60 | 37 | 35 | 9, 11 |
| Both | 119 | 51 | 58 | 22, 15 |

Paired difference, both wordings: +0.059 (95% interval −0.042 to 0.160). On paraphrased names
alone: +0.153 (0.017 to 0.288). On descriptions: −0.033 (−0.183 to 0.117). Mean latency about
0.59 s per question. The outcome is the same as d3-lite's: on the registered population the
interval includes 0, so the second opinion is not kept. Both models help on paraphrased names
and neither helps on descriptions.

## 3. Predictions

| | Prediction | Result | Held |
|---|---|---|---|
| H1 | Default right on 0.53–0.72, F0 on 0.24–0.38, paired difference above 0 | 0.546; 0.287; +0.259 (0.216 to 0.303) | yes |
| H2 | fast accuracy 0.76–0.90 (Default), 0.80–0.93 (Strict): the gate fails | 0.789; 0.830 | yes |
| H3 | confidently wrong not above F0 on every set | 9 ≤ 25; 25 ≤ 46; 0 ≤ 0; 3 ≤ 29 | yes |
| H4 | Default loses 0 controls; Strict 28, 0, 1 | 0, 0, 0; 28, 0, 1 | yes |
| H5 | Strict answers 0 negative controls; Default no more than F0 | 0; 8 and 8 | yes |
| H6 | paraphrased and described wordings answered fast at most 0.05 | 2 of 60 (0.033); 0 of 60 | yes |
| H7 | answers from the relation choice at least 0.98 right | 99 of 104 (0.952) | **no** |
| H8 | the run repeats | 390 of 390 rows identical | yes |
| H9 | the model path's gate holds; paraphrased and described confidently wrong ≤ lower off + 2 | gate holds on 3 of 3; the wording bound holds on 1 of 3 (§ 5) | **no** |

## 4. Gates

| Gate | Bar | Result | Pass |
|---|---|---|---|
| Fast-path accuracy | ≥ 0.98, lower end ≥ 0.95 | Default 0.789 (lower end 0.734); Strict 0.830 (0.777) | **no**: the router switch stays off |
| Confidently wrong does not rise | every set | falls or holds on every set, both configurations | yes |
| Nothing answered today is lost | 0 | Default 0; Strict 29 | Default yes; Strict no |
| Negative controls | 0 answered | Default 8 of 30 (the same 8 wrong-kind controls F0 answers); Strict 0 | Default no; Strict yes |
| Model calls | 0 | 0 | yes |

No configuration passes every gate. Default keeps every answer of today's rules and so keeps their
wrong ones; Strict refuses unsupported answers and so loses 29 answers the older sets count as exact.

## 5. Part 3 — the model path

The ladder was put behind the model path's entity look-up (`--lookups ladder`), nothing else
changed. Each setup sat the measured half three times: off, off again, then on. Right and
confidently wrong are counted as in Part 1, of 390 (`measured/scored_<setup>_<run>.json`).

| Setup | Right off-A / off-B | Right on | Bar (right) | Conf. wrong off-A / off-B | Conf. wrong on | Bar | Gate |
|---|---|---|---|---|---|---|---|
| `T-lazy` (Qwen 3.8 27B, brief) | 289 / 273 | 283 | ≥ 257 | 39 / 46 | 33 | ≤ 46 | **pass** |
| `T-full` (Qwen 3.8 27B, full) | 290 / 296 | 289 | ≥ 284 | 47 / 41 | 46 | ≤ 47 | **pass** |
| `T-lazy-G` (Gemma 4 31B, brief) | 278 / 278 | 279 | ≥ 278 | 27 / 30 | 27 | ≤ 30 | **pass** |

**The gate holds on all three setups: the model path is not harmed.** The stop rule did not fire;
`T-full` sits on its edge for confidently wrong (46 against the lower off run's 41: +5, and the
rule is "more than 5").

**H9 fails on two of three setups,** on its second half (the paraphrased-name and description-only
wordings, confidently wrong(on) ≤ lower off + 2):

| Setup | Paraphrased name: off-A / off-B → on (bar) | Described: off-A / off-B → on (bar) | Held |
|---|---|---|---|
| `T-lazy` | 19 / 19 → 13 (≤ 21) | 13 / 18 → 13 (≤ 15) | yes |
| `T-full` | 17 / 15 → 19 (≤ 17) | 18 / 15 → 17 (≤ 17) | **no** |
| `T-lazy-G` | 12 / 12 → 9 (≤ 14) | 6 / 9 → 9 (≤ 8) | **no** |

Right answers by wording, off-A / off-B → on:

| Wording | `T-lazy` | `T-full` | `T-lazy-G` |
|---|---|---|---|
| original | 55 / 54 → 54 | 57 / 56 → 57 | 52 / 51 → 50 |
| restructured | 55 / 54 → 55 | 57 / 56 → 57 | 53 / 53 → 52 |
| synonym | 51 / 50 → 50 | 52 / 52 → 51 | 46 / 48 → 46 |
| complete name | 53 / 51 → 52 | 52 / 53 → 54 | 43 / 45 → 49 |
| paraphrased name | 22 / 19 → 23 | 23 / 27 → 24 | 28 / 25 → 30 |
| described | 30 / 22 → 26 | 30 / 33 → 26 | 32 / 34 → 30 |
| negative controls (30) | 23 / 23 → 23 | 19 / 19 → 20 | 24 / 22 → 22 |

What the three runs per setup separate, counting only questions where both off runs agree:

| Setup | Right in both off, wrong on | Wrong in both off, right on | Conf. wrong only on | Conf. wrong in both off, not on | Off runs disagree (right) |
|---|---|---|---|---|---|
| `T-lazy` | 7 | 10 | 4 | 11 | 16 |
| `T-full` | 16 | 9 | 10 | 6 | 18 |
| `T-lazy-G` | 12 | 17 | 4 | 4 | 38 |

- **Complete and paraphrased names gain or hold** on every setup; Gemma gains most on complete
  names (43 / 45 → 49).
- **Described wording does not gain and, on `T-full`, loses:** 6 described questions right in both
  off runs are wrong with the ladder and none is gained. On a description the ladder returns a
  ranked list and never "found"; the full prompt appears to do worse with a list than with
  today's single pick. This is one sitting per arm, and the two off runs themselves differ by up
  to 8 on this wording.
- **Run-to-run variation is as large as the effect:** two identical off runs disagree on 16 to 38
  questions. No difference in this section is outside it except the direction on names.

Small proof (before the sittings; tuning-side sets, off → on): `T-lazy-G` reworded-bank gold
76 → 79, fresh name 52 → 54, paraphrased 25 → 33, described 37 → 41; `T-lazy` 76 → 76, 52 → 53,
21 → 22, 29 → 36; `T-full` gold 80 → 81, the 180 fresh questions 108 → 117. No control was lost to
a changed look-up, so no fix round was used.

Model-less answers per run (off-A, off-B, on): `T-lazy` 2, 3, 3; `T-full` 1, 2, 3; `T-lazy-G`
1, 1, 8. None is above 12; no run was re-taken.

## 6. What this does and does not show

- **Shown:** on sealed questions, with no model, a written id, complete name or alias plus a kind
  word in the question is enough to answer about half of all questions without losing an older
  answer: 0.82 to 0.88 of three wordings that write the entity exactly, and 0.65 of the fourth,
  where the link is in everyday words.
- **Shown:** paraphrased names and descriptions are not answered fast (2 of 120), and are never
  answered confidently wrong more than once. They go on with a ranked list.
- **Not shown:** that a fast answer can be trusted at 0.98. It cannot, on this evidence. The
  remaining wrong answers are today's rules' own (a parent returned for "child of", wider sets,
  the entity alone), and nothing in the new rules can see them.
- **Not shown:** anything about paraphrased wordings of the *link* beyond a kind word. Choosing a
  relation by search score failed its bar on the tuning side and accepts nothing here.
- **Shown:** the ladder can sit behind the model path's look-up without lowering right answers or
  raising confidently wrong ones beyond what two identical runs differ by.
- **Not shown:** that it helps the model path. Names lean up, descriptions lean down, and one
  sitting per arm cannot tell either from run-to-run variation.
- **The decision model** helps order candidates for paraphrased names and not for descriptions; on
  the registered population its interval includes 0, so it is not kept.

Deviations and known defects are in `ISSUES.md`.
