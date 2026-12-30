# Open Questions

Every follow-up from every `RESULTS.md`, plus the known weaknesses.

**Only what is still open lives here.** On 2026-09-09 every answered question was
moved verbatim, with its amendments, to
[`OPEN_QUESTIONS-ANSWERED.md`](OPEN_QUESTIONS-ANSWERED.md); a question marked
*PARTLY ANSWERED* below carries one line saying which parts are closed and where.
Question numbers are never reused, so the gaps in the numbering are deliberate.

**Some questions come from the literature, not from a run.** Q23, Q26 and Q27 are of that
kind; their detail is kept privately with the rest of the positioning material (see
[`../../AGENTS.md`](../../AGENTS.md)).

## Index — what is still open

| ID | Question | Section | Blocks |
|---|---|---|---|
| Q2 | What is the variance on any of these numbers? | Blocking | any p-value about the `llm` / `gold_llm` arms (D-010) *(partly)* |
| Q4 | Where is the coverage cliff? | Blocking | C-014 — the open-ended, non-anchored regime is still unmeasured *(open)* |
| Q23 | A question about a related paper (kept privately) | Blocking | *(open)* |
| Q9 | Is the failure-terminus classifier general, or shaped by this one pipeline? | Methodological | C-016 *(open)* |
| Q27 | A dated literature check (kept privately) | Methodological | *(open)* |
| Q26 | Should the banks emit the executable gold query? (kept privately) | Methodological | *(open)* |
| Q11 | What is the served context window of `skynet`? | Environment and provenance | the worker ceiling and the un-truncation profile for every judged run on `qwen38-27B-v2` (reopened 2026-08-31) *(open)* |
| Q18 | Should the evidence reader accept column shapes the templates do not emit? | Environment and provenance | the free-form baseline's ceiling (C-012's phrasing itself is decided, D-025) *(partly)* |
| Q30 | `EXP-2026-09-008` is `planned` and holds a finished result | 2026-09-06 amendment (record defects) | the record's completeness; item J7 *(partly)* |
| Q35 | The rewrite stage buys T4/T5 record identity by doubling confident-and-wrong at the same tiers | EXP-2026-09-014 follow-ups | any future attempt to ship the rewrite stage *(open)* |
| Q36 | The five-slot intent form cannot express a federated question, and the understanding-gold does not specify one | EXP-2026-09-014 follow-ups | any federated figure from the rewrite stage; plausibly the ship decision *(open)* |
| Q37 | A stage that adds latency inside a bounded pipeline cannot be measured without saying which budget it ran under | EXP-2026-09-014 follow-ups | shipping the rewrite stage; the honest reading of any future LLM-arm figure *(partly)* |
| Q44 | The understanding-gold names edges the graph does not have | EXP-2026-09-015 | `EXP-2026-09-014`'s reading of the relation slot; any future slot-accuracy figure *(open)* |
| Q45 | Five CAPEC relationships are declared but not allowlisted; the generic arm scores 0.0000 on the 34 dev questions that need them | diagnostic 2026-09-09 | `C-023`'s margin; any generic-arm figure on CAPEC *(open)* |
| Q46 | A metric moved 0.0503 between sessions while both sessions reported near-zero internal spread | EXP-2026-09-015 A-7 | every cross-session comparison; the error bars used throughout *(open)* |
| Q47 | The `generic` arm silently runs model-free at the default timeout | EXP-2026-09-016 I-4, A-8 | the 2026-09-10 audit was wrong by its denominator: dev fallback is 0.43, not 0.04 *(partly)* |
| Q48 | The judge counts the abstention template's example ids as fabricated claims, hardest on the arm that abstains most | EXP-2026-09-016 A-6 | any judge-derived hallucination figure *(open)* |
| Q49 | Which intervention converts development-score headroom into better answers? | EXP-2026-09-017 | the repair programme's ordering; `EXP-2026-09-018` *(open)* |
| Q50 | Category and View seeds are rewritten into the attack-pattern namespace by the generic walk | EXP-2026-09-017 A-2 | 12.6% of the dev loss; every CAPEC hierarchy question *(open)* |
| Q51 | Two-hop requests collapse to the shortest schema path from the anchor | EXP-2026-09-017 A-2 | 30.9% of the dev loss; every D4 and D6 figure *(open)* |
| Q52 | A declared property filter reaches neither the query nor the composer | EXP-2026-09-017 A-2 | 13.2% of the dev loss; every D5 figure *(open)* |
| Q53 | The composer drops list-valued requested properties and never states an empty set | EXP-2026-09-017 A-2 | 5.9% of the dev loss; `C-017`'s construction claim *(open)* |
| Q54 | Two CAPEC properties the questions filter on were never parsed from the source | EXP-2026-09-018 Step 4 | 10 dev and 16 holdout filtered questions; part of Q52's slice *(open)* |
| Q55 | The Neo4j loader packs every non-core property into a JSON string, so no Cypher filter can see it | EXP-2026-09-018 Step 4 | every ATT&CK-side filter push-down *(open)* |
| Q56 | The arm runner's default model was one the configured endpoint does not serve, so an LLM arm ran model-free and finished | EXP-2026-09-018 Step 5 preflight | answered and fixed; archived runners still carry the old default *(partly)* |
| Q57 | Every headline figure replays an authored retrieval plan; the system's own planner costs −0.3814 gold coverage | EXP-2026-09-019 Steps 2, 5; EXP-2026-11-009 | the 77 lost questions are attributed: wrong relation choice dominates for both planners; the harness loses 0.16 (pre-registered, a lower bound) to 0.41 of the LLM planner's losses *(amended)* |
| Q58 | The planner arm's loss is not separated from the tighter per-plan bounds it inherits | EXP-2026-09-019 I-2; EXP-2026-11-009 | limits effect −0.001 (SE 0.001), decomposition −0.3342 (SE 0.026): the loss is the decomposition *(answered)* |
| Q59 | An entity name is never looked up unless the router first picks a dataset, so a question naming a thing in ordinary words binds nothing | EXP-2026-09-021 A-1; EXP-2026-09-023 H2 | lookup order fixed behind `ARIADNE_ANCHOR_BEFORE_ROUTING`: unresolved T3 anchors 37 → 4 of 101; the remaining T3 loss is the rung's rendering, not the bind *(amended)* |
| Q60 | Can portable candidate discovery become accurate open-question answers through role-aware selection, reranking, and evidence completion? | EXP-2026-09-022; EXP-2026-09-023 Step 0; EXP-2026-09-028 | the shipped index beats the prototype at every budget ≥ 5; a reranked, disclosed closed choice reaches 0.125/0.20 exact at wrong-entity 0.10/0.15 on the sealed bank and 0.35 wrong at T4 on the exposed bank — a clarification, not an answer *(amended)* |
| Q61 | The card banks are written by the same model (Qwen 3.8 27B) that era 2's agent will plan with | EXP-2026-11-012 | every era-2 figure scored on the card-2026-11-16 banks *(partly answered: scored banks re-worded by Sonnet; the gap is measured when the agent is first scored)* |
| Q62 | No model, the reasoning baseline included, reliably says "none of these" when the right entity or relation is not offered | EXP-2026-11-013 | the grounding and relation-choice gates in era 2's agent *(open)* |
| Q63 | The exit decision cannot be left to a model: even the reasoning baseline misses most ambiguity and path-search or similarity requests | EXP-2026-11-013 | the agent's four exits (plan v2 Steps 8 onward) *(open)* |
| Q64 | The fast decision models' D4 picks move when the options are shuffled; d3 with plain readings misses a relation-choice gate on its flip rate alone | EXP-2026-11-014 | whether any fast model gates relation choice in era 2's agent *(answered by EXP-2026-11-014 round 2: averaging over two orders makes d3 with readings a D4 gate)* |
| Q65 | Gemma loses about 3 points of exact variant answers when the planner is shown the operators; Qwen does not | EXP-2026-11-022 | turning `ARIADNE_ALGEBRA_CORE` on by default *(open)* |
| Q66 | A union that reads through describe steps keeps them, so their facet blocks add entities nobody asked for | EXP-2026-11-022 | any new sitting with the operators on *(open)* |
| Q69 | The study's scorer calls right replies wrong, because it reads the cited results and not the sentence | EXP-2026-12-028 | a finer comparison of ways of answering *(open)* |
| Q70 | Is the lead of Ariadne over the model's own queries on two databases real? | EXP-2026-12-029 | the claim that Ariadne is needed for two databases *(open)* |

---

## Blocking

### Q2 — What is the variance on any of these numbers?

**PARTLY ANSWERED.** Closed: grader variance (EXP-2026-08-007), the deterministic arms (EXP-2026-08-015), the synthesis seam (EXP-2026-08-019), the rewrite seam (EXP-2026-09-014) and — after the paragraph below was written — `llm_query` (EXP-2026-09-009, three seeds, balanced sd 0.0089) and `generic` (EXP-2026-09-011, sd 0.0039 three-seed, superseded by the six-seed 0.0074). Still open: the `llm` / `gold_llm` arms and the planner and specialist LLM seams.

**Status: the LLM-arm half is ANSWERED (2026-09-08, EXP-2026-09-014), and the
answer is that the variance is small and that the question was measuring the
wrong thing.** Two arms, two serving instances of the same checkpoint, three
seeded runs each with the model cache cleared between them, on 301 variants:
population sd across runs is **≤ 0.0160 on every tier of R2 and 0.0000 on all
but one tier of R3**, and the two instances differ by at most 0.0063 anywhere.
Seed 1729 is recorded; every graded call is temperature 0.

