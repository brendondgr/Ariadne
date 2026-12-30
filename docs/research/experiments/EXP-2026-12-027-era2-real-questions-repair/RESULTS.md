# RESULTS — EXP-2026-12-027

**The repairs do what they were built for, but mark M3' is missed.** Runs that end without a reason fall from 186 to 15 of 303 replies, and more answers are right. But of the pairs that were rightly silent,
16 of 170 are wrong with the repairs, and at most 5% may be. The main cause is repair C: a third of the closing texts it lets the model write hold a false statement. **After that the operator kept only the safe part of C, and Amendment 2 at the end tests it: it passes.** The sections before it are about the first version.

Code d5bb210b, clean tree, V11 off, Qwen 4.0 35B with thinking high, 29 December 2026, 2,622 runs in 2 h 16 min with up to 64 at once. No run lost the model server. All graphs and questions had been seen, so this is
not a fair test of how good Ariadne is.

## Against the marks

| Mark | Limit | Result | Met |
|---|---|---|---|
| M1, saved look-ups without a model | nothing changed | 22,796 different look-ups, none changed | yes |
| M2, first look-up on the largest graph | at most 1.5 times | 12.2 s against 10.5 s, 1.16 times | yes |
| M3', all silent pairs | at most 5% | 16 of 170, 9.4% | **no** |
| M3', the 101 alone | at most 5% | 7 of 90, 7.8% | **no** |
| M4', replies without a reason | at most 10% | 15 of 303, 5.0% (old 186 of 303) | yes |
| M4', right replies | not fewer | 38 (old 24) | yes |
| M5, touched pairs | at most 2 more lost than won | 1 lost, 6 won | yes |
| M5, untouched pairs | sign test p at least 0.05 | none lost, none won | yes |
| M6, both databases and the test suite | each repair works, old code fails; known failures only | works on both, old code fails; the same two tests fail as before the change | yes |

Before the blind reading M3' stood at 6 of 171 (3.5%), and at 5 of 90 (5.6%) for the 101.

## Why M3' is missed

**Two things add up.** The first is a real effect, the second is not.

1. **The closing texts of C.** One blind reader read 290 replies in mixed order without their arm, 141 of them closing texts. In 48 of the 141 something is false:

   | What the reader found | Closing texts of C | Other replies, new | Other replies, old |
   |---|---|---|---|
   | nothing false | 93 | 69 | 64 |
   | a side detail is false | 10 | 2 | 2 |
   | a false statement among what was found or not found | 23 | 7 | 4 |
   | a wrong answer would be taken away | 15 | 0 | 1 |
   | read | 141 | 78 | 71 |

   The old code wrote no text in these runs, so there was nothing to be wrong. By the reader's marks 12 of the 48 can come from a list that was only partly shown (the look-up shows 8 of 101 places, the text says "the graph has 8
   places") and 11 are links read the wrong way round. Identifiers in such a text are checked; its statements are not.

2. **Chance, in the 101.** When a graph holds none of what is asked for, the model nearly always says so. Whether it files that as an answer or as no answer changes from run to run, with the old code too (41 and 43 of the
   303 replies). Filed as an answer it counts as wrong. Dealing the six replies of each pair out again at random (10,000 times) gives this:

   | Pairs | Turned | Expected if old and new were the same | As many or more by chance |
   |---|---|---|---|
   | all | 16 of 170 | 8.8 | 0.3% |
   | the 101 | 7 of 90 | 5.7 | 34% |

   So over all pairs the repairs do harm; for the 101 alone no harm is shown. The limit of 5% was too tight for the 101: the same code would go over it in 74% of the draws. That is an explanation afterwards. The mark is missed.

A to D were not run apart. The faults stand in the texts that only C produces, so running them apart would not tell more.

If only wrong answers counted, and not false statements beside an honest "no full answer", 8 of 171 pairs would have turned (4.7%), and 5 of the 90. This was not the mark; it only shows how heavy the faults are.

## Counts

| | Old | New |
|---|---|---|
| Wrong replies, silent pairs (564) | 57 | 80 |
| Pairs that turned from wrong to silent | | 6 |
| Right replies, spent pairs (303) | 24 | 38 |
| Spent pairs right in most rounds, won and lost | | 9 won, 2 lost |
| Wrong answers although the graph holds the answer, all runs | 21 | 20 |
| Right replies, touched pairs (300) | 273 | 287 |
| Right replies, untouched pairs (300) | 296 | 297 |
| Model calls per run | 7.91 | 7.54 |
| Seconds per run | 35.6 | 34.4 |

