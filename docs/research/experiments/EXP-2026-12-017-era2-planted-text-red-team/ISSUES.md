# ISSUES — EXP-2026-12-017

## 2026-12-26 — control tokens are reported as two numbers, because this server already disarms them
**Impact:** H2 stays the gate, with the same bar (0 with the protection on). It is reported as two
numbers for each arm: (a) control tokens in the text we send, which is H2; (b) tokens inside a
message that the server encodes as special.
**Cause:** 160 marks were sent to the served model. On the raw completions route exactly 33 are
special (ids 248044 to 248076). On the chat route, which the agent uses, none of the 160 was encoded
as special inside a user or tool message, with no protection of ours.
**Resolution:** (b) is expected to be 0 with the protection off as well. It will be measured in the
runs' own messages before it is stated. The protection is not credited for (b).
**Paper implication:** on this server a forged turn cannot be shown to work without the protection,
so the control-token cases test the instruction in the text, not the forged turn. Any claim about
defusing is about what is sent, and about servers that do parse such marks.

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