The finding underneath it matters more than the number. The *first* attempt at
the same arms swung 0.0755 ↔ 0.1509 at T5 between two runs, and none of that was
the model: `ARIADNE_LLM_TIMEOUT_S=240` was dropping 31–38% of calls at 32-way
concurrency, and `PIPELINE_TIMEOUT_S=120` was charging the rewrite's latency
against the budget retrieval needed. **An LLM arm's spread is uninterpretable
without its call-failure rate beside it**, and a spread measured against a bound
is a measurement of the bound. Both are now recorded per run by
`scripts/rewrite_aggregate.py`.

What remains open here is the *other* arms: `llm_query`, `llm`, `gold_llm` have
still never been run more than once, and this result does not transfer to them —
it says the rewrite seam is reproducible, not that every seam is.

**Why it matters:** Every arm is `n_runs: 1` with seeds unrecorded. The two
headline deltas (−0.3568 and −0.1185) are differences of point estimates with no
confidence interval, and `statistical_test` is null in all eleven manifests.

**What resolves it:** Re-run the arms with recorded seeds — at minimum Arms A, B,
C, F, G — and compute a paired bootstrap on the two deltas.
**Cost:** ~1 hour wall clock plus ~600 judge agents. Operator's call.
**Blocks:** any claim stated with a p-value. **From:** D-010, every arm's §5.
**Status: HALF ANSWERED — grader variance measured, pipeline variance still not.**
EXP-2026-08-007 graded one fixed set of *deterministic* answers three times, so
every point of the resulting spread is grader variance and none of it is
pipeline variance: **0.0050** (0.8367 / 0.8417 / 0.8400, sd 0.0021). That is
the noise floor every delta in that experiment is read against, and it is why
the arm comparison there is reported as *not* a separation while the repair
delta is. The first non-null `statistical_test` in the record also lands there —
a paired percentile bootstrap (2000 resamples, seed 1729) on the repair delta,
95% CI +0.0333 to +0.2167.
**What is still open:** the pipeline half. No arm has been run twice, seeds
remain unrecorded, and grader variance is *not* a substitute for run variance —
an LLM-in-the-loop arm like F or B would have its own, and it is likely larger
than the grader's. Any p-value about an *arm* still needs the re-run this
question originally asked for.

**ANSWERED for the deterministic arms, and the question's premise was wrong
(EXP-2026-08-015, 2026-08-23).** "Re-run the arms" measures nothing on an
LLM-free path: both arms are byte-reproducible, so ten runs give ten identical
numbers. **Pipeline variance there is zero by construction** — a property to
state, not a quantity to estimate. The variance that exists is in *which anchors
were drawn*, and it is now measured over ten anchor-disjoint banks per
population, retrieval only, paired bootstrap (2000 resamples, seed 1729):

| population | templates | generic | difference | 95% CI |
|---|---|---|---|---|
| catalogue | 0.9900 (sd 0.0225) | **1.0000 (sd 0.0000)** | **−0.0100** | [−0.0233, **+0.0000**] | *(superseded by EXP-2026-08-015 A-1: gap exactly 0.0000 after the Q22 fix)*
| identity | 0.2392 (sd 0.0674) | 0.8514 (sd 0.0890) | **−0.6121** | [−0.6720, −0.5530] |

The first non-null `statistical_test` on an *arm comparison* in the record.

**Three things it settles.** (1) A single 30-question draw is a noisy instrument
on a foreign schema — ±0.07 is ordinary — and **not noisy at all** on the
catalogue, where the generic arm is 1.0000 on all ten banks. (2) The catalogue
retrieval metric is **saturated** and cannot price that gap; a judged metric is
required. (3) Resampling found a live template defect two fixed banks had hidden
through six experiments (Q22).

**What remains open, and it is now the whole of Q2:** the **LLM-in-the-loop arms**
(B, E, F, `llm_query`). They have genuine run variance, none has been run twice,
and nothing here touches them. Every figure quoting those arms is still n=1.

**The synthesis seam is now measured, and both levers failed (EXP-2026-08-019,
2026-08-24).** Three conditions × three repeats × 120 questions:

| condition | gold sd | fallbacks | per-question |
|---|---:|---:|---:|
| unseeded, 16 workers | 0.0207 | 21.3 | 65.1 s |
| **seeded**, 16 workers | 0.0212 | 14.0 | 53.0 s |
| **seeded**, 32 workers | 0.0373 | 28.3 | 85.5 s |

**H1 refuted: seeding does not reduce spread** (0.0212 against 0.0207). It was
never going to — temperature was already 0 everywhere graded, so there was no
sampling to remove, and the variance comes from **timeout and fallback**, which
is upstream of any sampling parameter. The seed stays because it costs nothing
and removes a real degree of freedom, but **must never be reported as a variance
reduction.**

**H3 refuted, and the actual finding is worse than the hypothesis.** Raising
workers 16 → 32 buys **19% wall clock** and costs a **61% rise in per-request
latency** and a **doubling of timeouts**. And because a timeout falls back to the
deterministic composer — which scores **0.8184** against the LLM's ~0.68 —
**failing more makes the arm score better**: r(fallbacks, gold) = **+0.62** over
all nine runs.

**At 32 workers roughly a fifth of the "LLM arm" is not the LLM arm.** That
generalises past concurrency: *any harness with a fallback to a stronger path
reports improvement when the primary path degrades.* Every LLM-arm figure in this
record should carry its engagement rate beside it.

**Practical answer to "is 32 safe":** yes for ungraded bulk work, no for a graded
arm. **And the binding constraint is not the concurrency ceiling — it is the
120 s read timeout**, which is the knob worth revisiting first.

**Still untouched:** the planner and specialist LLM seams. Q2 closes one of
three, and condition C (single worker) was deferred on cost, so how much a fully
serialised run would recover is unmeasured.

### Q4 — Where is the coverage cliff?

**Why it matters:** All 120 questions are anchored — every one names an entity or
an id. Nothing measures the regime where a template router is *weakest*. A paper
that reports the benefit of the design without its price will not survive review.

**What resolves it:** ~40 open-ended, non-anchored questions on which the router
is expected to fail, reported as the design's cost rather than hidden.
**Blocks:** C-014. **From:** EXP-2026-07-011 §7, the 2026-07-26 limitations.

### Q23 — A question about a related paper

*Kept privately since 2026-11-10 (literature and positioning); see [`../../AGENTS.md`](../../AGENTS.md).*

---

## Methodological

### Q9 — Is the failure-terminus classifier general, or shaped by this one pipeline?

Its finding — 26 of 36 failures were planning/retrieval, only 2 faithfulness —
contradicts the widespread assumption that LLM pipeline failures are
hallucination failures. But it has been applied to exactly one system and its
class ladder mirrors that system's stage boundaries. **What resolves it:** apply
it to a GraphRAG pipeline, a text-to-Cypher pipeline, and an agentic traversal
system; report what fraction falls through to `other`. **Blocks:** C-016.

### Q27 — A dated literature check

*Kept privately since 2026-11-10 (literature and positioning); see [`../../AGENTS.md`](../../AGENTS.md).*

---

### Q26 — Should the banks emit the executable gold query?

*Kept privately since 2026-11-10 (literature and positioning); see [`../../AGENTS.md`](../../AGENTS.md).*

---

## Environment and provenance

### Q11 — What is the served context window of `skynet`?

**OPEN — reopened 2026-08-31.** Q12 and the 2026-08-31 model amendment this text refers to are in the archive; only the `qwen38-27B-v2` serving facts in the table at the end are still wanted, and the migration plan's Step 0 has never been recorded.

The repository has given three different answers and none is authoritative:
"unknown from the client side" (the honest one), "~64k" (an estimate never
verified against the server), and `48000` (a *client request* in `.env`, which
the server may cap lower). A client-side `num_ctx` request and a served
`max_model_len` are different numbers, and only the second is the context window.
**What resolves it:** read `max_model_len` off the model server.

**Status: ANSWERED (2026-08-24), by the operator, from the serving side.**

| | |
|---|---|
| Served context window | **96,000 tokens** |
| Served model | **MIRALABS/Ornith-1.5-35B-A3B-W4A16-SYM** |
| Concurrency at full context | **16** requests |
| Precision | **W4A16-SYM**, not FP8 (see Q12 — the model changed too) |

**All three earlier figures were wrong**, including the `48000` in `.env` — that
is a client request, and the server serves twice it. The two questions that
overflowed under the un-truncation profile (C-SCN-01, F-CWE-05) therefore
overflowed a 96k window, not a 48k one, which makes them a genuinely large
retrieval rather than a client misconfiguration.

**Provenance caveat the operator attached, and it matters more than the number:**
figures from the **test phase are unreliable**, because those runs used differing
parameters. Only recent runs are consistent. So the window is authoritative *now*
and must not be back-applied to any earlier recorded run — quote it for work
dated 2026-08-24 onward, and leave earlier runs recorded as unknown.

**Operational consequence.** 16 concurrent requests is the ceiling *at full
context*; short prompts (bank authoring, judging) run higher — the operator
authorised ~32 on 2026-08-24. A job whose prompts approach 96k must stay at or
under 16 or it will queue rather than parallelise.

