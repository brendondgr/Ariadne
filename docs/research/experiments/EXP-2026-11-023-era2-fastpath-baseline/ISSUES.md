# ISSUES — EXP-2026-11-023

Bugs, anomalies, aborted runs, and gotchas. Also the honest record of anything
the manifest could not capture: unrecorded seeds, an unknown commit, a dirty
tree at run time. An empty file is fine; a missing one is not.

<!-- Entry template — newest first:

## YYYY-MM-DD — <one-line summary>
**Impact:** what this changes about the reported numbers (e.g. "seed 3 excluded; n=4 not 5 for this cell").
**Cause:** the mechanism, if known.
**Resolution:** what was done. "Not resolved" is a valid answer.
**Paper implication:** what must be stated in the paper because of this.

-->

## 2026-11-25 — Amendment 1: the relation label on the reworded bank uses the reference's own relations
**Impact:** on the reworded bank, 81 of the 120 gold cases have no relation slot in `slot_gold.json`. The protocol's rule sent every such question with its entity found to L5. After the first labelling pass showed this (T1: 38 of 73 losses in L5), the rule was extended: where the gold has no relation slot, the relations named in the gold question's own reference queries stand in for it (same set: L5; none in the variant: L3; otherwise L4). H5 and H6 are scored with the amended rule. Under the original rule H5 would read 31 of 73 (T1), a miss.
**Cause:** the protocol assumed every gold case carried a relation slot.
**Resolution:** amended before the hand read; dev and Step 6 labels are unaffected.
**Paper implication:** none (engineering baseline).

## 2026-11-25 — a known mislabel: an identifier with the right relation and no rows is labelled L1
**Impact:** when the query names the gold relation and returns nothing, the anchor is in no returned id, so the question is labelled "entity not found". 16 dev and Step 6 questions per configuration (R: 12 Step 6, 4 dev; F0: 11, 4). Two of the 40 hand-read questions were of this kind.
**Cause:** the label reads the entity from the returned ids; the harness does not record the bound anchor when the rewrite stage is off.
**Resolution:** not resolved; counted and reported. The L1 counts on identifier wordings are upper bounds.
**Paper implication:** none.

## 2026-11-25 — the look-up measurements were first run before the captures
**Impact:** none on the captures. `components` reads files only and was run once while debugging the script, before the stores were reloaded. Its output was seen before the captures ran. The protocol's predictions were not changed afterwards.
**Resolution:** it was run again in the recorded chain; the committed `components.json` is from that run.

## 2026-11-25 — the labelling ran on an uncommitted script
**Impact:** none on the captures, which ran on 765e3ea7 unchanged. Two fixes to `era2_fastpath_inventory.py label` came after the captures: a counter key collision that doubled the exact count, and Amendment 1.
**Resolution:** `dirty: true`; the commit that adds this record holds the fixed script.

## 2026-11-25 — the Gremlin store was empty at the start
**Impact:** none on the figures. The machine had restarted; the in-memory Gremlin graph came back with 0 vertices and one live test failed. Both stores were reloaded, the full suite passed (3,333), and both were reloaded again before the captures.
