# Step 15: the questions for the two closed graphs

Written 2026-12-30, before openstreetmap or twitter-trolls was opened. Nothing about their content, schema or published example
queries was looked up for it. The command is `scripts/era2_step15_closed.py`; the checker's instructions are
[step-15-closed-graphs-check.md](step-15-closed-graphs-check.md).

## 1. The order, which is fixed

1. These rules, the code, the seeds, the prompts, the model settings and the checker's instructions are committed.
2. The study's code is tagged. Then both graphs are opened, for the first time.
3. The questions are made, checked and sealed. No way of answering has been asked anything on these graphs before that.
4. The ways answer. **No question, known answer or rule changes after any reply has been seen.** A fault found later is
   reported beside the result; it doesn't remove the question.

## 2. What makes the questions

- **Generator:** the one of Step 14, unchanged: `utils/graph_loader/protocol/probes.py` (rules `2026-12-27.1`, seed 20261226), `harder.py`
  and `identify.py`, on Step 6's `utils/specialists/evalset/card_generator.py`. The command refuses to run when one of these files, the
  file of section 4 or a prompt differs from the checksums it holds.
- **Facts and known answers come from code.** Qwen 4.0 35B (`default-model`, thinking high, temperature 0.7) only words them. The same
  model reads, at temperature 0, which kind a question asks for and which plan it means; a question it reads differently is dropped.
- **One dependence, to be said wherever the results stand: the model that words these questions also answers them, in all five ways
  alike.** It favours no way over another. The independent check (section 6) is done by another model.
- Only the half of each graph's entries that the generator calls `tuning` is asked about, as in Step 14.

## 3. How many, per graph

| Line | At most | Expected exit |
|---|---|---|
| Answerable, one link: by identifier, by name, reworded name, link in other words, kind in other words | 40 | `answer` |
| Harder: 4 two steps, 4 one condition, 4 counts | 12 | `answer` |
| Empty: entry and link exist, and there is nothing | 8 | `nothing_found` |
| Not in the graph (section 4) | 6 | `not_in_graph` |

- That is up to 66 per graph and 132 for both. With the 250 on ATT&CK and CAPEC it is up to 382. 14 of 66 (21%) have no answer.
- **Left out:** the generator's kinds "beyond the tools" and "ambiguous". A free query may well do what is beyond Ariadne's typed tools, and
  the runner has no exit for a question back. Its extra line of entries described from a bare name is left out too.
- No question is written to trigger the rule for shortened names or check V11. If neither acts, that is the result.
- One fact may stand in two wordings, because the generator words an entry's link in several ways. `distinct_facts` says how many differ.

## 4. The rule for "not in the graph"

`utils/graph_loader/protocol/absent.py`, rules `2026-12-30.1`. It holds a fixed list of 24 things a person may ask about almost anything,
each with the words by which a graph would name it, other names included. The list was written without knowing the graphs.

- A topic is used only if none of its words stands in the names of kinds, link types or properties, in the card's descriptions, or in a
  value the graph uses as a category.
- An entry is used only if none of these words is in its own values, in those of the entries one link away, or in the values of those links.
- Topics are drawn by seed, one question each, with the kinds of entry in turn, named by identifier and by name in turn.
- The absence is shown by code from the card and the canonical files, which both stores equal. The checker confirms it.

## 5. Known answers

- The canonical files are loaded into both stores and compared item by item, every property included. One difference stops the graph.
- **One link:** read from the store, then fetched again in both stores in another way (by pages of identifiers).
- **All answerable, harder and empty questions:** computed from the canonical files in plain Python, and every link followed once more in each store.
  A condition is checked on the files, because every property was compared.
- A question whose known answer isn't the same in all three places is dropped. If that is more than 5% of a graph's questions, nothing is
  sealed and the owner is asked.

## 6. The independent check

- An Opus or Sonnet agent that sees no reply and no score reads every question against the graph's files, by the fixed instructions.
- Each question gets `ok`, `reword` or `drop`, with a reason from a fixed list.
- **Only a wording is ever repaired,** once. The code takes a new wording only if it names the entry as before; a second agent then reads it. If that one
  doesn't call it `ok`, the question is dropped.
- A wrong known answer, or something that is in the graph after all, is never repaired: the question is dropped. If that happens for more than
  5% of a graph's questions, nothing is sealed and the owner is asked.
- A dropped question isn't replaced, and no kind is filled up from another. (Within the 40, the generator fills a kind that falls short from the
  others, as it did in Step 14.)

## 7. When a graph is small, or lacks something

These rules don't depend on what the graphs turn out to hold.

- **A kind falls short** (no names, no descriptions, no conditions, no topic left): the bank holds what could be made, and `short` says what is missing.
- **Fewer than 30 answerable questions:** the graph stays in with what it has, is marked `few`, and is also shown apart. It is never filled up from the other graph.
- **A step before the questions fails** (reading, card, loading, comparison, tools): the graph is out of the study and the failure is the
  result. Neither Ariadne nor the graph is repaired for it unless the owner decides so, and that is then reported.
- **The model server fails:** the command is run again. Questions that were made once are kept.

## 8. The command

```bash
export ARIADNE_STEP15_HELD_OUT=open          # only after the tag
python3 ~/.cache/ariadne-locks/model_slots.py --chat coordinator --max 32 -- \
  .venv/bin/python scripts/era2_step15_closed.py openstreetmap twitter-trolls
```

It starts each graph's own pair of stores, makes the questions, writes a pack for the checker and stops the pair. Run again with the verdicts
in place, it applies them and seals `docs/evaluation/banks/study-closed-<graph>/`, or asks for the second reading first. The
bank has the format of the study's runner. `--try --out DIR` does the same for an opened graph, outside the banks.

## 9. The try

2026-12-30, on northwind, a graph opened long ago. It is no result; its output was thrown away.

| Line | At most | Made |
|---|---|---|
| Answerable | 40 | 40 |
| Harder | 12 | 12 |
| Empty | 8 | 1 |
| Not in the graph | 6 | 6 |

- **Few empty questions.** The frozen generator takes at most one for each kind of link, and only where some entry has none. A graph with few kinds of
  links, or where nearly every entry has one, gives few. That was known before the closed graphs were opened, and the rule stays: no kind is filled up from another.
- **35 different facts in 59 questions.** One fact stood in up to four wordings. The generator does that by design; `distinct_facts` reports it.
- **Checks:** all known answers were the same in the files and in both stores. One question was dropped as a repeat and five because the wording didn't say which entry it
  means. An independent agent read 17 of the 59: 14 were fine and 3 were worded the wrong way round. A second agent found the 3 new wordings right.
- The runner's own reader and scorer took all 59 questions.
