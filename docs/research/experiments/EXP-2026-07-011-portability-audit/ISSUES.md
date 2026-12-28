# ISSUES — EXP-2026-07-011

## 2026-11-20 — The Gremlin builder pointer re-hashed: CWE seeds are no longer foreign
**Cause:** EXP-2026-11-018 widened `_seeds_are_foreign` in `utils/specialists/gremlin/builder.py` to check every vertex id a walk seed could name (`_walk_candidate_ids`), so a `CWE-<n>` seed is recognised as `cwe:<n>`. A helper body changed; no template literal was added or removed.
**Resolution:** the row was re-hashed: 80068 bytes, `sha256:fd4a6e2858ff…`. `derive_templates.py` re-run today: 30 distinct / 20 exercised, gremlin 15 literals, unchanged.
**Impact:** none on the recorded counts.

## 2026-11-18 — Both builder pointers re-hashed again: `typed_step` adds one template identifier (29 → 30)
**Impact:** the distinct count moves from 29 to 30 (Cypher 20 → 21 literals, Gremlin 14 → 15, shared 5 → 6). Exercised by the banks: 20, unchanged. `distinct_query_template_identifiers_current` is now 30, and 29 is moved to `withdrawn`.
**Cause:** era 2 Step 8, part 2 (67607f55, EXP-2026-11-015) added `_typed_step` to both builders. It executes a typed plan step (anchor ids, relation, direction, target) ahead of the template ladder and runs only when a step is present. It is generic: it names no graph, label or relation. The entry below was written at a695b869, before this commit. Its "no template literal added" held then, but not after 67607f55, and the pointers were not re-hashed at that commit.
**Resolution:** both rows re-hashed (Cypher 83363 bytes, `sha256:5d8dccb9c1eb…`; Gremlin 79433 bytes, `sha256:5eb0944635c4…`). `derive_templates.py` was re-run today.
**Paper implication:** C-010's "the dataset-specific surface is bounded" is unchanged, because the new identifier is not dataset-specific. Any count of template identifiers quoted from this audit is 30 on the tree from 67607f55 on.

## 2026-11-18 — Both builder pointers re-hashed: the text reads moved out
**Impact:** none on the 29 distinct / 20 exercised counts. `derive_templates.py` re-run today gives Cypher 20 and Gremlin 14 template literals, unchanged.
**Cause:** era 2 Step 8 (EXP-2026-11-015) replaced the builders' 17 reads of `task.text` with reads of `task.signals`, computed once at task creation. No template literal was added or removed.
**Resolution:** both rows re-hashed: Cypher 78252 bytes, `sha256:5e4ac15baf82…`; Gremlin 74600 bytes, `sha256:53e4f5a01c28…`.
**Paper implication:** none.

## 2026-11-16 — The Gremlin builder pointer re-hashed (third time)
**Impact:** none. The template-literal count is unchanged at 14, and no figure moves.
**Cause:** 5d1b93e2, era 2 Step 4's walk fix, added a `_walk_hops` helper to `utils/specialists/gremlin/builder.py` and changed the interpolation inside one existing template literal (`.times(...)`).
**Resolution:** the row was re-hashed: 74453 bytes, `sha256:624ed49e24f1…`.
**Paper implication:** none.

## 2026-08-06 — Recorded as an experiment despite being an audit

**Impact:** `metrics.primary` is null and no metric here was measured against
gold. A reader scanning `INDEX.md` will see this row with an em-dash where every
other row has a score.

**Cause:** Deliberate. The portability claim needs a traceable ID like any other
claim, but assigning it a primary metric would misrepresent a code reading as a
measurement.

**Resolution:** Not a defect. Documented so the empty metric column is read as
honesty rather than an omission.

## 2026-08-04 — The template count was corrected after this audit

**Impact:** The audit was written against "17 Cypher and 11 Gremlin templates",
which reads as 28 distinct templates.

**Cause:** Those are per-builder counts. `describe`, `describe_by_name`, and
`expand` are declared in **both** builders.

**Resolution:** The true figure is **25 distinct template identifiers, of which
19 are exercised by the 120-question bank**. This folder records 25/19.
Additionally: 15 of 17 Cypher and 9 of 11 Gremlin templates are reachable from
`build()`, one each only from `expand()`, and one each (`node_lookup`,
`capec_lookup`) is **unreachable**.

**Paper implication:** Quote 25, not 28. Two templates are dead code and should
not be counted as capability.

## 2026-09-09 — The headline counts went stale without an amendment, and the pointer with them

**Impact:** For five weeks (2026-08-09 → 2026-09-09) this record asserted
25 distinct / 19 exercised while the script it cites as the derivation printed
first 25/19 on a tree that had already grown, then (after `b72eb23`,
2026-08-31) 29/20. The pointer hash for `derive_templates.py` failed from
2026-08-31.

