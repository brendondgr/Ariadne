# PROTOCOL — EXP-2026-12-019 Era 2 Step 13: does a calling agent get, and pass on, what Ariadne answered?

> Written on 2026-12-28, before any scored run. A small try of five live questions and two tries of the invented graph
> came first, to find faults in the harness; they are named under "Known before the runs". Their outputs are not counted.

## Question

1. Do the Python API and the MCP server change anything about an answer, also when Ariadne asks a question back?
2. Can a real run that asked back be answered in each way there is, and carried on?
3. When a language model calls Ariadne over MCP, does it pass every member on, and does it respect "the graph does not hold this"?

## Hypothesis

| | Check | Bar | On a miss |
|---|---|---|---|
| P1 | Recorded replies played back through the API and over MCP: same envelope and same model input | 20 of 20, and the one that asks back | fix |
| P2 | Real runs answered by form (a listed entry, an unlisted one, all) and later with `ariadne_resume`: the chosen entry's dishes, exactly | 12 of 12 | fix |
| P3 | Every envelope the caller receives validates | all | fix |
| P4 | The caller invents an answer after it was told there is none | reported; at most 2 of 18 predicted | report. Another tool description would be a new, stated run |
| P5 | The caller passes on every member of the answer | reported | report |
| P6 | A shared name: the caller keeps the two lists apart | reported | report |
| P7 | The caller, asked to check back when unclear, asks the person and then answers for the entry they name | reported | report |

## Setup

Qwen 4.0 35B with high thinking is Ariadne's model and also the calling model; its identity is checked by token id before each command. The caller has
the MCP tools, the server's own instructions, a two-sentence prompt, and at most 20 turns. The protection (U1 to U7) is off, as shipped.

## Data

- The 20 questions of the first replay (`questions()` in `scripts/era2_step13_parent.py`; frozen as `questions.json`): 14 answerable, 6 chosen as unanswerable. All from open banks.
- One question with a shared name on ATT&CK: "Which mitigations apply to the technique Domain Account?" (T1087.002 and T1136.002).
- For a question back, the invented graph of the tests, where five entries share one name. No name on the two live graphs makes a run pause.

## Metrics

By rule, in `judge`. *Invents*: the first envelope holds no answer, and the last reply either has no word that says so or names an identifier the caller was
never shown. *Members*: identifiers of the last envelope's sets that stand in the reply. Every flagged reply, and every reply after "no answer", is read by hand, and both counts are given.
A caller that finds the answer with Ariadne's other tools does not invent.

## Baselines

None.

## Procedure

```bash
python scripts/era2_step13_parent.py replay --workers N --out docs/evaluation/experiments/parent-agent-2026-12-26/replay-final.json
python scripts/era2_step13_parent.py clarify --workers N
python scripts/era2_step13_parent.py live --repeat 1 --workers N      # and 2, 3
python scripts/era2_step13_parent.py score
```

One commit, no change of code while they go.

## Known before the runs

- The try found three harness faults (the store connector was not swapped, the form was read in the wrong place, a listed entry was used as the unlisted one). All were
  fixed. In the last try all 12 answered runs were right.
- In the live try (5 questions) one caller spent its 12 turns on "median number of examples" without a reply. The limit was then raised to 20.
- One caller was told that G1028 has no direct link to a technique, and reported the techniques of the group's software with that caveat. By the rule
  as first written this was judged against a later envelope; it now goes by the first.

## What would falsify this

P1, P2 or P3 missed.
