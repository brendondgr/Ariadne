# ISSUES — EXP-2026-12-027

## 2026-12-29 — Two replays at once removed each other's name file
**Impact:** three look-ups on company seemed changed. No figure was kept from that pass.
**Cause:** the look-up by name reads a link that each process puts in `data/graphs/` and takes away at its end; two processes shared one checkout.
**Resolution:** each arm was replayed alone; nothing is changed.

## 2026-12-29 — A finish that says it is no full answer was lost to its form
**Impact:** 2 of 11 spent pairs still ended without a reason in the first small proof. Nothing counted is affected: the full test had not begun.
**Cause:** X12 checked parts of such a finish that the caller never gets, and only saw it as a call.
**Resolution:** corrected before the full test; see the deviation in PROTOCOL.md.

## 2026-12-29 — Closing texts hold false statements
**Impact:** mark M3' is missed. 48 of 141 closing texts that rule X12 lets the model write hold a false statement; 15 of them would leave a person with a wrong answer.
**Cause:** the text is free, and only its identifiers are checked. Two known sources: entries shown as the first few of a ranked look-up are taken for all there are, and links are read the wrong way round.
**Resolution:** the run stopped and was reported. The operator then decided that the caller gets only words written by code and the model's text goes to the log (Amendment 2, bc618a26).

## 2026-12-29 — The limit of M3' is too tight for the 101
**Impact:** the 101 miss it although no harm is shown there (7 of 90, as many or more by chance in 34% of draws).
**Cause:** whether the model files a true "there is none" as an answer or as no answer changes from run to run, with the old code too. The limit was set without measuring that.
**Resolution:** reported beside the mark. The limit stays as written.

## 2026-12-29 — A true "there is none" is filed as an answer more often with the new code (open)
**Impact:** in the live pass of Amendment 2 the 101 have 37 wrong replies against 26; four of the 7 pairs that turned wrong had turned in the full test too. The words are true where they were read; the reply lists the asked entry as its result.
**Cause:** not known.
**Resolution:** none. The rule for M3' is met, and no further version is made.
