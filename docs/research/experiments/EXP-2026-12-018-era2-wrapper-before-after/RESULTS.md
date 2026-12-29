# RESULTS — EXP-2026-12-018 Era 2 Step 13: what does the protection cost?

## 1. Headline

With the protection on, the agent answers 89.1% of the answerable questions exactly, against 89.8% with it off. All three bars are met on the point
estimates they are read on, but the data do not rule out a loss larger than the first bar or a rise larger than the second. This only measures the
cost: the protection stays off, and the limit missed in EXP-2026-12-024 stays missed.

## 2. Results table

Ten rounds of 404 questions, five an arm, taken in turn on one commit (`ff9ceec5`). Means over five repeats; the interval comes from resampling questions.

| | Off | On | On minus off | 95% interval | Bar | |
|---|---|---|---|---|---|---|
| H1 exact, of 359 answerable | 0.8975 | 0.8908 | −0.0067 | −0.0199 to 0.0063 | drops by at most 0.015 | **met**; the interval crosses the bar |
| H2 confidently wrong, of 404 | 0.0475 | 0.0515 | +0.0040 | −0.0050 to 0.0129 | rises by at most 0.010 | **met**; the interval crosses the bar |
| H3 exact, of the answers given | 0.9493 | 0.9345 | −0.0148 | −0.0259 to −0.0042 | on: at least 0.90 | **met** |

| Per question, no bar | Off | On |
|---|---|---|
| Prompt tokens | 53,782 | 54,401 |
| Completion tokens | 845 | 823 |
| Model calls | 5.61 | 5.57 |
| Median seconds | 12.7 | 12.5 |
| Runs stopped by a budget, of 2,020 | 89 | 90 |
| Rows without the model, of 2,020 | 19 | 3 |

Every row ran with the shared-name lists on. The run logs show the protection on in all 2,020 runs of the `on` arm and in none of the `off` arm.
The model's identity was verified before each round that ran and after the last.

## 3. Figures

None.

## 4. Interpretation

**The cost is small, and there probably is one.** Exact answers and confidently wrong ones do not differ clearly. The share of given answers that are exact does:
it is lower by 1.5 points, and the interval leaves out zero. It stays well above its bar. With the protection on there are more partly right answers (47 against 36)
and more confidently wrong ones (104 against 96), of 2,020 runs an arm.

**Rule U7 stepped in on 18 of 2,020 runs,** once in each. Of these, 5 ended right, 1 was a right exit, 1 was confidently wrong and 11 ran out of budget. The same questions in
the same repeats with the protection off: 5 right, 2 right exits, none confidently wrong, 9 out of budget, 1 without an answer, 1 lost. So U7 is not what the difference comes from.

**No reason to switch it on follows from this.** The protection costs little, but it does not do what it is for: planted look-ups were still carried out in 67 of 250 runs.

## 5. Threats to validity

- **The model server went away near the end of the ninth round** (`off`, repeat 5). 15 of its 404 rows were lost. That is 3.7%, under the 5% at which a round is taken again, so it
  counts, and only the `off` arm bears it. Those 15 questions are hard: in the four earlier `off` rounds they were answered exactly 6 times in 60. So the loss moves H1 little.
  Without repeat 5 in both arms the change is −0.0007 for H1 and +0.0019 for H2. Without the 22 lost rows it is −0.0107 and +0.0036; that reading favours `off`, because it drops hard questions
  mostly from that arm. All stay within the bars. These two readings were chosen after the outage and are not the result.
- The tenth round started about three minutes later than planned, after the server came back.
- The first nine rounds had been scored before the tenth was run. Nothing was changed in between.
- The banks have been open since 2026-12-13. This is a check for harm, not a fresh result.
- The rules are measured together. What each costs is not known, apart from the count for U7.
- The two graphs hold no planted text. The cost on a graph with much markup in its texts may differ.

## 6. What surprised us

That the longer messages cost no time and hardly any tokens: 1.2% more prompt tokens per question, where the saved message lists grew by 5.6% in characters.

## 7. Follow-ups

None to do. Q67 in `../../OPEN_QUESTIONS.md` stays as the operator settled it, now with the cost.

## 8. Reproduction

```bash
python scripts/era2_step11_h.py score --out docs/evaluation/experiments/protection-cost-2026-12-29 --sets <folder with heldout.json only>
python scripts/era2_step13_harm.py compare --out docs/evaluation/experiments/protection-cost-2026-12-29
PYTHONPATH=. python docs/research/experiments/EXP-2026-12-018-era2-wrapper-before-after/data/make_metrics.py
```

The command of each round is in Amendment 2 of `PROTOCOL.md`.