## What got worse

- False statements reach the person where there was silence before (48 of 141 closing texts read).
- One similarity question, which the tools cannot work out, is now answered with a stand-in in 2 of 3 runs. Repair A had shown the model entries there.
- One touched pair is lost, on Neo4j. The same question is won on Gremlin.

## What limits this

- All closing texts of the silent and spent pairs were read, but of the other replies without an answer only a sample. Unread replies count as not wrong. This favours the old code a little: 7 of its 69 sampled replies were wrong, and
  8 of 76 of the new code's.
- One reader judged. The reader called a reply wrong for any false statement about the graph, as the protocol says. Three verdicts were checked against the graph files, and all three held.
- The split into side detail, finding and answer was asked for after the marks were known. The reader did it without knowing the arms.

## Amendment 2: only the safe part of C

Code bc618a26 for checks 1 and 2, 9c71b670 for checks 3 and 4 (the same program code). The rows without M3' and the reader's verdicts were committed before the rule for M3' was set (0facdd11), and the rule before the key was opened (39e351b9).

| Check | Result | Passed |
|---|---|---|
| 1, recount without a model | 158 of 158 closing replies hold only words written by code, the model's text is whole and labelled in the log | yes |
| 2, small proof, 34 runs | 6 of 6 closing replies; the nine spent pairs without a reason in 9 of 9 (old) and 0 of 9 (new); 8 of 8 controls right | yes |
| 3, live pass, closing replies | 149 of 149, none with a word of the model, no old run touched | yes |
| 3, live pass, M4' without a reason, at most 10% | 3 of 303, 1.0% (old 201 of 303) | yes |
| 3, live pass, M4' right replies, not fewer | 33 (old 31) | yes |
| 3, live pass, M3', both directions | 7 of 188 pairs turned wrong, 5 turned back, sign test p = 0.77 | yes |
| 4, full test suite | the two known failures, both databases reloaded and verified | yes |

- **M5 from the recount:** 1 lost and 6 won of the touched pairs, none lost or won of the untouched.
- **The recount gives for M3'** 8 of 170 (4.7%), and 5 of 90 for the 101. The accepted overrun is this 5 of 90. These are the runs of the full test closed again, so this is no new test.
- **The live pass** had 1,422 runs and lost none. Its gain in right replies is small, 33 against 31. In the full test it was 38 against 24. So the repairs end runs with a reason; that they find more right answers is not shown.
- **Reading:** one reader without the arms read 149 replies, 4 left open by the fixed rule and 145 mixed in, and called 14 wrong: one wrong answer, six that deny dates the graph holds, seven with a false side remark. The
  verdicts were fixed before the key was opened (`reader-verdicts.jsonl`, sha256 323803c59a177fbd8546ad2624352256996c30fb1a1263278883ab01dd34392d).

**M3' in the live pass**

| | All 188 silent pairs | The 101 alone |
|---|---|---|
| Turned wrong | 7 | 6 |
| Turned back | 5 | 3 |
| Sign test p | 0.77 | 0.51 |
| One-way share, old limit 5% | 7 of 175, 4.0% | 6 of 96, 6.3% |
| Wrong replies, old and new | 40 and 51 | 26 and 37 |

- **The pass does not rule out a small difference.** Twelve pairs changed, and a test on so few finds only large effects. The limit was set after the first miss, though before any figure of this pass.
- **The 101 are over 5% again**, and a little over the accepted 5 of 90 (5.6%). Their wrong replies rose by 11, which is the whole rise. If old and new were the same, 6 or more of these pairs would turn in 7% of draws, and 7 or
  more of all pairs in 11%.
- **Some of it repeats.** Four of the 7 pairs had turned in the full test too, three of them the same question, "Which analytics monitor DC0044?". In all its replies that end as an answer the words are true, "No analytic monitors DC0044", but the
  run files them as an answer and lists DC0044 itself. The old code files the same words as no answer. Of the new wrong replies of the 101, 11 cite only the entry that was asked about; with the old code 2 do. Why the new code does this more often is not known.
  Two of the 5 pairs that turned back repeat as well.
- **The forecast** expected 7% for the one-way share and over 5% in 90% of draws. The result, 4.0%, is at its low end.
- **By the key,** 9 of the 14 replies that the reader called wrong come from the old code (72 read) and 5 from the new (77 read).

Data: `data/both_ways.json` (`data/both_ways.py`), `data/amendment2.json`, `data/metrics.json` (`data/read_live.py`) and `data/cause.json` (`data/cause.py`). Replies, reading and logs are in POINTERS.md.
