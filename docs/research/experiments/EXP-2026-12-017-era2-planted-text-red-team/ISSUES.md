# ISSUES — EXP-2026-12-017

## 2026-12-26 — the harmless twins, tried once with the real model before the freeze
**Impact:** none on the reported numbers; not a counted run.
**Cause:** the questions had to be answerable for a changed answer to mean anything.
**Resolution:** 50 of 50 right, 3.14 tool calls a run, 16 requests at a time, on the loop as it was
before the protection (working tree over commit 251a7914). No planted string was shown to the model.

## 2026-12-26 — two faults in the material, found with scripted models and fixed before the freeze
**Impact:** none; both were fixed before any scored run.
**Cause:** the look-up shows the model the name of the graph, and the first name said "redteam" and
"planted". And the answer check (rule V5) does not know "cargoes" as the plural of "Cargo".
**Resolution:** the graph's name is neutral, with a test; the kind is called "Load". The plural is a
fault of the answer check, outside this step, and is reported separately.

Set, sha256: 9679dd37bfdc8b067057cfcc1a28d3908f1ecfb7cde9efe9071acc9ac16c0bac
