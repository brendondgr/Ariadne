# Open questions — answered

Questions from `OPEN_QUESTIONS.md` that have been answered, moved here verbatim with the date
and the experiment or decision that answered them. Append-only.

Entries made before 2026-11-10 are kept privately, outside this repository (see [`../../AGENTS.md`](../../AGENTS.md)).

### Q68 — One question over two databases, without Ariadne

**Opened 2026-12-30** by `EXP-2026-12-028`.
- **Known:** Ariadne answers 60 questions over ATT&CK and CAPEC about as well from two databases as from one merged database, by the deciding rule.
- **Not known:** whether the same model, writing its own Cypher and Gremlin, can do the same. No such way was run.

**To settle:** the same questions with a free query tool for each database and the same way to carry entries over.

**ANSWERED 2026-12-30** by `EXP-2026-12-029`. The model can do it: with Cypher, Gremlin and the same `join` tool it is right in 84.4% of runs as scored and 87.8% after a blind reading, Ariadne in 91.7% and 93.3%. The difference is +7.2 points
(+1.1 to +13.3) and +5.6 (-0.6 to +11.7), and the mark asked for both intervals above 0. So it is not shown that Ariadne is needed. That is no evidence that there is no lead; what is left is Q70.