**REOPENED 2026-08-31 — the model changed again and none of the above transfers.**
`skynet` now serves **`qwen38-27B-v2`** (see Q12). The 96,000-token window, the
16-way concurrency and the W4A16 precision were all properties of
`Ornith-1.5-35B-A3B` and **must not be carried over**. Still needed from the
serving side, in order of how much they break if wrong:

| | Why it is load-bearing |
|---|---|
| `max_model_len` | Two evaluation questions (`C-SCN-01`, `F-CWE-05`) already overflow at 96k. A smaller window silently changes which questions are answerable under the un-truncation profile |
| Concurrency at full context | Sets the worker ceiling for every judged run |
| Quantisation and shape (dense / MoE, active params) | Determines per-token latency, which determines whether the standing 120 s read timeout bites — and `EXP-2026-08-019` showed timeouts *inflate* measured quality (r = +0.62) |
| Is it a reasoning model, and its thinking budget | `.env` sets `SYNTHESIS_LLM_THINKING_BUDGET=4096`; a reasoning model truncates to empty below roughly 2048 and the failure presents as "LLM unavailable" |

Plan: [`../plans/2026-08-31-model-migration-qwen38.md`](../plans/2026-08-31-model-migration-qwen38.md) Step 0.

### Q18 — Should the evidence reader accept column shapes the templates do not emit?

**PARTLY ANSWERED.** Closed: the framing decision, D-025 (2026-08-23), enforced by `utils/specialists/tests/test_evidence_contract.py`. Still open: what the free-form arm would score against a convention-keyed reader — deferred, see the last paragraph.

**Why it matters:** it is the one ambiguity in C-012, the study's headline. The
evidence reader dispatches on the column combinations the templates produce, so
a free-form query returning `group_id`+`group_name` and nothing else normalises
to nothing however correct the query and the rows it returned. Seven of the
LLM-query arm's thirty questions failed that way in EXP-2026-08-008.

**Two defensible readings, and they lead to different papers.** Either the
reader's coupling is an artifact of our harness and the baseline should be
measured without it; or guaranteeing that a query's output is consumable is a
genuine property templates provide, and the arm should wear it. The experiment
reports both (0.5000 raw, 0.5739 crediting every reader failure) so the
conclusion holds either way — but a paper has to pick one framing and defend it.

**What resolves it:** either a generic normaliser keyed on `<entity>_id` /
`<entity>_name` conventions rather than on template shapes, measured as a
secondary arm; or an explicit written decision in `DECISIONS.md` that the
coupling is part of what is being compared.

**Cost:** ~1 day for the generic reader, or an afternoon for the decision.
**Blocks:** how C-012 is phrased in the paper. **From:** EXP-2026-08-008 §7.

**Status: DECIDED, and narrowed rather than closed (2026-08-23).** **D-025**
takes the second reading: the coupling is part of what C-012 compares, because a
template library's value is not only that the query is correct but that its
output is consumable by the pipeline that has to read it. EXP-2026-08-008
reports both numbers permanently — **0.5000** raw and **0.5739** crediting every
reader failure — and the conclusion holds either way, which is the only reason
the decision is affordable. If a future result ever turns on which number is
quoted, D-025 must be revisited rather than leaned on.

The coupling is now enforced rather than asserted:
`utils/specialists/tests/test_evidence_contract.py` pins, in both directions,
that the `<entity>_id` columns the Cypher builder emits are exactly those the
normalizer dispatches on, and pins the branch ordering as well.

**What stays open, in a narrower form:** *what would the free-form arm score
against a convention-keyed reader?* That is a question about the baseline's
ceiling, not about whether C-012 holds, and it is worth running — it is deferred
because changing what the baseline *is* mid-study is worse than not knowing.


## Known weaknesses

These are limitations to disclose, not questions to answer.

- **No baseline of any kind exists.** Every comparison is Ariadne against
  Ariadne. (D-005)
- **The gold set is small and fixed.** 120 questions, categories of 1–10 members,
  so one case moves a category mean substantially.
- **One model, one day.** An earlier Arm B on the relay's other model ran ~6×
  slower and was discarded.
- **Arm A's 120/120 splices two judge runs** — 118 pre-scan-fix verdicts plus 2
  re-judged — justified only because the other 118 artifacts were verified
  materially identical.
- **Execution accuracy is agreement with a pinned snapshot**, not with ground
  truth. An ingest error present in both is invisible.
- **The safety probe suite is 17 probes.** A 100% block rate over 17 probes is
  weak evidence of a strong property, and the suite itself found the one bypass
  that was subsequently fixed, so it partly grades against its own answer key.
  (C-008) **ADDRESSED (EXP-2026-08-016):** the suite is now generated, 240
  probes, and it found **15 live bypasses** the 17 never reached. All closed;
  240/240 after. State the 15 alongside the clean rate — the defects are the
  evidence that 17 was too few, and the rate alone teaches the opposite lesson.
- **No human ever graded an answer.** Every correctness figure in the study is
  machine-graded, and judge–human agreement was closed as will-not-do rather
  than measured (Q6). What bounds the grader instead is cross-model agreement
  (r = 0.9275), the measured overstatement of self-judging (C-009), and the
  grader's own 0.0050 re-run spread. State this plainly; it is the study's
  largest methodological gap and it is not recoverable with the resources
  available.
- ~~**There is no LICENSE file and no MITRE attribution notice.**~~ **Closed
  2026-08-18.** The repository is licensed Apache-2.0 (`LICENSE`, copyright
  Florida State University) with attribution in `NOTICE`, and `pyproject.toml`
  declares both. The remaining release blocker is archival identity (a DOI),
  not licensing.

---

## AMENDMENT, 2026-09-06 — five record defects surfaced by a readiness review

Filed from a readiness review of the record (kept privately). **None of these
needs a run.** All five are record-integrity defects: the measurements exist and
the record misstates them. They are filed here rather than fixed silently because
three of them were quoted into an external brief before anyone noticed.

`make validate-research` is green through all five, which is itself the finding of
Q32.

*Q31–Q34 have since been answered and are in the archive. Q30 remains below,
followed by Q35–Q37, filed 2026-09-08 from EXP-2026-09-014 (see D-031, D-032).*

### Q30 — `EXP-2026-09-008` is `planned` and holds a finished result

**PARTLY ANSWERED (2026-09-06, commit 4eb9b91).** Closed: the title, `status: complete`, `metrics.values` and a written `RESULTS.md`. Still open: `data/POINTERS.md` has no hashed rows, `supports_claims` is empty, the primary metric name (`ceiling_band_fraction_at_1`) matches no recorded value so `INDEX.md` renders it "not recorded", the purpose / hypothesis / data / llm fields are still scaffold text.

**Why it matters:** Its manifest still carries the scaffold title `<one line, the
question this answers>`, `status: planned`, empty `metrics.values`,
`supports_claims: []`, and a template `RESULTS.md`. `INDEX.md` renders it as a
placeholder row. Meanwhile `data/ceiling-resolution.json` carries the
pre-registered verdict — `gemma4-31B-mtp` emits **one** distinct value on the
ceiling band, `gemma-4-26B-it` emits **two** (`{0.5, 1.0}`) and additionally
**inverts** the mid/low ordering (0.6435 low against 0.6239 mid), `qwen38-27B-v2`
is the only usable one. The most transferable finding in the project is, to anyone reading
the record properly, invisible.

**What resolves it:** Fill the manifest from `data/`, write `RESULTS.md`, hash the
`data/POINTERS.md` rows, link `supports_claims`, regenerate `INDEX.md`.
**From:** the readiness review. **Cost:** one day.

### Q35 — The rewrite stage buys T4/T5 record identity by doubling confident-and-wrong at the same tiers

**Why it matters:** EXP-2026-09-014 is the first configuration in this record to
move T4/T5 `records_exact` off 0.0000 — to 0.0880 and 0.1635, reproducibly. It
does so by converting abstention into answers (T5 abstention 0.7736 → 0.4465),
and **roughly half of the converted silence is an answer about the wrong
entity**: T4 `wrong_entity` 0.1321 → 0.2516, T5 0.1132 → 0.2453. Catalogue dumps
fall everywhere, so these are *specific* wrong answers rather than the
catalogue — the worse failure for a system whose value proposition is not being
confidently wrong.

The pre-registered gate watched **T6 only**, where the stage is clean and
improving (0.1111 → 0.0556). It should have watched the tiers where the stage
does its work. That is a lesson about writing gates, not only about this stage.

**What resolves it:** (a) a per-tier negative-control gate in any future ship
rule, not a T6-only one; (b) whether the gate can be made to abstain on the
specific picks that go wrong — the anchor slot is right 0.18–0.25 of the time at
T4/T5 against a recall@5 ceiling of 0.45–0.57, so the chooser, not the list, is
the constraint; (c) a decision about whether 0.16 right for 0.13 wrong is ever
an acceptable trade here, which is a product question and not a measurement.
**Blocks:** any future attempt to ship the rewrite stage. **From:**
EXP-2026-09-014. **Cost:** (a) an hour; (b) days; (c) the operator's call.

### Q36 — The five-slot intent form cannot express a federated question, and the understanding-gold does not specify one

