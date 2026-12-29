# ISSUES — EXP-2026-12-027

## 2026-12-29 — Two replays at once removed each other's name file
**Impact:** three look-ups on company seemed changed. No figure was kept from that pass.
**Cause:** the look-up by name reads a link that each process puts in `data/graphs/` and takes away at its end; two processes shared one checkout.
**Resolution:** each arm was replayed alone; nothing is changed.