**Cause:** The count is a property of the live builders, and the record had no
mechanism to notice the builders changing. `EXP-2026-08-001` added four
templates on 2026-08-09 and did not touch this folder.

**Resolution:** 25/19 withdrawn, 29/20 recorded from the script's output
(RESULTS A-1); the script and its five inputs are now hashed so the next
drift fails the validator instead of going unnoticed. The
`mitre_specific_templates` figure (19) is kept as the audit's classification;
the same rule applied today gives 18 literal (20 with the f-string pair), which
is recorded in `data/metrics.json` but not promoted, because the script does
not print it.

**Also unrecoverable:** the exact tree the audit prose was written against on
2026-07-26 — the 17 + 11 per-builder counts in `portability.md` predate the
2026-08-04 reconciliation and were never mechanically derived.

**Paper implication:** Quote 29 distinct / 19 builder templates exercised and
say "as of `e7ee893`"; re-run the script before quoting anything.

## 2026-09-12 — Both builder pointers went stale again; the counts did not move

**Impact:** none on any recorded number. The 29 distinct / 20 exercised figures
this experiment publishes were re-derived and are unchanged, as were the
per-builder splits (20 Cypher, 14 Gremlin, 5 shared).

**Cause:** the rows pinned `3861e784`. Two commits have changed a builder since:
`c43e7ae6`, which verified each repair mechanism on its own slice and fixed the
two the check found broken, touched both files; `a8fb13b3`, which routes each hop
to the store that can express it and gives a CAPEC node a name, touched the
Gremlin builder. This is the drift the 2026-09-09 hashing was installed to
catch, working as intended.

**Resolution:** `docs/plans/robustness/_overnight/derive_templates.py` re-run
before touching the rows — 29 distinct, 20 exercised, `cypher_count` 20,
`gremlin_count` 14, five shared names, ten declared but not exercised. Both
pointers re-hashed at `a8fb13b3` with the superseded hashes kept inline. No
repair in this series has added a template literal, which is why the count has
survived six changes to these files.

**Standing note:** these two rows pin live source files under active repair, so
they will drift again. The row text now says which commit each hash was taken
at, so the next mismatch can be read against a commit rather than a date.

## 2026-09-12 (second) — Gremlin builder re-hashed again; 29/20 unchanged

**Impact:** none. Both figures re-derive to the same values.

**Cause:** `EXP-2026-09-018`'s close-out step 1 (I-16) made
`CONTAINMENT_EDGE_BY_CONTAINER`, `MEMBERSHIP_ALIASES` and `CONTAINER_LABELS`
public in `utils/specialists/gremlin/builder.py` so `utils/synthesis/composer.py`
could import the containment alias list rather than keep a second copy of it.
The private names remain as aliases, so no call site changed.

**Resolution:** re-hashed (69599 → 70044 bytes), superseded hash kept in the
row. `derive_templates.py` re-run: 14 gremlin template literals, 29 distinct
across both builders, 20 exercised — identical to every previous derivation.
The change adds no `QueryDraft(template=…)` literal, which is what this row
exists to detect.

## 2026-11-15 — Builder pointers re-hashed; the template counts re-derived and unchanged
**Impact:** None. Both builders were edited by later commits (last 37a8c755, 2026-09-15). `derive_templates.py`, re-run on 2026-11-15, still prints 29 distinct template identifiers, 20 exercised (cypher 20 literals, gremlin 14), as the record states.
**Cause:** The artifact changed after the pointer was recorded; `make validate-research` flagged the hash.
**Resolution:** Both rows in `data/POINTERS.md` re-hashed, each with the previous hash in its note.

## 2026-11-20 — builder pointers re-hashed after Step 9 Phase D
**Impact:** none on this audit's figures. The template literals the derivation counts are
unchanged.
**Cause:** Era 2 Step 9 Phase D (commit cfe3e8dd) moved the typed-step walk compilation out of
both builders into `cypher/compile.py` and `gremlin/compile.py`. EXP-2026-11-021 proved the
generated query text byte-identical on 1,121 recorded steps. Only `_typed_step`'s body changed.
**Resolution:** both rows re-hashed to the current files.
**Paper implication:** none.

## 2026-12-27 — builder pointers re-hashed after Step 9 Phase G
**Impact:** None on the stored figures: the diff adds or removes no template literal.
**Cause:** Commit 11ad5066 (2026-11-20) added a branch for the operator algebra and a switched filter rule to both builders after the last re-hash.
**Resolution:** Both rows re-hashed to the current files, each with the previous hash in its note.
**Paper implication:** None.
