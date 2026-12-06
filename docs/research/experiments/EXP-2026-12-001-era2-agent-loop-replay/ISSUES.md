# ISSUES — EXP-2026-12-001

## 2026-12-06 — the protocol file was written after exploratory replays
**Impact:** none on the bars, which were fixed in the Step 11 plan before any replay. The recorded run is the sixth replay; the first five were used to find tool gaps.
**Cause:** the replay script and the tools were being built.
**Resolution:** stated at the top of PROTOCOL.md. The exploratory outputs are not kept.
**Paper implication:** none.

## 2026-12-06 — three tool gaps found and fixed before the recorded run
**Impact:** replay gold coverage across the exploratory runs, anchor by `resolve_entity` with the ladder: 0.24 (first), 0.7724, 0.7988, 0.8939.
**Cause:** (1) `filter` validated its arguments and then refused; (2) nothing returned an entity's property values; (3) a value that is not a name or id (a taxonomy entry's own number) could not start a plan; (4) with the ladder on, a written id was not passed to it, and an analyst-facing id was not translated to the store's id for `expand` and `describe`.
**Resolution:** `filter` runs (exact, every member read, members with no value counted); `describe` of an entity returns its properties; `resolve_entity` with a label falls back to an exact property-value match in the store; ids are translated behind the ladder switch. Tests in `utils/agent/tests/test_tools.py` and `test_tools_live.py`.
**Paper implication:** none.

## 2026-12-06 — two checks do not pass as written
**Impact:** coverage is 0.033 above the ±0.02 band; "same sets as authored" holds on 123 of 284.
**Cause:** the saved authored answers are composed text (bounded lists, context entities), not the plans' full sets.
**Resolution:** not relaxed. Both are reported as they came out, with exactness against the bank's gold beside them (227 of 232).
**Paper implication:** quote the replay against the bank's gold, not against the saved answers.

## 2026-12-06 — dirty tree
**Impact:** none known. `tree.txt` in the run directory lists the uncommitted files; they are committed with this record.
**Cause:** the run precedes its commit.
**Resolution:** recorded.
**Paper implication:** none.

## 2026-12-06 — the script's translation table is specific to these graphs
**Impact:** the replay cannot be pointed at another graph without a new table.
**Cause:** the bank names predicates in the source vocabulary; the card names relations.
**Resolution:** not resolved; it is test scaffolding, not agent code.
**Paper implication:** none.
