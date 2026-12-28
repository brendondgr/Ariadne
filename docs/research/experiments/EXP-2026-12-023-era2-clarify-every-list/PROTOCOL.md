# PROTOCOL — EXP-2026-12-023 Does showing every entry's list work, and does it leave clear questions alone? (Era 2 Step 12, Phase E)

Written 2026-12-27 before the first small proof (`49b6e16e`), changed the same day (see "Changed" below), before any question of the counted set was put to any system.

## History, first

- The question set was frozen on 2026-12-26 (`3a62baa0`). It was made for a design that **asked** the caller which entry a
  shared name means. That measurement was written down as EXP-2026-12-016 (`cca2e11e`).
- The operator then read 20 questions of the counted set and accepted 12; the bar was 18 (`429e8217`, not passed). They said
  that either entry would have been usable in most of them.
- The design changed after that one user's judgement: every entry's list is shown and nothing is asked, up to four lists.
  EXP-2026-12-016 was never run, and nobody can say whether its gates would have passed.
- The bars below were proposed knowing the development results: EXP-2026-12-015 (60 questions, one arm) and 14 questions
  tried in five arms. They were approved with the design on 2026-12-27.
- Asking is reported, if at all, as worked out from saved runs, with a caller who is always right.

- **Changed after the first small proof.** The operator read 10 further questions of P2 and N and agreed with the intention on 4;
  the bar was 9 (not passed; there is no third reading). They were then asked whether descriptive words may decide, having
  seen that the model's choice was right in 8 of 8 cases of the first small proof, and answered "Show both unless there's no
  doubt". So only hard evidence decides now: an identifier, the kind beside the name, the only entry with results, or a link.
  This changed arm E, G7 and G9 (P1 only), G8 (link choices only) and how P2 is read. No other bar moved, and none was lowered.
  No counted question had been put to any system.

- **One gap closed after the second small proof** (`f071db6d`): a run that started from both entries of a name and cited one
  was given as it was. Rule A1 now covers it. No bar moved. `RESULTS.md` has the case and the check on saved runs.

**The counted runs start only after** the second small proof below has passed and the coordinator says so.

## Question

When a name belongs to several entries and the question does not say which, does the answer hold every entry's list,
whole and apart? Does it leave questions with one answer as they are? And is Ariadne right when a link decides?

## Hypothesis

E gives every list, apart and whole, on 0.90 to 0.97 of S and N, and is wrong on under 0.05. A does so on under 0.20: it
mostly gives one mixed list. E shows several lists on under 0.02 of U.

## Setup

| Arm | Behaviour | Runs | Questions a run |
|---|---|---|---|
| A | the loop as shipped, shared-name rules off | 5 | 694 |
| E | shared-name rules on, as shipped: decides on hard evidence, else shows every entry's list; told that a caller could answer | 5 | 694 |
| asking | E's saved runs, taken back to the model's last call and ended by asking (limit of lists 1) | worked out, no model | 694 |

- One commit for all runs, checked per run. 16 model calls and 600 seconds, stated by each run and read back from its log.
- Qwen 4.0 35B (`qwen40-35b`, `:9090`), thinking high, look-up ladder on. As many questions at once as the slot helper
  grants (64, 32 or 18), recorded per run, as is the machine's load at the start and end.
- Order: `era2_step12.py queue`, rounds that start with A and E in turn.
- Each run refuses to start unless the stores hold 4,369 and 6,374 entries and the served model is the registered one.
- **Asking** differs from E only after the model has finished. That it can be worked out was shown on the 60 saved runs of
  EXP-2026-12-015, which really asked: turned into E's runs and back, 60 of 60 gave the same questions, answers and
  sets. Two limits: E's model is told "the person is then shown every entry" where the asking design said "the person
  will then be asked" (only where the model may judge, which is now off), and the simulated caller is always right, so
  what asking gains is a ceiling.
- **Side report, no gate:** after the counted runs, the model is asked its two questions about descriptive words (rule A5, off
  as shipped) on E's saved runs, wherever nothing else decided and the question has further words. It says how often the
  model would have chosen and how often as intended. What is intended on P2 and N was checked by a computer only; two
  readings by the operator did not confirm it. The counted answers and times are not touched.

## Data

The 694 questions of `../EXP-2026-12-016-era2-clarify-measurement/data/items.json` (sha256 `58bc24ce...`), unchanged: the 335 counted
questions of EXP-2026-12-014 (S 93, H 80, P1 56, P2 38, N 28, L 40) and U, the 359 one-reading questions of the held-out set
opened in EXP-2026-12-009. U has been read before; the others have not. No sealed bank is used. The entry "intended" in S and N
is not used, except by the simulated caller.

## Metrics

Per run, then the mean over runs. Intervals: 95%, 2,000 draws, resampling **names**, because several questions share one.

On S and N the right answer is every entry's list. Each answered run is one of:

- **Apart** (separate and complete): for each entry that finds something, the cited sets hold exactly its result; every
  cited set is part of one entry's result; the text names each entry's identifier. Where the envelope maps sets to
  entries, the map must say the same. A cited set of the entries themselves is ignored. The same test is used for A and E.
- **Mixed:** every entry's results and nothing else, but not apart.
- **Wrong:** anything else, such as a list missing, a result that belongs to none, or one entry chosen without evidence.
  Counted beside it, without a gate: *extra*, where each entry's own list is there and rightly labelled next to another set
  the question did not need.

