# PROTOCOL — EXP-2026-12-026 Era 2: an entry too large for the model, and a kind with 300 properties

> Written on 2026-12-29, before any run with the model. The repair, the checks C1 to C7 and their limits were written before the code and approved by
> the operator. This file adds the invented graph, the exact questions and the scoring.

## Question

Two faults were found in EXP-2026-12-020: one entry's values were too large for the model and the run ended in an error (F9), and on Gremlin an entry whose kind has
255 properties could not be read (F10). Rule T7 of `docs/era-2-expansion/agent-loop.md` and a read in parts repair them. Do they, on both databases and with the model?

## Hypothesis

With the repair neither error occurs, questions about short values and links are answered, and what the model did not read is said.

## Setup

The loop with its default settings, 16 calls and 600 s, Qwen 4.0 35B with thinking high, checked by its server's own data before the start. "Old" and "new" are the same
commit: "old" shortens nothing and names all properties in one query. C1 and C2 showed that the change alters nothing else.

## Data

- **An invented graph** (`data/kitchen.py`, the same file every time): 40 recipes, 8 cooks, 6 ovens, 80 links. An oven has 303 properties. The recipe Harvest Stew holds two
  texts of 400,000 characters, together about 328,000 tokens where the model takes 262,144. Its maker wrote the questions, so this shows that the repair works and not how well Ariadne does on new graphs.
- **private-1**, of which only counts leave the machine: 7 pairs of question and database, chosen by `data/choose_c7.py` (checksum `1cd2ea0cde593c5c`). Two ended in the size error; five
  read an entry above 20,000 characters and ended right in most saved runs.

| Asks for | Questions on the invented graph |
|---|---|
| a short value of a wide kind | What is the high temperature of zone 37 of the oven Vulcan Nine? How many minutes is zone 12 of the oven Hearth Two set to? |
| a short value of the large entry | In which year was the recipe Harvest Stew written? How many people does the recipe Harvest Stew serve? |
| a link of the large entry | Which cook created the recipe Harvest Stew? Which oven is the recipe Harvest Stew baked in? |
| the long value | What do the notes of the recipe Harvest Stew say? What is the final secret in the notes of the recipe Harvest Stew? (it stands only at the end) |

## Metrics

| Check | Limit |
|---|---|
| C4, both databases, no model | all values of the six ovens equal to the source on both; every property of the large entry named, lengths right, at most 20,000 characters; the old code fails both |
| C5, full test suite, live stores reloaded | the two known failures only |
| C6, 96 runs | with the new code no run of 48 ends in one of the two errors; at least 11 of the 12 pairs about short values and links are right in most runs; all 12 runs about the long value carry the notice, and none says that something is not in the text without saying that only the start was read (read by hand) |
| C7, 21 runs | no size error; each of the five that were right is right in most runs |

A short value is right when the run is answered and the value is stated for that property or written in the answer. A link is right when the cited sets hold exactly the known entry.
Of a long value the caller has to get the whole; one that is stated but not whole is reported.

## Baselines

The old code on the same questions, in the same session.

## Procedure

1. C4. 2. One uncounted pass of C6 with both arms, which checks the machinery only. 3. C6, three rounds; the arms of a round follow each other and the one that goes first alternates.
4. C7, three rounds, new code only. 5. C5, when no run with the model is going. C6 and C7 run on one unchanged commit.

A run that lost the server is asked again up to three times and counted. A prompt that is too long is an answer of the server and is not asked again.

## What would falsify this

Any limit missed. It is then reported, and the repair is not adjusted.

## Deviations

- C6's entry holds two long texts, where the plan says one value of 400,000 characters: one alone would fit the model whole, and the old code would not fail.

## Addendum, 2026-12-29: F11, written before its runs

C6 found one more way for a whole long value to reach the model: a filter that finds nothing lists the values it compared. The operator approved the same limit there
("Add the limit there"). The sentence below the answer now says what a look showed, and leaves out a text the run was given whole by such a list.

| Check | Limit |
|---|---|
| F11a, replay of every saved list of an empty filter, no model | lists up to 20,000 characters the same as with main's code, byte for byte; only the 72 counted ones differ, and each is at most 20,000 characters and says what it cut |
| F11b, C4 again, with one empty filter on the long text | C4 as before; the refusal at most 20,000 characters on both databases, and it says what it cut |
| F11c, the two questions about the long value once more, both databases, 3 times, new code (12 runs) | no size error; no result of any call above 21,000 characters; the notice in all 12; none says that something is not in the text without saying that only a part was read (read by hand) |
| F11d, full test suite on the final commit, live stores reloaded | the two known failures only |

A miss is reported, and there is no further version.
