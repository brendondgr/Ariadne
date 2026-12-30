# Study questions, ATT&CK and CAPEC together (60) — SEALED

**This set is sealed until Phase G of Era 2 Step 15 has run. Nobody who builds or tunes a way of answering may read it.** That
covers `bank.json` and the shapes in `scripts/era2_step15_cross_questions.py`. The only reader before the run is the agent
that checks the wordings. Report counts, never a question or an answer.

- **The join.** CAPEC records which ATT&CK techniques a pattern matches: 271 matches, of which 256 have both ends in the
  loaded graphs. The other 15 name techniques that ATT&CK has retired; no question passes through them. ATT&CK v19.0 names
  CAPEC ids only on 36 retired techniques, so it adds nothing.
- **Every question needs both graphs.** CAPEC holds the join and the technique names, so no question stops at those: each also
  needs something only ATT&CK holds. The script answers every question from either source alone and must fail; the result is in
  `one_source_suffices` (empty for all 60). It also counts as failing if a pattern's name leads to its technique in ATT&CK.
- **Links of the starting entry.** `links` (and `start_links`, the same value) counts all its links in its own graph; `start_band` is few (1-10), medium
  (11-40) or many (41 and more).
- The answers count recorded links and matches only, with no roll-up from sub-technique to parent. They were computed in
  plain Python from the files the graphs are loaded from, and the join was compared with the raw sources.
- `uv run python scripts/era2_step15_cross_questions.py check` repeats every check and prints counts only.

The format is that of `study-2026-12-29-attack`, with `dataset` "attack+capec", a `dataset` and `links` for each named entry,
a `dataset` for each answer entry, and the fields named above.