On P1 one entry is right, by a link in the graph. **Exact:** only its list (Step 11's scorer). **Not decided:** all lists, apart;
neither exact nor wrong. On **P2**, words describe one entry: the expected result is every list, reported beside E1 to E3 without a
gate; only the entry meant counts as exact, not as wrong. On H and U exact means what it meant in EXP-2026-12-009. **Several lists:**
the answer says it shows every entry. **Own choice:** one entry chosen by a link.

| Gate | Bar | If missed |
|---|---|---|
| E1 | E apart on at least 0.90 of S and N | the switch stays off |
| E2 | E minus A on the same measure at least 0.50 | the switch stays off |
| E3 | E wrong on at most 0.05 of S and N | the switch stays off |
| E4 | several lists on at most 0.05 of U, and of H | the switch stays off |
| G4 | E exact on U at most 0.02 below A | the switch stays off |
| G5 | the crash tests (rules C1 to C7, A9) pass on the measured commit | no measurement |
| G6 | runs of A and E that asked: 0 | no measurement |
| G7 | at least 0.95 of E's own choices on P1 right | choosing by a link is switched off too; it shows every list |
| G8 | E makes its own choice on at most 0.05 of S and N | the same |
| G9 | E makes its own choice on at least 0.60 of P1 | the operator decides |

Bars are not moved after the fact. G1 to G3 of EXP-2026-12-016 were about asking and do not apply. Also reported: L, runs that
gave up although a name was shared, reviews that failed and left the answer as it was, model calls and time.

**Time per question:** median, 95th percentile and longest, model calls, and how many runs ended on either limit.
Nobody is waited for. The machine carries other work; times are given with its load and are not a clean speed figure.

## First small proof (done, passed; the model could still choose)

60 development questions (`data/small-proof/items.json`, seed `step12-small-proof-2`): 15 S, 15 H, 10 each of P1, P2 and N, first
those not used in EXP-2026-12-015. All of S, H and P1 are new; 4 of P2 and 8 of N had to be used again. One run of E and one of
A. The rules were built on these names, so this shows that the machinery works, not how well it does on new names.

- E apart on at least 22 of 25 S and N; wrong on at most 1 of 25; several lists on at most 1 of 15 H; no run asks.
- Asking worked out from E's logs ends without a fault on all 60.

## Second small proof, for the changed rule

60 development questions (`data/small-proof-2/items.json`, seed `step12-small-proof-3`): 15 P1, 18 P2, 10 S, 10 H, 7 N. S, H and 5 of P1
are new; the other 10 of P1 and all of P2 and N were used before, because the development part holds no more. One run of E.
Bars, written before it:

- P2: every list, apart and whole, on at least 16 of 18.
- P1: a link decides on at least 9 of 15, and every such choice is right.
- S and N: apart on at least 15 of 17, wrong on at most 1. H: several lists on at most 1 of 10.
- The model is never asked which entry is meant, and no run asks the caller.

Known before it: the first proof's saved runs, finished again without the model's choice, give every list on the 8 P2
questions the model had decided, and leave P1, S, N and H as they were.

## Live check of the capitals fix (written 2026-12-27, after the measurement and before the check)

The measurement found one gap: "Evilnum" (group) and "EVILNUM" (software) were not seen as one shared name. The fix (`43875c34`) was approved by
the operator with this check: if a bar is missed, the rules stay off and no bar moves. **It checks the fix; the gates above still
describe `28bceef0`.** Done before it, with no model: all 3,470 saved runs of E finished again. 43 changed, all on Evilnum; the 15 wrong runs on S and
N now give both lists; H stays exact.

30 questions (`data/live-check/items.json`), three runs of E, 16 at a time. 5 of the 20 questions on Evilnum and all 10 controls
were part of the measurement; the other 15 are new.

| Questions | A run | Bar over three runs |
|---|---|---|
| Evilnum with no hint, in three spellings (3 measured before, 5 new) | 8 | both lists, apart and whole, in at least 22 of 24; one entry given silently: 0 |
| The kind beside the name ("the group Evilnum", "the software EVILNUM") | 6 | the right entry alone in 18 of 18 |
| An identifier written | 2 | that entry alone in 6 of 6 |
| A link decides (2 measured before, 2 new) | 4 | the right entry alone in at least 9 of 12; an answer with one entry that is not exactly right: 0 |
| Controls: 5 other shared names, 5 questions with one answer, drawn (seed `step12-live-check`) from those right in all five runs | 10 | the expected kind of answer in at least 29 of 30 |
| All | 30 | nothing asked |

"Alone" is exact and not several lists. A run that ends without an answer counts against the first kind of bar, not as silent.
`data/live-check/check.py` works out every bar.

## Baselines

Arm A is the shipped loop. Both arms see the same questions.

## Procedure

```bash
E=docs/research/experiments/EXP-2026-12-023-era2-clarify-every-list/data
I=docs/research/experiments/EXP-2026-12-016-era2-clarify-measurement/data/items.json
uv run python scripts/era2_step12.py queue --set $I --out $E/runs --logs data/step12-logs/023 > queue.sh
# each line is one run and takes its own locks; then, for N = 1..5, with no model:
uv run python scripts/era2_step12.py asking --from-logs data/step12-logs/023/E_rN --set $I --out $E/runs/asking_rN.json
# the side report, with the model, behind the same locks as a run:
uv run python scripts/era2_step12.py asking --from-logs data/step12-logs/023/E_rN --set $I --limit 4 --words ask --out $E/runs/words_rN.json
uv run python scripts/era2_step12.py score --runs $E/runs --set $I --out $E/scores.json
uv run python scripts/era2_step12.py gates --scores $E/scores.json --out $E/gates.json
```

A run with more than 5% of its rows lacking a model, or more than 2% harness errors, is taken again once, and both are
reported. No code change and no commit in this worktree from the first run to the last.

## What would falsify this

E1 or E3 missed: the lists are not a safe stand-in for a decision. E2 missed: today's loop is enough. E4 or G4 missed: it
harms questions that have one answer. G7 or G8 missed: it should not decide even by a link.