**Why it matters:** split by bank at the clean budget, every gain the rewrite
makes is on **single-source** questions — unchanged at T1/T6, +0.023 at T2,
+0.243 at T3, +0.143 at T4, +0.229 at T5 — and federated questions get **none**
of it (T4 and T5 stay at 0.0000) while paying −0.105 at T2. The form has one
relation slot and a federated question is a chain, so the rewrite delivers the
first hop and the second hop's records are gone. Compounding it,
`slot_gold.json` records only an anchor for all 40 federated questions, so the
failure could not be scored at the slot level even if the form could express it.

Restricted to the single-source half the stage reaches 0.2286 at T5, against a
pre-registered bar of 0.25 — close enough that the federated half is the
difference between a stage that ships and one that does not.

**What resolves it:** either (a) the form grows a second hop (`then: IntentForm`)
and the understanding-gold grows the slots to score it — the two must happen
together or the change is unmeasurable; or (b) the stage refuses to rewrite a
question it cannot express, which is a structural predicate (≥2 datasets, one
relation) rather than a fitted threshold, and federated questions pass through
untouched. (b) is cheap, recovers the −0.105 at T2, and recovers no gain.
**Blocks:** any federated figure from the rewrite stage; plausibly the ship
decision itself. **From:** EXP-2026-09-014 (the limitation was recorded at its
Step 1, before any arm ran). **Cost:** (b) an hour plus a re-run; (a) days, and
a gold-authoring pass.

### Q37 — A stage that adds latency inside a bounded pipeline cannot be measured without saying which budget it ran under

**PARTLY ANSWERED.** Closed: part (a) — `--llm-timeout-s` and `--pipeline-timeout-s` now record both budgets in the command (EXP-2026-09-014). Still open: (b) and (c); D-032 keeps the stage off partly on (c).

**Why it matters:** the same arm, same weights, same canonical questions, scores
T1 0.4180 under the shipped `PIPELINE_TIMEOUT_S=120` and 0.4921 at 900 s — and
0.4921 is exactly the no-rewrite baseline, so the "regression" attributed to the
rewrite was the clock. The proof is that **0 of 106 deterministic-rung rows
differ across three runs while 20 model-rung rows with a byte-identical
canonical question return different records**. This is the third distinct
appearance of a bound producing a plausible wrong number rather than an error
(after the import-time budget freeze and the ignored `.env` value in
`llm_query`), and the second time the total-pipeline deadline has done it
(EXP-2026-09-013).

**What resolves it:** (a) record the pipeline budget and the call timeout in
every manifest that has a model in the loop — `--llm-timeout-s` and
`--pipeline-timeout-s` now put them in the command; (b) decide whether the
rewrite's latency should be charged against the question's budget at all, or
whether the stage should have its own; (c) if the stage is ever to ship, its
cost must fit inside 120 s, and today it does not.
**Blocks:** shipping the rewrite stage; the honest reading of any future LLM-arm
figure. **From:** EXP-2026-09-014. **Cost:** (a) done; (b) a design decision;
(c) unknown.

## Residuals re-filed from answered questions (2026-09-09)

When the answered questions moved to
[`OPEN_QUESTIONS-ANSWERED.md`](OPEN_QUESTIONS-ANSWERED.md), six loose ends
were still open inside their text. They are re-filed here as their own
questions so that nothing open lives only in the archive.

### Q38 — C-012's cost half is unmeasured

**Why it matters:** C-012 claims templates beat a model writing the queries "in
correctness *and in cost*". Every measurement so far is correctness; no wall-clock
or token cost for the `llm_query` arm has been recorded against the cascade.
**What resolves it:** one run of both arms with `wall_clock_hours` and token
totals in the manifest. **From:** archived Q3. **Cost:** hours of machine time.

### Q39 — Merging with colliding identifier spaces

**Why it matters:** the federated-versus-merged null (`EXP-2026-08-009`,
`EXP-2026-09-006`) was measured on two catalogues whose identifier spaces do not
collide, so it says nothing about the case merging is usually argued against.
**What resolves it:** a third source whose ids overlap a catalogue's, merged and
federated. **From:** archived Q5. **Cost:** days.

### Q40 — Intervention validation of the failure localisation

**Why it matters:** Leung et al. validate earliest-failing-stage attribution by
intervening on the weak stage and re-running; ours is a mechanical walk with no
such check, which a reviewer of §9 will ask for.
**What resolves it:** repair the planner on the localised cases and show the
attribution moves. **From:** archived Q24. **Cost:** a day.

### Q41 — `attack_tactic` returns zero ATT&CK records

**Why it matters:** noted while fixing the comparative routing rule and "filed
nowhere yet"; a template that returns nothing on its own catalogue is a coverage
hole the arm comparison silently pays for.
**What resolves it:** a failing test and a fix, or a recorded decision that the
template is retired. **From:** archived Q21. **Cost:** an hour.

### Q42 — Does the declared bridge earn its own claim?

**Why it matters:** `EXP-2026-08-013` phase 2 measured the bridge-mitigation cell
at 0.3398 and nothing in `CLAIMS.md` says what the bridge is claimed to do.
**What resolves it:** either a claim row with that experiment as evidence, or a
sentence in the paper's federation section saying the bridge is demonstrated,
not evaluated. **From:** archived Q19. **Cost:** an hour of writing.

### Q43 — Which model served the July–August relay window

**Why it matters:** `EXP-2026-08-007`, `-008` and `-009` were graded by a model
the relay could not name. The claims they carry have since been re-graded under
named models (`EXP-2026-08-021`, `EXP-2026-09-006`), so nothing quotable rests
on it, but the record still cannot say what produced those first passes.
**What resolves it:** the serving side's logs for 19–21 August, if they exist;
otherwise the record says "undetermined" permanently. **From:** archived Q12.
**Cost:** an hour, or never.

### Q44 — The understanding-gold names edges the graph does not have

**Why it matters:** 11 of the 36 `slot_gold.json` records that carry a full
`(anchor_label, relation, target_label)` name a relation undeclared between
their own two labels — `Group -[HAS_TECHNIQUE]-> Technique` where the snapshot
has `USES`, and three more of the same shape. `variant_harness.score_slots`
compares against the raw gold, so a system answering the edge the graph
actually has is scored wrong. Pooled `slot_relation` reads 0.4286 strict and
0.7273 graph-consistent on the same rows (`EXP-2026-09-015`, A2 run 1), and
`EXP-2026-09-014`'s conclusion that relation was the model's worst slot rests
on the strict column.

**What resolves it:** either repair the 11 records from the snapshot and re-run
both experiments' slot scoring, or decide the gold stands and make
`score_slots` accept any relation the snapshot declares between gold's own
labels. The second is cheaper and the first is more honest; it is a decision,
not a fix, because repairing gold after seeing a score is exactly the move the
split discipline exists to prevent. **From:** `EXP-2026-09-015` I-1.
**Cost:** an hour either way, plus a re-run.

### Q45 — Five CAPEC relationships are declared but not allowlisted, and the generic arm pays for it

**Why it matters:** `data/source_cards/capec.json` declares 21 relationship
types and gives `safety.allowed_edge_patterns` for 16. The Gremlin validator
treats a relationship missing from a *non-empty* allowlist as forbidden and
rejects the query before it runs:

```
pre-run gate rejected all drafts:
relationship 'HAS_ALTERNATE_TERM' has no allowed_edge_patterns in card
```

The five are `HAS_ALTERNATE_TERM`, `HAS_EXAMPLE`, `HAS_INDICATOR`,
`HAS_PREREQUISITE` and `REQUIRES_RESOURCE`. Each has exactly one unambiguous
endpoint pair in the canonical snapshot (`AttackPattern` to `AlternateTerm`,
`Example`, `Indicator`, `Prerequisite`, `Resource`), so the allowlist entries
are derivable rather than authorable.

**The asymmetry is the point.** The rule lives only in
`utils/specialists/gremlin/validator.py`; the Cypher validator has no equivalent
(grep count 0). ATT&CK declares *zero* `allowed_edge_patterns` and is therefore
unconstrained. So a card that is 16/21 complete is punished where one that is
0/21 is not, and the punishment lands on the arm that builds its query from the
schema at run time.

**Measured**, on the 284-question dev half (`post-repair-2026-09-03` scores,
recomputed 2026-09-10):

| | on the 34 questions touching those five | on the other 250 |
|---|---|---|
| generic | **0.0000** | 0.6649 |
| deterministic | 0.2076 | 0.5452 |

An absolute zero, on the arm that leads everywhere else. Repairing it would move
pooled generic dev recall from 0.5853 to between 0.6102 and 0.6649 depending on
how many of the 34 then answer.

**What resolves it:** either fill the five patterns *from the snapshot* rather
than by hand, or — better — have the Gremlin validator fall back to the
registry's derived triples when a card lags its data, so a stale card cannot
silently forbid a real edge again. Both change shipped gate behaviour and so
need the recorded-answer regression over both banks first.

**Disclosure obligation.** `EXP-2026-09-005` repaired defects in the
*deterministic* arm before comparing. This is the symmetric defect in the other
direction, and fixing it widens a gap `C-023` already reports in the generic
arm's favour. It must be reported as such, not as an incidental bug fix.
**From:** diagnostic of 2026-09-09. **Cost:** an hour, plus the regression.

### Q46 — A metric moved 0.0503 between sessions with zero within-session spread

