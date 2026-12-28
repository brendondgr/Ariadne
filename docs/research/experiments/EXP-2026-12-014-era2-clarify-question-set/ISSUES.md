# ISSUES — EXP-2026-12-014

## 2026-12-27 — The operator's first read was made under a wrong explanation, and does not pass
**Impact:** 12 of 20 against a bar of 18. EXP-2026-12-016 does not start.
**Cause:** the choices were read as two answers, not as two entries. The page's introduction did ask "which entry you
think is meant", but it did not say that the entries are different things with different results.
**Resolution:** recorded as it is (`data/operator-read-1.json`); not dropped, no bar moved, no question changed. A second
draw by the same rule (`era2_step12_set.py sheet --draw 2`) is prepared: no question and no name of the first, the
number of results beside each entry, and a clearer explanation. It is not posted; whether it is read is the operator's
decision.
**Paper implication:** if a second read is used, both are reported, the first as not passed.

## 2026-12-26 — A blind reader ran another reader's script
**Impact:** `data/blind/read-02.json` and `read-03.json` were written a second time.
**Cause:** the readers shared a scratch folder and used the same file name; the script that ran held its author's own answers.
**Resolution:** a fresh Sonnet 5.6 reader, alone in a folder with only these two sheets, read all 80 questions again
(`data/blind/fresh-02.json`, `fresh-03.json`). 77 of 80 are the same in link and entry. The other 3 have the same link
and are H questions, where the entry is not a criterion: `CL-a6f4dc865748`, `CL-a8e311fa7b10` and `CL-a4c720353759`
("What software does Evilnum use?"). The first reader said `cannot_tell`; the fresh one took the only kind of entry
the verb fits, which is the entry meant. On all 59 S, P1, P2 and N questions the fresh reader agrees with the
intention. No question enters or leaves the set.
**Paper implication:** none.

## 2026-12-26 — The link check was added after the wording
**Impact:** one development question dropped by it.
**Cause:** the protocol first asked the blind reader only which entry is meant.
**Resolution:** added before any blind reading, and said so in `PROTOCOL.md`.
**Paper implication:** none.
