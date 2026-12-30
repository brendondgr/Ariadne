# ISSUES — EXP-2026-12-028

## 2026-12-30 — The network to the model dropped in the main run
**Impact:** 2,206 of 5,430 runs were lost and made again once. Seconds of the main run are not usable.
**Cause:** the link to the model server; not known further.
**Resolution:** the one repeat that the rules allow. No run is lost after it.

## 2026-12-30 — The first sitting left no record of its length
**Impact:** the study's own report says "5430 runs in 115.8 minutes". That is the second sitting alone, with 2,206 runs. By the time stamps the good runs of the first went from 02:28 to 03:13.
**Cause:** the runner writes a sitting's line when it ends in order, and the first broke off.
**Resolution:** none needed; no figure here uses it.

## 2026-12-30 — The scorer calls right replies wrong
**Impact:** 82 of 132 misses that were read, with a known answer and scored wrong or partly right, are right by the readers. No gate changes when this is corrected for all ways alike.
**Cause:** a list or a number is read from the cited results only, never from the sentence.
**Resolution:** reported beside the result. The scorer stays as frozen (Q69).

## 2026-12-30 — Four replies of the two-database test were not in its audit
**Impact:** four replies, called wrong by the blind reader of refusals, were still open when the audit's packet was drawn. They keep that reader's verdict.
**Cause:** the packet was made before those verdicts were read in.
**Resolution:** none; `data/audit.py` draws the packet again and checks that it is the same.

## 2026-12-30 — The verdicts of the pass without the shortened-name rule were missing at first
**Impact:** the first version of this record left eight of its nine replies open. Read blind, all eight are right refusals.
**Cause:** the verdict file was made only after the record was first committed.
**Resolution:** `data/measure.py` reads the file; RESULTS.md, A-1.

## 2026-12-30 — The title of the main run's report is wrong
**Impact:** none on figures. The report of the main run is headed "one question over two graphs, three layouts".
**Cause:** `utils/study/analysis.py` takes the number of links of the starting entry for a sign of the two-database test, and the questions of the closed graphs hold that field too.
**Resolution:** not changed, because the code is frozen.

## 2026-12-30 — This protocol was written after the runs
**Impact:** the rules themselves were fixed and committed before; see the note at the top of PROTOCOL.md.
**Cause:** the record was opened when the study's phases had ended.
**Resolution:** later decisions are listed under Deviations.