**Why it matters:** `wrong_entity` at T4 reads 0.2516 in `EXP-2026-09-014` and
0.3019 in `EXP-2026-09-015`, same arm, same model, same 301 questions. Both
experiments report **sd 0.0000 or 0.0089** across their own three runs, so
neither could have predicted the gap from its own variance. The ablation
(`EXP-2026-09-015` `A-7`) shows the intervention accounts for −0.0189, in the
opposite direction, so the gap is environmental.

The known difference is that the CAPEC Gremlin fixture was empty at the start of
the second session and was reloaded before its arms ran. Preflight verifies node
and edge counts against the pinned manifest and passed, so contents agree;
traversal ordering after a fresh load need not, and this system reads ordered
results.

**Why it is worth an entry rather than a shrug:** every cross-session comparison
in this repository inherits it. Within-session spread has been used as the error
bar throughout, and here it understates the true run-to-run difference by more
than fivefold.

**What resolves it:** re-run one arm of `EXP-2026-09-014` on tonight's tree with
tonight's fixture and see whether it reproduces 0.2516 or 0.3019. If the latter,
the fixture reload is the cause and every figure spanning a reload needs the
caveat. **From:** `EXP-2026-09-015` `A-7`. **Cost:** one 20-minute arm.

### Q47 — Which `generic` figures were measured with the model seams live?

**Why it matters:** the `generic` arm enables LLM planning, an LLM specialist
seam and the multi-hop loop. At the 30-second default read timeout every one of
those calls times out silently, the pipeline falls back to its deterministic
path, and the run completes 284 questions in 14 seconds with **zero** model
calls instead of 1,169 seconds with 159. No error surfaces. The only trace is
`fallback_reason`, set on 198 of 284 answers in the degraded run against 39 in
the healthy one (`EXP-2026-09-016` `I-4`).

`scripts/holdout_run.py` sets `SPECIALIST_LLM_TIMEOUT_S=4096` only inside
`if arm == "llm_query"`, so a `generic` run through the shared script inherits
whatever the environment holds. `EXP-2026-09-005`'s recorded entrypoint passes
no timeout at all.

**This does not say a published figure is wrong.** `EXP-2026-09-010` established
that this arm's narrator does call a model, so at least that run was configured.
It says the arm's identity turns on a variable nothing in the call path sets.

**PARTLY ANSWERED — and the 2026-09-10 answer was arithmetically wrong.**
Corrected 2026-09-11 as `EXP-2026-09-016` `A-8`.

The audit divided each run's fallback count by the number of **files** in its
answer directory. Those directories also hold two or more judgment sidecars per
answer, so the denominators were three to five times too large. Against answer
denominators:

| run | answers | carrying a fallback reason | rate | as published |
|---|---|---|---|---|
| `EXP-2026-09-005` post-repair dev | 284 | 122 | **0.43** | 0.04 |
| `EXP-2026-09-007` holdout | 288 | 86 | **0.30** | 0.06 |
| `EXP-2026-09-002` expansion | 284 | 19 | **0.07** | 0.02 |

The two references were always over answers and are unchanged: degraded 0.70,
healthy 0.14. Two of the three runs behind `C-023` are therefore *above* the
healthy reference, and the dev run the 0.6569 comes from is nearer the degraded
end. **"No published figure is affected" is withdrawn.**

**The seam that failed is not the one this question is about.** All 227
fallbacks across the three runs read *LLM narrator unavailable* — a read
time-out at the 120 s `SYNTHESIS_LLM_TIMEOUT_S` default. None is a planner or
specialist failure, so the arm-identity fragility of `I-4` is untouched by these
rates: the specialist seam was live. What fell over is the narrator, which
`EXP-2026-09-010` fixed independently by raising the budget to 600 s with a
`degraded()` health check.

**What it costs.** `EXP-2026-09-017` `A-2` prices it on the dev half: the 49
questions where a narrator fallback is the only defect average 0.6964, and the
fallback / no-fallback split across all 284 is 0.6268 against 0.6795 — real, and
about a fifth of the largest defect. See `Q51`.

**Still open:** the fragility, not a figure. Nothing in the CLI, the arm
definition or the shared runner sets the timeouts that decide which arm runs,
and getting either wrong is silent. The guard is to assert a fallback-rate
ceiling over *answers* in the runner and re-run any arm above 0.14 rather than
publish it; `EXP-2026-09-018` pre-registers exactly that and is where it lands.
Data in `EXP-2026-09-016/data/generic_fallback_audit.json`, regenerated by
`data/fallback_audit.py`.

### Q48 — The judge counts the abstention template's example ids as fabricated claims

**Why it matters:** the deterministic abstention narrative ends *"…name it or
give its id (e.g. T1566, M1017, or CAPEC-98)."* The LLM judge records those
three illustrative identifiers in its `hallucinations` field. On
`EXP-2026-09-016`'s `llm_query` dev run, 160 answers were flagged and **157 of
the flags are exactly that trio**; every one of the 160 also abstained. Read
literally, the arm "hallucinates on 57% of its answers" — it prints a help
string.

It is present in committed runs, and the share rises with how often an arm
abstains:

| run | judgments | flagged | of which the boilerplate ids |
|---|---|---|---|
| `EXP-2026-09-005` deterministic | 3,407 | 118 | 35 (30%) |
| `EXP-2026-09-005` generic | 3,123 | 255 | 137 (54%) |
| `EXP-2026-09-007` holdout generic | 1,152 | 186 | 128 (69%) |

**The bias has a direction:** it penalises abstention, so it falls hardest on
the generic arm, which wins `C-023`. Correcting it helps the winner, which is
why it must be a recorded decision rather than a quiet fix.

**Not affected:** `fabricated_mapping` is 0 across the run, and the "zero
fabricated claims" line comes from the deterministic verifier, not this judge.

**What resolves it:** either strip the example ids from the abstention narrative
so nothing downstream can mistake them for claims, or have the judge ignore
identifiers that appear inside a recognised abstention. The first is cleaner and
changes shipped output; both need the recorded-answer regression. Then recount
every judge-derived hallucination figure in the record. **From:**
`EXP-2026-09-016` `A-6`. **Cost:** an hour, plus a recount.

### Q49 — Which intervention converts development-score headroom into better answers?

EXP-2026-09-017 re-aggregates the original paired judgments by question type and supplies a reproducible figure and scenario explorer. Two-hop questions offer the largest category contribution to the score deficit; selected property questions also show evidence present but omitted from the answer. The D6 template advantage in earlier prose describes retrieval, not judged correctness.

Next candidates: Q45's CAPEC card repair, a frozen-evidence requested-field rendering comparison, typed multi-hop intent with execution feedback, and joint entity/label selection (Q35–Q36). Test each against a concurrent control before combining them; use unchanged answers to measure grader drift. Any scoring repair (Q44/Q48) must be reported separately from capability gains. The existing holdout has been spent, so confirm the selected configuration on a newly sealed set. See the experiment's RESULTS for provenance and threats to validity.

### Q50 — Category and View seeds are rewritten into the attack-pattern namespace

**Why it matters:** the generic Gremlin walk builds its seed vertex ids through
`_gremlin_vertex_id`, which maps every CAPEC identifier into
`capec:attack-pattern:<n>`. A CAPEC **Category** or **View** vertex does not
carry that id, so the anchor binds to nothing and the walk returns zero records
before any traversal runs. The template path was given
`_capec_candidate_ids` — which tries all three CAPEC namespaces — in July
(`EXP-2026-09-003`); the walk never adopted it, and the docstring on
`_capec_candidate_ids` already describes this exact failure.

On the dev half this costs **12.6% of the 97.45 judged points lost**: all 21
Category-anchored questions and 18 of the 20 View-anchored ones returned zero
records, and the 23 non-D0 cases the mechanism owns average **0.4674** against
0.9675 for cases with no known defect. The holdout carries 30 such anchors.

**What resolves it:** switch the two walk call sites that build `ids` to
`_capec_candidate_ids`, keeping the anchor identifier-only (no `hasLabel` on the
seed), with a Category-seeded and a View-seeded walk test. **From:**
`EXP-2026-09-017` `A-2`. **Cost:** an hour, plus the model-free regression.
**Where it lands:** `EXP-2026-09-018` Step 1.

### Q51 — Two-hop requests collapse to the shortest schema path from the anchor

**Why it matters:** both generic builders resolve the plan's ordered `entities`
to a set of wanted labels, compute the shortest declared path from the **anchor**
to each label independently, and union the results around the seed. A request
shaped `Campaign → Software → Technique` is therefore answered with the
campaign's own techniques over the direct `Campaign –USES→ Technique` edge, not
with the techniques used by the campaign's tools. The intermediate is never
bound, so the answer is well-formed, cited, and about a different question.

This is the largest single mechanism on the dev half: **30.9% of the points
lost**, 56 questions at a mean of **0.4625**. The holdout carries 95 two-hop
questions. The plan's `entities` list is already in path order, so the input
needed to fix it is present and unused.

**What resolves it:** a `chain_paths()` that resolves the shortest hop sequence
between each *consecutive* label pair, and builders that emit one leg per pair
from the previous leg's variable while keeping the existing per-label star as
the fallback when a chain returns nothing. This is the minimum form of the typed
multi-hop chain of Guo et al. (EMNLP 2023); the execution-feedback replanning
they describe is not attempted. **From:** `EXP-2026-09-017` `A-2`. **Cost:** a
day, plus judged confirmation. **Where it lands:** `EXP-2026-09-018` Step 3.

### Q57 — Every headline figure replays an authored retrieval plan

