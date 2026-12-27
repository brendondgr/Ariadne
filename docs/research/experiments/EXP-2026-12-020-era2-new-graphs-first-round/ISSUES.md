# ISSUES — EXP-2026-12-020

## 2026-12-27 — known before the first graph was opened
**Impact:** the limits below hold for every figure of this experiment.
**Cause:**
- The same model words the questions, checks them, answers them and reads the answers beyond the tools.
- The rule for questions beyond the tools was tuned on 15 answers from three known graphs. Two faults are known: a
  misleading answer that passed as unchecked (wwc, "Canada 2015"), and a true answer scored wrong (wwc, "the same team
  in both tournaments").
- The check on described questions kept two bad ones on wwc.
- The main 40 follow one link and are easy: Ariadne answers 40 of 40 on all three known graphs. Not tested anywhere:
  three or more steps, two conditions, comparing sets, most or least.
- The branch does not hold Step 12's code.
**Resolution:** not resolved. Found again on a new graph, a case is reported beside the score, which stays.
**Paper implication:** these scores are a health check of the loading command, not a measure of answer quality.
