# PROTOCOL — EXP-2026-12-016 Does asking help, and does Ariadne ask only when it must? (Era 2 Step 12, Phase E)

Written 2026-12-26, before any question of the counted set was put to any system. The run starts only after the
operator has accepted at least 18 of the 20 questions read for EXP-2026-12-014.

## Question

When a name belongs to several entries, does asking the caller give right answers where the loop gives wrong ones
today, without needless questions and without harm to questions that have one reading? And is Ariadne right when it
decides alone?

## Hypothesis

From the plan, § 5 Phase E, written before the rules were tried on these names: arm C asks on at most 0.02 of U and at
least 0.85 of S; C is exact on 0.85 to 0.95 of S; A is exact on under 0.05 of S; B is confidently wrong on under 0.10
of S; D asks on more than 0.10 of U.

## Setup

| Arm | Behaviour | Runs | Questions a run |
|---|---|---|---|
| A | never asks: the loop as shipped, asking off | 5 | 694 |
| B | never asks, shared-name rules on: abstains and shows every reading | 3 | 694 |
| C | asks by the rules, decides alone where the question allows it | 5 | 694 |
| D | asks whenever readings differ, also between the first four ranked entries, and the model may ask freely | 3 | 694 |
| C0 | C that never decides alone from a link or a description | 5 | 122 (P1, P2, N) |

- One commit for all runs, checked per run. 16 model calls and 600 seconds, stated by each run and read back from its log.
- Qwen 4.0 35B (`qwen40-35b`, `:9090`), thinking high, look-up ladder on. As many questions at once as the slot helper
  grants (64, 32 or 18), recorded per run, as is the machine's load at the start and end.
- Order: `era2_step12.py queue`. Every round starts with another arm.
- Each run refuses to start unless the stores hold 4,369 and 6,374 entries and the served model is the registered one.
- **The simulated caller** knows which entry is meant. It picks that entry's option, or types its identifier if it is
  not offered ("not offered"). On a question with one reading it picks the option whose result is the answer, else the
  option for the known entry, else types the entry's identifier, else "All of them". It is always right, so every gain
  from asking is a ceiling.
- C0 and D exist only in the measuring script. In D the caller's reply to a question the model wrote is passed to the
  rules, which the shipped code never needs, because there the model cannot ask.

## Data

`data/items.json`: the 335 counted questions of EXP-2026-12-014 (S 93, H 80, P1 56, P2 38, N 28, L 40), and U, the 359
one-reading questions of the held-out set opened in EXP-2026-12-009. U has been read before; the others have not.
No sealed bank is used.

## Metrics

Per run, then the mean over runs. Intervals: 95%, 2,000 draws, resampling **names**, because several questions share one.

- **Asked:** the run paused with at least one question.
- **Exact:** answered, and the cited entries are exactly the meant entry's result (Step 11's scorer; on the saved loop
  runs of EXP-2026-12-009 both give the same verdict on all 359 questions).
- **Confidently wrong:** answered and not exact. An answer that holds several readings counts here; "every reading, each
  named" is counted beside it.
- **Own choice:** the run chose one entry by a link or a description and says so. Right when it is the meant entry.
- **Guessing:** one entry picked at random among those that find something, by calculation: wrong on 0.5036 of S.

| Gate | Bar | If missed |
|---|---|---|
| G1 | C asks on at most 0.10 of U, and of H | the switch stays off |
| G2 | C confidently wrong on S at most half of guessing, and at most half of arm A | the switch stays off |
| G3 | C exact on at least 0.85 of S | the switch stays off |
| G4 | C exact on U at most 0.02 below A | the switch stays off |
| G5 | the crash tests (rules C1 to C7) pass on the measured commit | no measurement |
| G6 | runs of A and B that asked: 0 | no measurement |
| G7 | at least 0.95 of C's own choices on P1 and P2 right | deciding alone is switched off (only the model's part, if only that part misses) |
| G8 | C makes its own choice on at most 0.05 of S and N | the same |
| G9 | C makes its own choice on at least 0.60 of P1 and P2 | the operator decides |

Bars are not moved after the fact. Also reported: "not offered", questions saved by deciding alone (C0 minus C), runs
that gave up without a result although a name was shared (seen once in EXP-2026-12-015), L, model calls, and time.

**Time per question:** median, 95th percentile and longest, model calls, and how many runs ended on either limit. The
simulated caller answers at once, so no waiting for a person is in these figures. The machine carries other work; times
are given with its load and are not a clean speed figure.

## Baselines

Arm A is the shipped loop. Guessing is the reference without a model. Both see the same questions.

## Procedure

```bash
E=docs/research/experiments/EXP-2026-12-016-era2-clarify-measurement
uv run python scripts/era2_step12.py queue --set $E/data/items.json --out $E/data/runs --logs data/step12-logs/016 > queue.sh
# each line is one run and takes its own locks
uv run python scripts/era2_step12.py score --runs $E/data/runs --set $E/data/items.json --out $E/data/scores.json
uv run python scripts/era2_step12.py gates --set $E/data/items.json --scores $E/data/scores.json --out $E/data/gates.json
```

A run with more than 5% of its rows lacking a model, or more than 2% harness errors, is taken again once, and both are
reported. No code change and no commit in this worktree from the first run to the last.

## What would falsify this

G2 or G3 missed: asking does not repair what a shared name breaks. G1 missed: it asks when it need not. G7 or G8 missed:
it should not decide alone.