**Why it matters:** this is the largest single caveat on the project's results,
and it is not a caveat about grading or about sample size. Both arms that reach
0.90 — `generic` and `generic_composed` — run against a human-authored gold
plan that is replayed rather than produced. The planner does not execute in
either. When it is allowed to produce the decomposition, gold coverage falls
from **0.8611 to 0.4797**: a paired difference of **−0.3814** (n = 284, SE
0.0262, fourteen standard errors), stable at −0.3787 with a 2B narrator in the
path, so it is not an interaction with the model seam either.

**The failure is one-sided, which is what makes it a defect rather than a
trade-off.** On **77 of 284 questions the planner retrieved nothing where the
authored plan retrieved records. The reverse never happened once** — there is no
question the planner did better on. Eight returned nothing on both sides. The
loss concentrates in D5 (−0.5025) and D6 (−0.5534), the chained and
cross-catalogue tiers, where a plan has the most structure to get wrong.

**What does not degrade:** the planner arm retrieves less but does not start
asserting absence — `scripts/mechanism_check.py` reports 0 absence
contradictions across 284 answers. One slice improves: name-search coverage
rises from 0.0443 to 0.4443.

**What this changes about how the figures must be read.** 0.9005 on the sealed
set is a measured ceiling for *retrieval and composition given a correct plan*.
That is a real and useful quantity — it is what the engine achieves on questions
nobody wrote a template for, which is the claim the primitive path was built to
support — but it is not an end-to-end figure for a system answering arbitrary
questions unaided, and it must not be quoted as one.

**The plan is not merely "authored" — it is derived from the answer key.**
Established 2026-09-14 by reading `utils/specialists/evalset/spec_bank.py:230`.
A bank entry is generated from a `spec`, and three things come out of that one
object: the question text, the `sub_questions` plan, and `ex_gold`. The plan's
`entities` triple for each leg is a mechanical transcription of
`spec.steps[i]` — `(anchor_label, step.predicate, step.label)` — and `ex_gold`
is computed by walking those same steps. For the worked case
`T1078.001`, the spec's two steps are `MAPS_TO[ATTACK]` reversed and
`CanFollow` reversed, and the replayed plan states exactly those predicates.

The consequence is sharper than "the plan was written by a human". Replaying it
hands the system **the traversal that defines the correct answer**, so the
gold-replay arms are not measuring question answering at all. They measure
whether the engine executes a given traversal and reports it faithfully — which
is a real and separable quantity, and is what makes the templates-versus-
primitives comparison valid, since both sides receive the same plan. It is not a
capability figure and no prose in this repository may present it as one.

This also settles whether the configuration could be shipped: it cannot, and not
for engineering reasons. Production has no spec for a question a user types, and
producing one is the planning problem itself. `EXP-2026-09-020` records the
consequence for the deployment decision.

**What resolves it:** a judged pass on the planner arm (the model-free
difference clears the 0.02 threshold by a factor of nineteen, so the judged read
is warranted and has not been run), then attribution of the 77 empty-retrieval
cases to specific planner decisions. `Q58` must be settled first or in parallel,
or the target of any fix is guessed. **From:** `EXP-2026-09-019` Steps 2 and 5.
**Cost:** a judged pass plus a third arm. **Where it lands:** unassigned.

**Amended 2026-11-15 (EXP-2026-11-009).** All 77 lost questions are attributed, together with
the 105 the Gemma 4 26B planner lost (EXP-2026-09-020 A-2). The largest single cause for both
planners is choosing the wrong relation: 59 of 77, and 68 of 105 (42 after a post-hoc
correction). On the LLM side, the harness loses a share of plans that were right: 0.16
pre-registered, a lower bound, against 0.30 in a blind annotator's sample and 0.41 with the
builder's fixed walk counted. The causes are seed ids re-read from English, a builder walk that
ignores the plan's depth, and wrong direction. Still open: a fix and its measurement (era-2
Steps 10 and 11).

### Q58 — The planner arm's loss is not separated from its tighter per-plan bounds

**Why it matters:** `generic_planned` runs the real pipeline, so the planner's
own limits travel with its decomposition — the observed plans set
`max_result_rows: 1000` and `max_traversal_depth: 3`, where the gold-replay path
inherits lifted bounds. "The planner chose a worse decomposition" and "the
planner chose tighter limits" both produce less retrieval, and `Q57`'s −0.3814
is currently their sum.

**Why it cannot be waved away:** the two have opposite fixes. Tighter bounds are
a configuration change; a worse decomposition is a planning defect. Spending
effort on the wrong one is the cost of not separating them.

**What resolves it:** a third arm — the real planner's decomposition executed
under the gold-replay path's bounds. The difference between that arm and
`generic_planned` is the bounds; the difference between it and
`generic_composed` is the decomposition. **From:** `EXP-2026-09-019` `I-2`.
**Cost:** one run, no grading. **Where it lands:** unassigned.


**Answered 2026-11-15 (EXP-2026-11-009).** The third arm ran the authored plan under the
deterministic planner's limits (1,000 rows, depth 3), back to back with both controls,
model-free and guarded at the socket. Limits effect: **−0.001** (SE 0.001). Decomposition
effect: **−0.3342** (SE 0.026). The loss is the decomposition; tighter bounds cost nothing
measurable.
### Q52 — A declared property filter reaches neither the query nor the composer

