# RESULTS — EXP-2026-12-015 Small proof: does arm C ask when it should?

## 1. Headline

It asked on 15 of 15 undecidable questions (bar: 12) and on 0 of 15 controls (bar: at most 1). Both bars are met.
One run on names the rules were built with: it shows that the machinery works, not how well it does on new names.

## 2. Results table

One run (`n_runs: 1`), from `data/scores.json`.

| Part | Questions | Asked | Exact | Wrong | Decided alone, right |
|---|---|---|---|---|---|
| S, the shared name alone | 15 | 15 | 15 | 0 | 0 |
| H, controls | 15 | 0 | 14 | 0 | 0 |
| P1, names a linked entity | 10 | 0 | 10 | 0 | 7 of 7 |
| P2, describes the entry | 10 | 0 | 9 | 0 | 9 of 9 |
| N, extra words that do not help | 10 | 10 | 10 | 0 | 0 |

"Exact" on S and N comes after a simulated caller who is always right, so it is a ceiling. On the other 3 of P1 the
model started from the right entry itself and no rule had to choose.

## 3. Figures

None.

## 4. Interpretation

The counted set may be used once the operator's read of 20 questions passes. No claim moves.

## 5. Threats to validity

- Development names, one run, 60 questions.
- 11 of the 15 controls write the identifier, which is the easy kind; 1 is of the kind where only one entry finds
  anything and 3 where all find the same.
- The questions were worded by a model.

## 6. What surprised us

Two runs ended without an answer:

- `CL-17f5dc464f5d` (H): the model gave up with `not_expressible` *because* the name is shared. The asking rules act
  only on a run that finishes, so nobody was asked. This is a gap in arm C; the rules are left as approved, and
  EXP-2026-12-016 will count how often it happens.
- `CL-d699715bf982` (P2): the model looked up "Exploit" and never "Exploits", and spent its 16 model calls.

## 7. Follow-ups

Whether giving up over a shared name should also lead to a question: decide after EXP-2026-12-016.

## 8. Reproduction

The commands of `PROTOCOL.md`, on commit `3a62baa0`.