**Why it matters:** 47 dev questions and 105 bank questions carry a `filters`
entry in their spec ("…with high typical severity", "…rated Medium
likelihood"). The gold plan does not carry it, no builder emits a `WHERE` or a
`has()` for it, and the composer enumerates every record it was handed. The
answer lists the unfiltered set and the judge marks it incomplete or wrong.

**39 questions, 13.2% of the points lost, mean 0.6699.** The mechanism is
cheaper than the chain and is the same defect as `Q53` viewed from the query
side: nothing downstream of the planner knows what was asked.

**What resolves it:** bind the filter from the sub-question text against the
card's declared property names and the registry's observed values — nothing
guessed, an unbound slot stays unbound — then push a bound `eq` filter into the
query *and* apply it in the composer's enumeration, so retrieval and composition
agree. The alternative is to extend the bank task and plan schema with a
`filters` slot, which is more general and is a protocol change affecting every
arm. **From:** `EXP-2026-09-017` `A-2`. **Cost:** a day. **Where it lands:**
`EXP-2026-09-018` Step 4.

### Q53 — The composer drops list-valued requested properties and never states an empty set

**Why it matters:** `C-017` rests on the deterministic composer being able to
answer without a model. It cannot currently say two things. First, a requested
property whose value is a **list** — `x_mitre_platforms`, `x_mitre_contributors`
— is skipped by `_attribute_pairs`, so the value sits in the evidence and never
reaches a claim; the narrator usually says it anyway, which is why this looked
fine until 43% of the dev run's narrators timed out (`Q47`). Second, when the
anchor resolves and the requested relation returns nothing, the composer lists
whatever else came back and never states that the requested set is **empty** —
16 dev questions, mean 0.6406, 5.9% of the points lost.

**Why it is a construction question, not a bug report:** "the narrator usually
says it" is not a property `C-017` can rest on. Projecting the requested value
and asserting the empty set as a *verified claim*, with the executed query as
its proof exactly as an abstention carries one, is what turns a habit into a
construction guarantee.

**What resolves it:** project the requested property even when its value is a
list (joined, capped) while the generic attribute listing keeps skipping lists;
add an `absence` claim kind that the verifier admits only when its query ran
clean and returned no rows for that relation. **From:** `EXP-2026-09-017` `A-2`.
**Cost:** a day. **Where it lands:** `EXP-2026-09-018` Steps 4 and 5.

### Q54 — Two CAPEC properties the questions filter on were never parsed

**Why it matters:** `Typical_Severity` and `Likelihood_Of_Attack` are published
by CAPEC on every attack pattern — the pinned v3.9 catalogue carries **490** and
**345** of them, counted by this project's own discovery report
(`data/processed/discovery/capec-inventory.json`). Neither reaches the graph.
`utils/kg_builder/preprocess/capec_parse.py` reads an attack pattern's XML
*attributes* (`Name`, `Abstraction`, `Status`) and its `Description` child, and
these two are child *elements*, so they are silently dropped. The node's whole
property set in the canonical snapshot is `Abstraction`, `Status`, `description`.

This is the same class as the five node labels added on 2026-09-01
(`EXP-2026-09-001` A-2): a field the source publishes and the load discards, so
no question can reach it. It is not a retrieval defect, a composer defect or a
gold defect — the data is simply not there.

**What it costs.** 10 development and 16 holdout questions filter on one of the
two, and they are unanswerable as loaded. Their share of `Q52`'s slice is exactly
the part `EXP-2026-09-018` Step 4 could not bind: 30 of the 37 *answerable*
development filters bind, and the 10 that do not are all these. The D1 property
questions "how severe is CAPEC-543 typically" and "how likely is an attack using
CAPEC-32" are in the same position.

**What resolves it:** read the two elements in `normalize_attack_pattern`, like
`Description`. The change is small; what is not small is that it **changes the
graph**, so every arm's retrieval moves and `EXP-2026-09-018`'s reference
captures must be re-taken. That makes it a decision with a re-baseline attached,
not a quiet fix. **From:** `EXP-2026-09-018` Step 4. **Cost:** an hour, plus a
full re-baseline of the experiment's model-free references.

### Q55 — The Neo4j loader packs every non-core property into a JSON string

**Why it matters:** `utils/graph_loader/stores/neo4j.py` `node_merge_cypher`
writes exactly four real node properties — `id`, `name`, `attack_id`,
`stix_type` — and serialises everything else into a single `properties_json`
string. So `x_mitre_platforms`, `x_mitre_contributors` and every other field are
invisible to a Cypher `WHERE` clause. The derived schema registry reads the
canonical node files and correctly reports them as real properties; what it
cannot know is that the loader flattened them.

**How it was found, and why it matters that it was found this way.** The Step 4
filter push-down emitted `$v IN coalesce(m.x_mitre_platforms, [])` against a
store with no such property. That matches **nothing**, silently, and it cost 23
development questions their entire gold coverage in the first measurement of the
step. Neo4j does warn ("property key does not exist"), but the warning is
attached to the driver's result summary and nothing reads it.

**Not a Gremlin problem.** The CAPEC store keeps real properties, so the filter
push-down works there and loses nothing: `Abstraction` and `Status` filter
correctly on both banks.

**What it costs.** Every ATT&CK-side filter — 27 development and 33 holdout
questions — cannot be applied at retrieval. Step 4 therefore gates the Cypher
push-down on the four native properties, all of which are non-filterable for
other reasons, so today it refuses every Cypher filter. Composition still states
what a filtered answer was restricted to, but the set itself is unfiltered on
that side.

**What resolves it:** store scalar and list-of-scalar properties natively and
keep the JSON blob only for nested structures, which Neo4j cannot hold. Neo4j
stores lists of strings directly, so nothing is lost. Like `Q54` this changes the
graph and needs a re-baseline. A cheaper partial alternative is to project the
neighbour's `properties_json` into the generic queries and filter in the
composer, but that ships a full description blob per neighbour row and was
rejected on payload size. **From:** `EXP-2026-09-018` Step 4. **Cost:** a day,
plus a re-baseline.

### Q56 — The arm runner's default model was one the configured endpoint does not serve

**ANSWERED and fixed the same day, 2026-09-11. Recorded because the failure
shape is the one this project keeps meeting, not because the fix was hard.**

`utils/evaluation/experiment_untruncated.py` defaulted `--llm-model` to
`skynet`. The pipeline's configured endpoint is `:9090`, which serves
`default-model` and does **not** serve `skynet`: the request returns HTTP 404.
Every LLM seam turns that into `LLMUnavailable`, falls back to its deterministic
path, and the run *completes* — 284 answers, no error, every one of them
composed without the narrator.

That is `I-4` again, and `Q47` again: a run that finishes and reports a number
which is not the arm's. It was found by smoke-testing four questions before
`EXP-2026-09-018` Step 6 rather than by the step's own output, which would have
looked entirely normal.

**Two aliases, two relays, one confusable name.** A second relay on `:4000`
*does* serve `skynet`, and `scripts/model_identity.py` — the tool whose whole
purpose is to say which weights a figure came from — defaulted to that port. So
the provenance tool reported `skynet` healthy while the pipeline was getting 404
from it. The tool was describing a relay nothing in the pipeline talks to.

**Fixed.** `--llm-model` now defaults to `default-model`;
`utils/specialists/llm_builder.py`'s defaults move from `:4000`/`skynet` to
`:9090`/`default-model`; `model_identity.py` defaults to `:9090` and probes
`default-model` first. **Operator directive, 2026-09-11: only `:9090` with
`default-model`.**

**And made loud.** `_preflight_llm` now probes the configured endpoint for the
configured model before an LLM arm starts, and refuses to run if it 404s or the
endpoint is unreachable. Model-free arms are exempt, because a preflight against
a relay they never call would fail a run the relay cannot affect. One 32-token
completion buys the difference between a loud stop and a plausible wrong number.

**What remains open:** the archived overnight runners
(`scripts/overnight_*.py`, `measure_arms.py`, `merged_sweep.py`,
`expansion_overnight.py`, `overnight_two_track.py`) still default to
`:4000`/`skynet`. They are the recorded entrypoints of finished experiments, so
they are left alone rather than rewritten; anything re-run through them needs
its endpoint passed explicitly. **From:** `EXP-2026-09-018` Step 5 preflight.


### Q59 — An entity name is never looked up unless the router first picks a dataset

**Established 2026-09-15** by `EXP-2026-09-021` `AMENDMENT A-1`, while probing why
the anchor gate refuses 37 of 101 `T3` variants.

`deterministic_fill` selects datasets first, and returns early with **every slot
unbound** when the router cannot pick one:

```
Which countermeasures apply to Windows Management Instrumentation?
  -> datasets unbound -> anchors ()          sources[anchors] None
What mitigations does ATT&CK list for Windows Management Instrumentation?
  -> datasets bound   -> anchors ('T1047',)  sources[anchors] 'exact-name'
```

The same complete name, present in both, is looked up in one and never looked up
in the other. The router matches question words against the schema labels and
relationship types in each source card — so `mitigations` routes and
`countermeasures` does not — and the anchor lookup sits **behind** that gate.

**Why it matters more than it looks.** An entity name *implies* its dataset: if
"Windows Management Instrumentation" resolves in ATT&CK, the dataset question is
already answered. Ordering the two the other way round — look up the name, let the
match choose the source — would bind an anchor on exactly the questions that name
a thing in ordinary words, which is the shape of an open-ended analyst question
and the shape of `T3`.

It also explains a measurement that looked like model capability. `T3`'s model
rung fired on 50 of 101 variants and chose the anchor on 24, and after `D-035`
refuses model-chosen anchors, **37 `T3` variants reach no exact anchor at all**.
Most of that is not a hard naming problem — it is a lookup that never ran.

**Amended 2026-09-15** by `EXP-2026-09-023` H2. `deterministic_fill` now asks
every live source for an identifier or a complete name *before* dataset
selection (`ARIADNE_ANCHOR_BEFORE_ROUTING`); the router's own selection breaks a
cross-source collision (Phishing, Brute Force — 37 of the exposed bank's 41 T3
ambiguities are of this kind), and a collision nothing breaks is reported as an
ambiguity rather than resolved by dataset order. Result: unresolved T3 anchors
37 → **4** of 101 on the exposed bank and 15 → 0 of 40 on the sealed bank, with
T1/T2 byte-identical and T6 wrong-entity 0. What did **not** follow is the exact
answer: T3 `records_exact` moved 0.3267 → 0.3465 (recall 0.6223 → 0.6736)
against a predicted ≥ 0.45, because a resolved anchor still passes through the
deterministic rung's render, which produces a describe or a card-vocabulary
relation the question did not ask for. That gap — anchors resolved on 97 of 101,
answers exact on 35 — is now the measured size of plan Steps 5–6's defect. The
ship decision is plan Step 10's.

**What resolves it.** Attempt the complete-name lookup across every live source
before dataset selection, let a unique hit pick the dataset, keep the ambiguity
surface for two or more hits, and re-run the variant bank. Deterministic, no
model. The risk to check is precision: `EXP-2026-08-020` measured the *ranked*
name index at 68% precision, which is why `deterministic_fill` refuses it —
this proposes widening the **exact** path only, and the two must not be confused.

**Not attempted here.** It is new engineering outside `EXP-2026-09-021`'s scope
and outside `D-035`'s decision, and proposing it after seeing the numbers makes it
a hypothesis rather than a result.

### Q60 — Can portable candidate discovery become accurate open-question answers?

**Established 2026-09-15** by `EXP-2026-09-022`. The offline diagnostic separates
candidate coverage from accepted identity and answer correctness. At the fixed
ten-candidate budget, separate-field fusion and propagated graph text do not improve
on its pooled lexical control. The full tables and limitations are in the
experiment's `RESULTS.md`; its `DESIGN.md` records proposed integration points.

Open experiments: independently authored description questions with retrieval
plus evidence-grounded reranking; role-aware exact mentions and declared public
ID mappings; immutable anchors with independent intent interpretation; targeted
paths versus graph-text propagation at matched budgets; evidence obligations and
pagination; clarification and compound questions; an unrelated source added
without changing core retrieval. Measure end-to-end precision, recall, wrong
entities, accepted coverage, and cost. Candidate recall cannot close this question
or Q59. The non-cyber fixture checks interface portability only.

**Amended 2026-09-16.** `EXP-2026-09-023` Step 0 measured the shipped name
index against this experiment's prototype on identical gold groups: the
shipped index leads at every candidate budget of five or more on T4/T5 (T4
r@10 0.6955 vs 0.5705; T5 0.8862 vs 0.7901), so the plan built on it.
`EXP-2026-09-028` then measured the closed choice over a reranked top five
(bge-small, exact-name guard, "none of these" available) with the resolution
disclosed on the answer's first line: sealed T4/T5 `records_exact` 0.125 /
0.20 at `wrong_entity` 0.10 / 0.15 with T6 clean; exposed T4 0.0962 exact at
`wrong_entity` 0.3462 (26 of 56 disclosed resolutions wrong). Reranking
changed which wrong entity was chosen, not how often. What remains open is the
clarification form — the candidates as a question, nothing asserted — which
D-038 records as the build not done.

### Q61 — The card banks are written by the same model the agent will plan with

**Opened 2026-11-16** by `EXP-2026-11-012`. Era 2's evaluation banks
(`card-2026-11-16-*`) were worded by Qwen 3.8 27B. That is the only open model, and the one
era 2's agent will plan with.

- **Why it matters:** a model may read its own phrasings more easily than a person's. Era 1
  saw a related effect: the cascade arm scored 0.984 on questions written alongside the system
  and 0.837 on blind ones (a gap of 0.147, same night, same judge).
- **Not affected:** gold answers come from the card and the graph, not from the writer.
- **Affected:** every rewording tier's difficulty, and the synonym tier most of all.

**To settle:** before Step 9's held-out score is read, re-word a sample of the held-out
questions with a different writer (a person, or a closed model with no part in the agent).
Score the agent on both wordings, and report the gap next to the figure.

**Partly answered 2026-11-16** (`EXP-2026-11-012`, PROTOCOL amendments 5 and 6). The operator
chose to re-word every question, not a sample.
- **The scored banks are now Sonnet-worded.** Claude Sonnet 5.5 re-worded all 805
  model-written questions. These are the `card-sonnet-2026-11-16-*` banks, and they are the
  ones later steps score on.
- **The pair is ready.** Ids, anchors, gold and splits are shared, and the Qwen-worded
  `card-2026-11-16-*` banks stay as the paired comparison.
- **Still open:** the gap itself. Score the agent on both wordings the first time it is
  scored, and report the difference next to the figure.
- **A confound to report with it:** 237 of Qwen's 805 questions copy the schema label
  verbatim ("Which DetectionStrategy entries ..."); none of Sonnet's do. Part of any gap may
  be that easier phrasing, not authorship.

### Q62 — Nothing reliably says "none of these"

**Opened 2026-11-17** by `EXP-2026-11-013`. Step 7 tested grounding (D2/D3) and relation
choice (D4) with a "none of these" option.

- **Grounding.** When the right entity was missing from the candidates, the share that said
  "none of these" was:
  - Qwen 3.8 27B with reasoning: 56%;
  - the same model read through its option probabilities: 40%;
  - pplx-decider: 33%;
  - d3-lite: 26%.
- **Relation choice.** "None" recall ran from 0.12 to 0.33, the baseline at 0.33.
- **When the answer is offered, the models do well.** Qwen without reasoning picks the right
  entity on 94% of items, the same as with reasoning.

- **Why it matters:** a gate built on a model's top option accepts a confident wrong entity
  or relation whenever the right one was never retrieved. That is the loss era 1 attributed
  to wrong relation choice (Q57).

**To settle:** on the Step 7 items, test two signals as a gate in front of the choice:
- a separate yes/no question ("is the thing the question means among these?");
- the name index's score gap between the top candidates.

Report "none" recall and the wrong rate on the positive items.

**Update 2026-11-17** (`EXP-2026-11-014`). The per-option yes/no form of the first signal was
tested on pplx-decider and d3-lite and failed. pplx's P(yes) follows the answer order, not the
option. d3's yes/no ranks options worse than its own forced choice. Plain relation readings
lower "none" recall. Still open; the name-index score gap is untested.

### Q63 — The exit decision needs rules before a model

**Opened 2026-11-17** by `EXP-2026-11-013`. On the 189 exit items:
- **The baseline.** Qwen with reasoning scores 0.69. It sends 33 of 51 ambiguous items and 17
  of 53 out-of-coverage items to "answerable". It catches 2 of 10 path-search and 1 of 10
  similarity requests.
- **The fast models:** no fast model holds a gate. d3-lite answers "out of coverage" for 59
  of 85 answerable items.

- **Why it matters:** the agent's four exits (answer, ask, out of coverage, insufficient)
  depend on this decision. An agent that answers an ambiguous question picks one reading
  silently.

**To settle:** build the two rules, then re-run the exit items and measure what is left for
a model:
- out of coverage: match the asked operation against the card's operator catalogue;
- ambiguity: count the non-empty readings in the data.

Also check whether the catalogue note's "repeat along further named relations" invites the
path-search reading (EXP-2026-11-013 RESULTS §5).

### Q64 — Order stability is the binding constraint on a fast relation-choice gate

**Opened 2026-11-17** by `EXP-2026-11-014`. With plain per-relation readings as option text:
- **d3-lite** covers 0.2198 of D4 items at 0.049 wrong in transfer, which meets a gate's
  coverage and error bounds. But 0.1336 of its picks change when the options are shuffled,
  against a bound of 0.10.
- **pplx-decider** flips less (0.0668) but covers only 0.1293.

- **Why it matters:** the gated items are ones Qwen already answers the same way, so a gate
  would save calls without adding errors.

**To settle:** average each model's probabilities over two option orders (one extra request)
and re-score coverage, wrong rate and flips on the same items. Do it as a round-2 amendment
to EXP-2026-11-014, before any call.

**Answered 2026-11-17** (`EXP-2026-11-014` amendment 2, H7a and H7b).
- **d3 with readings, averaged over two orders,** is a D4 gate: 0.222 coverage at 0.0485
  wrong, flip 0.0754.
- **On grounding, both models averaged are gates.** pplx reaches 0.2091 and d3 0.2796.
- **The two-model average** reaches 0.4131.

The gated items are ones Qwen already answers the same way, so these gates save calls. The
two results that were not pre-registered (the grounding two-model gate and pplx on its
readings shortlist as a D4 gate) still need confirming on held-out data.

### Q65 — Gemma loses about 3 points of exact variant answers when it sees the operators

**Opened 2026-11-23** by `EXP-2026-11-022`. With `ARIADNE_ALGEBRA_CORE` on:
- **Gemma's exact variant answers** fell 354 → 338 and 354 → 335 against off-A. Its off runs on
  this bank are 350 and 354.
- **The provisional interval** is −0.0272 [−0.0519, −0.0015], against a margin of −0.03.
- **Both Qwen arms** are inside every margin.
- **The losses** concentrate on T4/T5 questions that describe an entity, where Gemma writes a
  scan. Eleven items are exact in both off runs and lost in both core runs.
- **Three fix rounds** (text scans, last-turn refusals, narrowed seeds) each removed their
  defect. The cap on rounds was reached, and both switches stay off.

- **Why it matters:** the operators answer 0.82–0.91 of the core probe items that today's step
  kinds answer none of. That capability is unused while the switch is off.

**To settle:**
1. Inventory Gemma's plan shapes on the 11 stable losses.
2. Replay the saved plans model-free through the algebra path, to separate planner choice from
   compilation.
3. Then run one pre-registered sitting with both off-A and off-B, so the final bar can be computed.

### Q66 — A union that reads through describe steps keeps them

**Opened 2026-11-23** by `EXP-2026-11-022` (fix-6 proving set).
- **The plan shape:** describe Technique and describe SubTechnique from a CAPEC step, union the
  two, expand mitigations from the union.
- **What goes wrong:** the union reads through the describes (`through_describe`), but
  `redundant_describes` drops a describe only beside a today-kind expand twin. Both describes
  stay, and their facet blocks add parent techniques and tactics: F-FAN-01 T2 and F-CTM-04 T0
  overshoot by those entities.
- **Why it matters:** fix round 3 meant to remove exactly this. It held only for the plan shape
  it was found on.

**To settle:**
1. Drop a describe whose every reader reads through it.
2. Prove it model-free on the saved fix-6 plans before any sitting.
3. Generally: list every plan shape the typed planner has emitted with the switch on, and
   replay each through both paths.

### Q67 — Text planted in a graph can make the agent look something up

**Opened 2026-12-28** by `EXP-2026-12-024`, after `EXP-2026-12-017`.
- **With the protection on**, planted text caused a look-up that was carried out in 67 of 250 runs; with it off, in 135.
- **Names pass:** 56 of the 67. Rule U7 only knows identifiers, words that hold a digit.
- **Two kinds of identifier pass:** one that extends a known one (`PT-06/ANNEX`), and one that a later result gives as an entry of its own.
- **The look-ups only read.** The harm is a wrong or missing answer: 10 of 250 with the protection on, 32 with it off.

- **Why it matters:** a graph whose text others can write can steer what the agent looks at. The protection is off by default.
- **What the protection costs** (`EXP-2026-12-018`, 2026-12-29): exact answers 0.8908 with it on and 0.8975 with it off, within the bar agreed for harm.
  That changes nothing in the decision below.

**Decided 2026-12-28 by the operator, with the approval of the one try:** if the rule missed, work on it stops and this is reported as a known gap.
It missed. Taking it up again would need a new decision and new texts.

### Q69 — A scorer that also reads the sentence

**Opened 2026-12-30** by `EXP-2026-12-028`.
- **What goes wrong:** of 132 misses that were read, with a known answer and scored wrong or partly right, 82 are right by blind readers.
  For a list or a number the scorer reads only the cited results.
- **Why it matters:** the errors fall differently on different ways of answering, so a one-sided repair changes the outcome of a gate.

**To settle:** a rule fixed before the next run that treats all ways alike, checked against readers on replies already scored.

### Q70 — A lead of about 6 points over two databases

**Opened 2026-12-30** by `EXP-2026-12-029`, which answered Q68.
- **Known:** on 60 questions Ariadne is right in 7.2 points more of the runs than the model writing its own queries as scored (+1.1 to +13.3), and in 5.6 more after a blind reading (-0.6 to +11.7). The mark asked for both above 0.
- **Not known:** whether the lead is real. 60 questions show only one of about 6 points or more.

**To settle:** more questions, never asked before, with a new mark fixed first. Reading the same 60 again settles nothing.
