# Research Decisions

ADR-style, dated, **append-only**. One entry per research decision: metric
choices, baseline selection, dataset exclusions, scope cuts, framing.

Reviewers ask "why did you use X?". This is where the honest answer already
lives, written at the time rather than reconstructed under pressure.

Add entries with [`templates/DECISION.md`](templates/DECISION.md). Never edit an
existing entry — supersede it with a new one that names the entry it replaces.

---

## D-001 — Primary metric is judge-scored correctness, not the four `goals.md` metrics

**Date:** 2026-07-26
**Context:** The project's stated end-to-end metrics — cross-source answer
accuracy, mapping recall, provenance correctness, analyst inspectability — all
read 1.0 while an independent panel scored the same answers at 0.8946
correctness with hallucinations in 11 of 120.
**Options:** (a) keep the four `goals.md` metrics as primary, since they are
deterministic and reproducible; (b) adopt judge-scored correctness as primary and
demote the four to secondary; (c) report both as co-primary.
**Decision:** (b). Judge-scored correctness is primary; the four `goals.md`
metrics are reported as secondary and explicitly labelled as what they are.
**Consequences:** The primary metric is now non-reproducible — it depends on an
LLM judge whose verdicts are not stable across runs. That cost is accepted
because three of the four alternatives are self-consistency checks that a
confidently wrong pipeline passes. Every reported correctness figure must name
its judge run. See C-009.

## D-002 — Evaluation is cross-model by construction

**Date:** 2026-07-26
**Context:** The first end-to-end evaluation had `skynet` grading answers
`skynet` wrote. Independent grading found faithfulness 0.956 against a
self-reported 0.973 — the self-preference bias the concern predicted.
**Options:** (a) keep self-judging, it is cheap and local; (b) grade with a
different model; (c) human annotation.
**Decision:** (b). One independent Sonnet 5 agent per answer, given the gold
assertions *and* the full retrieved evidence. 840 agents across the seven study
runs, plus 120 for the Arm G control.
**Consequences:** Expensive, and it introduces a dependency on a commercial model
in the evaluation path. It also means self-judged numbers already in the
repository cannot be compared with post-decision numbers. (c) remains
unaddressed — there is still no human-versus-judge agreement statistic, which a
reviewer will ask for. Tracked as Q6.

## D-003 — Both inter-arm deltas are reported treated-minus-reference

**Date:** 2026-08-04
**Context:** The study reports two effects — disabling templates, and swapping in
LLM planning — and they were being quoted with inconsistent signs and, in one
plan document, with the letters reversed ("F − G delta (−0.357)"; F − G is
*positive*).
**Options:** (a) report each delta in whatever direction reads naturally;
(b) fix a single convention.
**Decision:** (b). Treated minus reference, always, so both effects are negative
and directly comparable: templates **G − F = −0.3568**, planning
**B − C = −0.1185**.
**Consequences:** Some prose elsewhere in the repository still carries the old
labels and is now wrong on its face. Those documents are dated records and are
not edited in place; this entry is the correction of record.

## D-004 — Arm G is a generic-primitives control, not a free-form-generation baseline

**Date:** 2026-07-26
**Context:** Arm G disables every hand-written intent template, leaving only
schema-driven primitives. It is tempting to describe this as "the LLM writes the
queries instead", which would make it the baseline the paper's headline claim
needs.
**Options:** (a) describe Arm G as a text-to-query baseline; (b) describe it
precisely as a generic-primitives control and state that the free-form baseline
does not exist.
**Decision:** (b). **No LLM writes Cypher or Gremlin in any arm of this study.**
**Consequences:** The paper's intended headline claim (C-012) has *no* supporting
experiment, and the ledger says so. This is the single most consequential honesty
decision in the record: (a) would have made the paper look finished and would not
have survived a reviewer reading the harness.

## D-005 — No baseline system was implemented, and this is recorded rather than worked around

**Date:** 2026-08-03
**Context:** Not one alternative system has ever been implemented or run. Every
comparison in the record is Ariadne against Ariadne.
**Options:** (a) frame inter-arm contrasts as though they were baselines;
(b) build a baseline before publishing anything; (c) record the absence
explicitly and treat the two missing baselines as named backlog items.
**Decision:** (c) now, (b) before any archival submission. The two required
baselines are the free-form text-to-Cypher/Gremlin system (C-012) and the
merged-single-graph system (C-015).
**Consequences:** `baselines_compared` is empty in all eleven back-filled
manifests, and it is empty *truthfully*. No result in this repository may be
described as beating anything external.

## D-006 — The 120-question catalogue ships each question's `expected_template`

**Date:** 2026-07-26 (recorded 2026-08-06)
**Context:** Questions were authored alongside the templates that answer them,
and each carries the template it expects.
**Options:** (a) author questions independently of the templates; (b) accept the
coupling to get a computable gold set quickly.
**Decision:** (b), taken for build speed.
**Consequences:** Severe, and the reason C-001 is `partial` rather than
`supported`. The catalogue cannot distinguish capability from coverage, and no
number derived from it is a defensible headline until a blind holdout reports.
This decision is the direct cause of open question Q1.

## D-007 — Raw run artifacts stay in `docs/evaluation/`; the record stores pointers plus hashes

**Date:** 2026-08-06
**Context:** The seven-arm study's artifacts are 62 MB across 2,894 JSON files,
with single answer files up to 2.6 MB. The research record must stay cloneable in
seconds and reject anything above ~10 MB.
**Options:** (a) copy artifacts into each experiment folder; (b) adopt DVC or Git
LFS; (c) leave them in place and reference them by relative path plus SHA-256.
**Decision:** (c). Each experiment's `data/POINTERS.md` carries a directory hash
that folds every file's relative path and content digest in sorted order, so a
rename counts as a change.
**Consequences:** The record depends on `docs/evaluation/` not being reorganised;
if it moves, every pointer breaks at once — which the validator will catch, but
only after the fact. (b) was rejected because adopting a new artifact-tracking
tool is an explicit non-goal of this retrofit.

## D-008 — The append-only rule binds completed experiments, not the ledgers

**Date:** 2026-08-06
**Context:** `docs/skills/global-project-rules/SKILL.md` rule 4 forbade editing
anything under `docs/research/` in place. The research record needs `INDEX.md`
regenerated on every commit and four ledgers that are living documents, so the
rule as written deadlocked the design.
**Options:** (a) keep the blanket ban and put the ledgers elsewhere, breaking the
one-canonical-location principle; (b) narrow the rule.
**Decision:** (b). Append-only binds **completed experiment folders** and
`audit-2026-08-03.md`. It does not bind `CLAIMS.md`, `DECISIONS.md`,
`OPEN_QUESTIONS.md`, `RELATED_WORK.md`, generated files, or an in-progress
experiment.
**Consequences:** The rule is now conditional rather than absolute, which is
weaker protection. Enforcement moves to the validator and CI rather than to a
flat prohibition an agent can read in one line.

## D-009 — Back-filled provenance is recorded as `unknown`, never reconstructed

**Date:** 2026-08-06
**Context:** Eleven experiments were back-filled from runs that predate the
record. Per-arm commits, seeds, and lockfiles were never captured.
**Options:** (a) infer plausible values from git history around the run dates;
(b) omit the fields; (c) record `unknown` / empty and explain in `ISSUES.md`.
**Decision:** (c). The manifest schema is deliberately strict about *absent*
fields and permissive about *unknown* values, so this is expressible rather than
a workaround.
**Consequences:** Eleven manifests carry `code.commit: unknown` and empty
`seeds`. That is visibly incomplete, which is the point — a back-filled
experiment with three known fields is more useful than one with ten invented
ones, and a reader can see at a glance which results are re-runnable.

## D-010 — Every arm is `n_runs: 1`, and no delta carries a significance test

**Date:** 2026-08-06
**Context:** Each arm ran once. Seeds were never recorded. The study reports
point estimates.
**Options:** (a) report the deltas with a test computed from per-question
variation; (b) re-run the arms with seeds before recording anything;
(c) record `n_runs: 1`, `std: null`, `statistical_test: null` and treat the
re-run as backlog.
**Decision:** (c). `std` is null rather than 0.0 throughout, to keep "measured as
zero variance" distinct from "one run, variance unknown".
**Consequences:** No inter-arm delta in this study can be given a p-value as
recorded — including the two headline deltas. Re-running seven arms with seeds
is roughly an hour of wall clock plus 840 judge agents, and is a decision for the
operator rather than something to trigger during a retrofit. Tracked as Q2.

## D-011 — Specialist execution stays strictly sequential, not `Send`-parallel

**Date:** 2026-07 (migrated here 2026-08-06 from the LangGraph orchestration plan
before that plan was deleted)
**Context:** LangGraph's `Send` API can run independent sub-questions
concurrently, which would cut wall clock on the LLM arms substantially.
**Options:** (a) enable `Send`-based parallel fan-out; (b) preserve strictly
sequential, `execution_order()`-driven semantics.
**Decision:** (b). Two reasons: sequential execution is what makes the committed
evaluation artifacts **byte-reproducible**, and dependent sub-questions are
seeded from producers' harvested join identifiers, so ordering is load-bearing
rather than incidental. Parallel execution also failed the snapshot gold, while
sequenced reproduces it.
**Consequences:** Arm A's 1.6 s is achieved *without* parallelism, so the 637×
speed advantage over the LLM arms is not an artifact of a concurrency choice.
Enabling `Send` later would change result ordering, timings, and the committed
baselines — it is a decision that invalidates existing artifacts, not a free
optimisation. The original plan flagged this as needing human input; it remains
open in that sense, and nothing in the record depends on it changing.

## D-012 — Documentation accuracy is a maintained property with a test behind it

**Date:** 2026-08-04 (migrated here 2026-08-06 from the documentation-accuracy
purge plan before that plan was deleted)
**Context:** Documentation was written alongside a system that moved. Several
load-bearing claims had stopped being true: the README sold an "agentic"
federated system whose specialists are in fact fully deterministic template
compilers, docs/purpose.md (since merged into `docs/ARCHITECTURE.md`, 2026-09-09) had the two specialists' roles **inverted** in its
flagship example, the `SPECIALIST_LLM_*` config block it implied was live had
zero read sites, and skill files pointed at a *web/src/* tree that no longer
exists and a *utils/logger.py* that never did.
**Options:** (a) fix the specific errors; (b) fix them and add a test that fails
when documentation drifts again.
**Decision:** (b). `utils/specialists/tests/test_docs_contracts.py` now checks
that every backticked repo-relative path a maintained doc cites exists, that
every relative markdown link resolves, that serialised wire shapes match the
dataclasses, and that each canonical skill has exactly one pointer per agent
folder.
**Consequences:** Documentation accuracy is enforced rather than trusted. The
cost is that moving a file now breaks a test — which is the intended behaviour.
Every defect that purge fixed was one this test would have caught.

---

## D-013 — Keep a malformed blind question rather than repair it (2026-08-09)

**Context:** During the blind holdout (EXP-2026-08-002), one of the 30 authored
questions came back incoherent. `H-SW-01` asks what techniques the
*sub-technique* T1555.005 implements, because the category description handed to
the Author ("the techniques a piece of software implements") presupposes a
Software anchor while the stratum's population is techniques. The defect is in
the category scheme, not in the sampler or the Author.

**Options:** (a) edit the question so it asks the coherent direction; (b)
discard the anchor and redraw from the seeded sequence; (c) keep it verbatim and
report every figure twice, with and without it.

**Decision:** (c). Editing an authored question after seeing its anchor converts
a blind question into a co-authored one, which is precisely the failure the
experiment exists to detect — and the result would still look like a number,
which is what makes that failure dangerous. Discarding is reserved by plan 02 §6
for anchors whose *gold computation* fails; this one's gold computed fine.

**Consequences:** Arm A reports 0.689 over n=30 and 0.709 over n=29; the
conclusion does not turn on the difference. The same reasoning governed the one
change that *was* made mid-run — a missing `join_key` in the Compiler was fixed
and logged as a deviation, because a defect in the harness is the same class of
thing as a crash, and §9 permits fixing a crash while forbidding fixing a wrong
answer. The line is: **the system's output is a result; the apparatus around it
is a bug.**

---

## D-014 — Apply the publication gate as written, at 0.011 below its threshold (2026-08-09)

**Context:** The Branch A §6 gate sets four bands on blind correctness. Arm A
landed at **0.689** against a `< 0.70` boundary, with a 95% CI of 0.550–0.817
spanning three of the four bands, and Arm F landed at 0.708 — in the band above.

**Options:** (a) apply the `< 0.70` branch as written on the primary arm; (b)
read the gate on Arm F, or on the interval, and take the friendlier branch; (c)
re-derive the thresholds now that the interval width is known.

**Decision:** (a). The plan states the thresholds are not renegotiated after
seeing the result, and a gate that moves once the number is in is not a gate.
Both mitigating facts — the 0.011 margin and Arm F's position — are recorded
alongside the decision as facts, not as grounds for choosing differently.

**Consequences:** Branch A Steps 6 and 7 do not proceed as written; the re-plan
takes the coverage-boundary framing, for which this run already supplies the
boundary. Separately: any future gate on a set this size should be stated as a
decision on the interval rather than on the point, because at n=30 this one
could not be resolved sharply and that was not visible when it was written.

---

## Superseded source documents

D-011 and D-012 record decisions originally written up in the
LangGraph orchestration migration plan and the documentation accuracy purge plan
under *docs/plans/* (paths deliberately not backticked — the files no longer
exist). Those plans, along with 51
others whose work had shipped, were deleted on 2026-08-06 to keep the repository
navigable; their decision content was migrated here first so no reasoning was
lost with them. `docs/plans/robustness/` and its `_overnight/` derivation
scripts are retained — they are live work and the provenance behind the recomputed
figures in every arm's `metrics.json`.
## D-015 — Revise the negative-case gold contract rather than revert the outer join (2026-08-18)

**Context:** Porting the outer-join bridge to `capec_maps_to` and `cwe_chain`
(the generic branch has had it since `EXP-2026-08-004`) changed what a "this
maps to nothing" question returns. The producer now retrieves the anchor with an
empty mapping list, where before it retrieved nothing. Eight committed golden
negative cases assert the old shape: `expect_empty` on records, and zero claims
on federated negatives.

The first consequence was a genuine honesty regression, not a test-expectation
mismatch. `_empty_ok_results` defined an honest empty as "no records", so with a
record present the producer stopped abstaining — and the answer described
CAPEC-16's metadata while never stating that it maps to no ATT&CK technique,
which is the thing the question asked. Fixed before this decision was taken: a
sub-question that declared a join key and came back with no join values is an
honest empty *for that join*, and its abstention carries the executed query.

**Options:** (a) revise the gold contract for negative cases; (b) revert the
template outer join and keep it on the generic branch only, accepting five blind
identifiers; (c) keep the join but suppress the descriptive claims, preserving
the pure-abstention answer shape.

**Decision:** (a), taken by the operator. A negative answer may now carry
supported, cited claims describing the anchor, and **must** still carry the
abstention that states the join came back empty, with the executed query as
proof. A new assertion kind, `expect_no_join`, replaces `expect_empty` on the
seven cases where the anchor genuinely exists — records are required, join
values are forbidden. `expect_empty` keeps its meaning for cases where nothing
exists at all (`A-NEG-01`'s nonexistent T9999 is *not* one of these, and an
early draft of this change wrongly flipped it).

**Consequences:** The honest-abstention property is unchanged in substance and
strengthened in wording — the statement now reads "returned CAPEC-16 with no
linked records" rather than the false "returned no matching records". But the
gold moved, and a moved gold is exactly what this project distrusts elsewhere,
so: the change is in the bank *generators*, not in the compiled JSON; it is
seven assertion flips with no gold value altered; and any figure quoted across
2026-08-18 must say which contract it was measured under. The alternative — gold
that asserts a retrievable pattern is unretrievable — would have been false in a
way no reviewer could check.

---

## D-016 — Widen the Neo4j relationship-name rule rather than rename CAPEC's edges (2026-08-20)

**Context:** The merged-graph counterfactual (C-015) needs ATT&CK and CAPEC in
one Neo4j. ATT&CK loaded; CAPEC's nodes loaded; CAPEC's relationships did not:

    ValueError: Unsafe Neo4j relationship type: 'CanAlsoBe'

`utils/graph_loader/stores/neo4j.py` admitted relationship types matching
`^[A-Z][A-Z0-9_]*$` while admitting labels matching `^[A-Za-z][A-Za-z0-9_]*$`
one line above. Ten of CAPEC's fifteen relationship names are ones this repo
invents — the source XML expresses those links by nesting a `<Mitigation>`
inside an `<Attack_Pattern>` rather than by naming the relationship, so there is
no name to copy — and they are screaming-snake by house style. The other five
(`ChildOf`, `CanPrecede`, `CanFollow`, `PeerOf`, `CanAlsoBe`) are copied
verbatim from the `Nature` attribute of the CAPEC XML. CAPEC had only ever been
loaded into Gremlin, which has no such rule, so MITRE's spelling met this
validator for the first time on 2026-08-19.

**Options:** (a) widen the relationship rule to match the label rule;
(b) normalise the five to `CAN_ALSO_BE`, `CHILD_OF` and so on at load time,
leaving the validator untouched; (c) abandon the merged counterfactual.

**Decision:** (a), taken by the operator on 2026-08-20 after the trade was
written up in `docs/evaluation/night2-2026-08-20/MERGED-LOAD-FINDING.md`.

**Consequences.** This is a change to a function named for safety, and it is
recorded as such rather than slipped in. What the rule blocks — backticks,
quotes, whitespace, punctuation, anything that could close the identifier and
continue the query — is unchanged; only letter case moved, and the label rule
beside it already permitted mixed case, so the codebase held no position that
mixed case was dangerous. `utils/graph_loader/tests/test_neo4j_store.py` now
pins both halves: the six names that must pass, and seven shapes (including a
literal injection string) that must still raise.

Option (b) was rejected on experimental grounds, not engineering ones. Renaming
would make the merged store name its relationships differently from the Gremlin
store holding the same data, so a query written against one would not port to
the other — inside the one experiment that is about whether queries port
between stores. It would have handicapped the merged arm in the comparison the
arm exists to inform, which is the same class of error as building a strawman
baseline. See D-004 on why that class of error is the one this record most
guards against.

## D-017 — The merged graph reconciles identifiers at load, and says so (2026-08-20)

**Context:** Building the C-015 counterfactual surfaced two places where the
merged store cannot answer at all unless something is decided, and both are
decisions about what the *merged condition* is rather than about how to make it
win.

**(a) Public identifiers.** Every schema-driven Cypher query anchors on
`coalesce(n.attack_id, n.id)`. ATT&CK nodes carry `T1047` there. CAPEC nodes
carry nothing — their public id is *derived from the node id* at read time by
the Gremlin normalizer. A merged store queried in Cypher has no read-time step,
so a seed of `CAPEC-66` matches nothing and the arm scores zero for a reason
that is about plumbing.

**(b) The mapping identifier.** CAPEC's ATT&CK taxonomy entries store the bare
number `1027.001` where ATT&CK stores `T1027.001`. The federated system
reconciles that at read time too, in the Gremlin normalizer's `maps_to` handler
(`f"T{entry_id}"` when `taxonomy_name == "ATTACK"`).

**Options:** (a) leave both, and report the resulting failures as the cost of
merging; (b) reconcile both at merge time, in the data; (c) reconcile at query
time in the Cypher path, mirroring the Gremlin code.

**Decision:** (b). Both values are written by `utils/kg_builder/merge.py`, and
the rule for (a) is *imported* from the Gremlin normalizer (`public_member_id`)
rather than restated, so the merged store's public-id surface is identical to
what the federated system reports — `CAPEC-<n>` and `CWE-<n>`, with composite
children keeping raw ids.

**Consequences.** Option (a) was rejected because it would have measured our
plumbing and reported it as an architectural finding — the strawman failure D-004
exists to prevent, in its most tempting form, since the strawman would have
favoured the conclusion the project already prefers. Reconciling identifiers
once at load rather than at every query is the merged design's own argument for
itself; refusing to let the merged arm make that argument is not neutrality.

Option (c) would have worked but puts a CAPEC-shaped rule inside the Cypher
normalizer that four federated arms also run.

**What travels with the claim.** The merged arm gets its cross-catalogue join
values from a *neighbour's* identifier, and the federated arms do not
(`_normalize_generic_neighbors`, gated on the card's `identity.subsumes`). That
asymmetry is deliberate and is a finding rather than a fudge: in a single-store
architecture the next hop is reachable without leaving the engine, and in a
federated one it is not. It must be reported as one of the things merging buys,
not hidden inside a normaliser. Measured effect on the blind set: consumer
sub-questions skipped for want of a join value fell from 7 of 30 to 3 of 30, and
the three that remain are the cases whose gold asserts `expect_dependency_skip`.

## D-018 — Score external benchmarks against an oracle, not against 1.0 (2026-08-21)

**Context.** Both external benchmarks predate the loaded ATT&CK 19.0. A missing
gold identifier is either the system's failure or the benchmark's staleness, and
a score cannot tell them apart.

**Decision.** Every external cell is read against an oracle that reads the
canonical artifacts directly — no plan, no specialist, no query engine — so it
bounds what any retriever over this data could return.

**Why it mattered immediately.** The oracle scores **0.607** precision on
CTIBench's `cti-ate`, returning 466 identifiers where gold lists 283. Without
it, that 0.393 would have been reported as an Ariadne result. It is the
benchmark being four ATT&CK releases old.

**Cost.** One more arm, and the discipline of never quoting a raw external
score without the ceiling beside it.

## D-019 — No language model in the primary metric (2026-08-21)

**Context.** Every headline figure in this project runs through a local judge
that has never been checked against a human. That caveat appears in every
report and cannot be removed by writing it again.

**Decision.** External gold is set-valued ATT&CK identifiers, so scoring is set
arithmetic. Recall, precision, F1 and exact match are computed by one regex and
two set operations. The judge is not invoked.

**Consequence.** These are the only figures in the record that survive the
judge being wrong. That is worth more than their sample size suggests.

## D-020 — Fetch the benchmarks, never commit them (2026-08-21)

CTIBench is CC-BY-NC-SA-4.0 and share-alike would follow a redistributed copy
into this repository's history. AttackQA is Apache-2.0 but is 7 MB of somebody
else's data. Both are fetched at pinned revisions into a gitignored cache; the
scores computed from them are ours and are committed.

## D-021 — Count what the data cannot answer, never drop it (2026-08-21)

14 of CTIBench's 60 rows name software this deployment does not hold — 13
Mobile, plus S0440, retired between the benchmark's snapshot and ATT&CK 19.0.
One further gold identifier is absent. These are excluded from scoring and
reported as a coverage figure. Silently dropping them would turn "we load
Enterprise only" into a better-looking score.

## D-022 — Gold granularity follows the benchmark, per benchmark (2026-08-21)

`cti-ate`'s prompt states that its gold excludes sub-technique identifiers, so
both sides of that comparison are rolled to parent techniques. AttackQA's gold
includes sub-techniques and is left alone. Applying one rule to both would have
manufactured either misses or false hits, depending on direction.

## D-023 — Give an external question the plan an internal one gets (2026-08-21)

**The mistake this corrects.** The derived plan first supplied only the two
endpoint labels, on the reasoning that naming a relationship would be doing the
planner's job. This project's own entries carry the relationship type too —
`H-SUB-01` has `["Technique", "SubTechnique", "HAS_SUBTECHNIQUE"]`.

Withholding it does not make the control purer. It hands external questions a
**weaker** plan than the internal comparison gets, which converts a harness
deficit into an apparent system failure — the exact error the experiment exists
to avoid making about somebody else's benchmark. It zeroed two question
families outright.

**Decision.** The derivation appends the relationship type. The run was stopped
and restarted; the first run's numbers are superseded and quoted nowhere.

**The general rule.** A control that gives the external condition less than the
internal one is not conservative. It is wrong in the direction that flatters the
conclusion you were hoping to draw.

## D-024 — Fix the composer's false labels, accepting that 21 recorded answers change wording (2026-08-21)

**The defect.** EXP-2026-08-010 caught the composer writing, of a piece of
software: *"S0512 (FatDuke) has 2 used techniques: G0016, C0023"*. G0016 is a
Group and C0023 a Campaign. ATT&CK's `USES` joins Group→Software,
Campaign→Software and Software→Technique alike, while `_REL_NOUNS` maps the
relationship to one noun. The identifiers were correct and retrieved; only the
noun was false — the worst shape this failure takes, because a reader has no way
to tell that the label is the part that lied. It was the last known fabrication
source in an otherwise deterministic path.

Two further bugs surfaced in the same function. The label fallback was
**count-blind**, writing "has 1 Skills". And it appended an "s" to the label
verbatim, writing "1 TaxonomyEntrys" — a type name with a plural bolted on.

**Decision.** All three fixed: a noun that asserts a kind is used only when the
neighbours are that kind (`_NOUN_EXPECTS`); the label fallback respects count;
and labels get spelled English forms (`_LABEL_NOUNS`).

**The cost, measured rather than assumed.** Unlike the template fix in
EXP-2026-08-012, this is not free. Re-running the deterministic arm over both
committed banks:

| | |
|---|---:|
| answers whose prose changed | **21 of 60** |
| identifiers named in the answer, unchanged | **60 of 60** |
| claim `entity_ids`, unchanged | **60 of 60** |

Not one identifier moved in any answer. Every text change is an improvement, and
two are outright grammar errors being corrected.

**Why ship anyway.** Unlike D-023's roll-up question, this has a correct answer:
the old text contained statements that were false about grounded identifiers.
Keeping a known falsehood to protect the byte-stability of a figure is the wrong
trade, and the figures rest on claim correctness rather than prose style.

**What travels with it.** Any judged figure computed over those 21 answers was
computed on the old wording. The scores are not invalidated — the claims and
their identifiers are unchanged — but a re-judge is the only way to state a
post-fix number, and none is claimed here.

## D-025 — The evidence reader's template coupling is part of the comparison, not an artifact (2026-08-23)

**Context.** The evidence reader dispatches on the column combinations the
templates produce. A free-form query that returns `group_id` + `group_name` and
nothing else normalises to nothing however correct the query and however real
the rows it returned. Seven of the free-form arm's thirty questions failed that
way in EXP-2026-08-008, which is the single ambiguity in C-012 — the study's
headline claim. Open question Q18 framed the fork precisely: either the coupling
is an artifact of our harness and the baseline should be measured without it, or
guaranteeing that a query's output is consumable is a genuine property templates
provide and the free-form arm should wear it.

**Options.** (a) Build a generic normaliser keyed on `<entity>_id` /
`<entity>_name` conventions rather than on template shapes, and report it as a
secondary arm. (b) Decide that the coupling is part of what is being compared,
and say so.

**Decision:** (b), with an enforcement test.

**Why.** A template library's value proposition is not only "the query is
correct" but "the query is *consumable by the pipeline that has to read it*". A
free-form generator that emits a correct query in a shape nothing downstream can
parse has not delivered an answer, and crediting it as though it had would
measure query-writing in isolation from the system the query lives in. That is a
different and easier problem than the one this project is about.

**What this costs, stated plainly.** It makes the comparison partly a comparison
of *integration*, not purely of query generation, and a reviewer is entitled to
say so. EXP-2026-08-008 therefore reports **both** numbers and always will:
**0.5000** raw, and **0.5739** crediting every reader failure to the baseline.
The conclusion — templates roughly double the free-form arm — survives either
reading, which is the only reason this decision is affordable. **If a future
result depended on which number is quoted, this decision must be revisited
rather than leaned on.**

**Why not (a).** Not because it is wrong — it is the more generous experiment
and it would be worth running. It is deferred because it changes what the
baseline *is* mid-study, and because the conclusion does not turn on it. Q18
stays open in the narrower form: *what would the free-form arm score against a
convention-keyed reader?* That is a question about the baseline's ceiling, not
about whether C-012 holds.

**Enforcement.** A decision recorded only in prose is unenforced, so the
coupling is now pinned by
`utils/specialists/tests/test_evidence_contract.py`, which asserts in both
directions that the set of `<entity>_id` columns the Cypher builder emits equals
the set the normalizer dispatches on. A template emitting a column no reader
branch handles fails the suite (it would otherwise fall to `_normalize_flat` and
emit `unknown` ids — the same failure the free-form arm hit); a reader branch no
template feeds fails it too (dead dispatch, the inflation class that put two
unreachable templates in the capability census until 2026-08-23). The routing
cases additionally pin branch *order*, which is load-bearing: `software_id` +
`technique_id` must beat the actor-software branch, and both must beat the bare
`technique_id` branch.

**Consequence.** The coupling is now a declared, tested property of the system
rather than an accident of implementation, which is the difference between a
design decision and a limitation.

---

## D-026 — A citation is withdrawn and the gap is argued another way (2026-08-26)

*Kept privately since 2026-11-10 with the rest of the positioning material; see [`../../AGENTS.md`](../../AGENTS.md).*

---

## D-027 — How the contribution is framed (2026-08-26)

*Kept privately since 2026-11-10 with the rest of the positioning material; see [`../../AGENTS.md`](../../AGENTS.md).*

---

## D-028 — An alias is not a model: record the served weights, and detect a swap rather than trusting a name (2026-08-31)

**Context.** The relay alias `skynet` has now been repointed **three times** —
Gemma 4 31B in July, `Ornith-1.5-35B-A3B-W4A16-SYM` by 24 August, and
`qwen38-27B-v2` on 31 August. The first two swaps were discovered after the fact,
by asking the operator; the window between them is *still* undetermined, and
`EXP-2026-08-007`, `-008` and `-009` — carrying **C-012, C-021 and C-022** — fall
inside it. Seven July manifests record `model: "vllm/gemma-4-31b@unknown"  # the
relay alias 'skynet'`, which is the shape of the problem: the manifest recorded
the alias and believed it had recorded a model.

**Decision.** Four rules, binding on every future run.

1. **A result records the served model, its quantisation and the date — never
   the alias.** The manifest form is `relay/<served-model>@<YYYY-MM-DD>`, as
   `EXP-2026-08-018` already uses. The string `skynet` must not appear in any
   recorded figure.
2. **The served model is *probed*, not asked.** `scripts/model_identity.py`
   issues a minimal completion and reads the `model` field off the response
   envelope. `GET /v1/models` is insufficient and is the reason two swaps went
   unnoticed: the relay answers `skynet` with `upstream_model: "auto"` because it
   hot-swaps. The script reports advertisement-versus-reality mismatches, which
   currently exist.
3. **The run harness records it automatically.** `run_meta` carries the probed
   served model beside `max_hops` and the rest. A run that cannot identify its
   model records `unknown` — never a guess, per `D-009`.
4. **A judged run fails on a mismatch** between the served model and the
   manifest's declared model, rather than producing a figure nobody can attribute
   afterwards.

**Alternatives rejected.**

- *Pin the model id in `.env`.* **Not available.** `qwen38-27B-v2` is not
  separately addressable on the relay — only `auto` and `skynet` are, and both
  hot-swap. Detection is therefore the only defence, which is why rule 2 does the
  work rather than a configuration change.
- *Ask the operator on a schedule.* This is what happened twice and it produced a
  gap of unknown length both times. A question that can be answered mechanically
  should not depend on someone remembering to raise it.
- *Re-run everything on each swap.* Rejected as disproportionate and as
  actively harmful to the record. Roughly four-fifths of this record's primary
  metrics take **no model at all**, and re-running frozen banks or the July arm
  study would destroy comparability rather than restore it. The triage lives in
  [`../plans/2026-08-31-model-migration-qwen38.md`](../plans/2026-08-31-model-migration-qwen38.md) §3.

**Consequence.** The study's "one model, one day" limitation is now formally
"three models over three months, boundaries partly unknown, detected by probe
from 2026-08-31". That is worse than the record used to claim and better than
what it could have claimed had the third swap also gone unnoticed. It also
sharpens an existing argument: the Sonnet panels are provider-hosted and were
untouched by any of the three swaps, so **the cross-model panel is now the
practical choice for anything quoted externally, not merely the principled one**
(`D-002`, `C-009`).

---

## D-029 — Spend the holdout despite a failed pre-registered gate, and say so

**2026-09-05. Operator decision, taken explicitly rather than absorbed.**

[`EXP-2026-09-007`](experiments/EXP-2026-09-007-holdout-spend/PROTOCOL.md)'s stop
condition reads: *any arm-ordering reversal in `EXP-2026-09-006` → hold,
investigate, and write that up first.* The complete cross-family pass produced
**one reversal in 23 pairs**, so H1 failed as written. The holdout was judged
anyway, on the operator's explicit call, with the failure recorded and travelling
with the result.

**Why this is not a quiet reinterpretation.**

1. **The hypothesis stays failed.** H1 is recorded as failed in
   [`ISSUES.md` I-7](experiments/EXP-2026-09-006-cross-family-august-regrade/ISSUES.md).
   No noise threshold was introduced after seeing the result. The obvious repair
   — declare a pair "unranked" when the margin is inside the grader's own spread
   — would make H1 pass and is precisely the post-hoc adjustment that voids a
   pre-registration. It was not made.
2. **The reversal is disjoint from what the holdout measures.** It is
   `gold_loop_llm` against `generic_composed` on `bank20260820`. Neither arm
   appears in the paper's three-way comparison (`deterministic`, `generic`,
   `llm_query`) and neither carries a claim.
3. **Neither grader resolves the pair.** gemma separates them by **0.0033**,
   inside its own within-family spread (0.0036–0.0249) and an order of magnitude
   inside the pair's paired sd of 0.0287; qwen's **+0.0276** is well inside its
   0.0854. One weak disagreement about two arms neither instrument can tell
   apart.
4. **Everything claim-bearing is unmoved.** `contrast_sign_flips = 0` across
   C-012, C-021 and C-022, on 510 frozen answers under two named families.
5. **The resource was expiring.** `gemma4-31B-mtp` was available until 16:00 and
   does not return today. Holding would have cost the only second-family
   grading window for the holdout, indefinitely.

**Alternatives rejected.**

- *Hold the holdout entirely.* The literal reading. Rejected because the reversal
  is disjoint from the holdout's arms and inside both graders' noise, so holding
  would have paid a permanent cost for a defect that cannot touch the result.
- *Judge under qwen only.* Would have produced a clean single-family holdout and
  deferred the cross-family half. Rejected for the same reason as above plus the
  expiry: a single-family holdout is exactly the gap `EXP-2026-09-006` exists to
  close everywhere else.
- *Weaken the tie rule so H1 passes.* Rejected on principle. See point 1.

**Consequence.** The holdout result must be quoted with the sentence *"the
cross-family gate recorded one arm-ordering reversal in 23 pairs, on a pair
neither grader resolves and neither claim uses"* attached. A reader who wants to
discount the holdout on that basis has the number to do it with. That is the
trade this decision makes: the gate was not met, the spend happened anyway, and
the record says so in both places rather than in neither.

---

## D-030 — C-022 is rewritten to its strict reading

*Kept privately since 2026-11-10 with the rest of the positioning material; see [`../../AGENTS.md`](../../AGENTS.md).*

---

## D-031 — The rewrite stage sits in front of the engine, and the model selects rather than plans (2026-09-08)

**Decision.** The hybrid rewrite stage is **one node between `classify` and
`draft`** in the planner subgraph, and everything downstream — the drafter, the
gate, the specialists, the composer — is untouched and still receives only a
request string. Within that node, a model may **choose from candidate lists it
cannot add to**, and may do nothing else.

**Why the placement.** After `classify` because the deterministic fill reads the
classified intent to pick the mode. Before `draft` because that keeps the
byte-identity claim trivially true with the flag off — proved at every step of
the build — and keeps the change reviewable: one node, one string.

**Why "selects, never plans", and why it is enforced three times.** The two
prior LLM-in-the-loop arms are the argument. The LLM drafter cost −0.1185
against the deterministic one; the free-form query arm reached 0.50 record
identity where the deterministic engine reaches 1.0000. Those failed because the
model was allowed to *name* things — a source, a hop, an identifier. This seam
cannot: the prompt asks for indices, `_pick` refuses anything that is not an
`int` in range, and `gate_form` re-checks the finished form against the same
closed world. Any one alone is an assertion; three make it a property. It is a
measured property, not a claimed one — the gate refuses **41–45 of 195 picks per
run (~22%)**, every run, in both arms.

Direction is never the model's to choose. It is read from the card's declared
endpoints, the only place it is knowable, and a relation whose direction cannot
be resolved is refused rather than rendered.

**Alternatives rejected.**
- *Let the model emit the plan or the query.* Already measured, twice, and both
  lost to the deterministic engine.
- *Let the model return names instead of indices.* A name that happens to be on
  the list is not a choice from the list, and accepting it makes the closed
  world advisory. Rejected in code, not only in prose.
- *Pass structured seeds straight to the drafter instead of a rendered
  sentence.* A later optimisation. Rendering to a sentence is what makes the
  stage testable on its own — `render(slot_gold)` must round-trip to the gold
  records — and what keeps `utils/specialists/` untouched.

## D-032 — `ARIADNE_REWRITE` and `ARIADNE_REWRITE_MODEL` stay OFF by default (2026-09-08)

**Decision.** Both flags remain off. EXP-2026-09-014 pre-registered a ship rule
before any arm ran — T4 and T5 `records_exact` both > 0.25, with T6
`wrong_entity` ≤ 0.1000 and `catalogue_dump` ≤ 0.0667 — and the stage **misses
it by a factor of two to three**: T4 0.0880 ± 0.0089, T5 0.1635 ± 0.0089.

**What it did achieve, because the decision is not that the stage failed.** It is
the first configuration in this record to move T4/T5 off 0.0000, where
EXP-2026-08-020 found exactly zero across every arm it tried. It does so
reproducibly (sd ≤ 0.0160 across three runs, and across two serving instances).
It cuts catalogue dumps at every tier. Its negative control holds at the *slot*
level — T6 `slot_anchor` is 0.0000 — not merely at the record level. And it is
+0.196 at T3.

**Three things had to be true to ship and only one was.**
1. The threshold. Missed.
2. The negative controls. The T6 gate passed and improved — and it was the wrong
   gate. `wrong_entity` roughly **doubles at T4 and T5**, the tiers the stage
   helps (0.1321 → 0.2516, 0.1132 → 0.2453). The stage converts abstention into
   answers and about half of the converted silence is wrong. Writing a gate that
   watched only T6 is a mistake this ledger should own: a negative-control gate
   belongs on every tier the change touches. See Q35.
3. It must fit the shipped budget. It does not. The rewrite's model call is
   charged against the same `PIPELINE_TIMEOUT_S=120` retrieval needs, and under
   it the arm loses records it retrieves at 900 s. See Q37.

**Alternatives rejected.**
- *Ship it anyway on the strength of T4/T5 moving off zero.* Rejected. The rule
  was written before the numbers precisely so this could not be argued after
  them, and the T4/T5 confident-wrong doubling is the failure the project exists
  to avoid.
- *Relax the threshold to fit the result.* Rejected for the same reason. If 0.25
  was the wrong bar, that is an argument to make before the next run, not after
  this one.
- *Ship the deterministic half (`ARIADNE_REWRITE` alone).* Tempting — R1 needs no
  model and is +0.0784 at T3 with fewer dumps — but it is −0.0318 at T2 and 5
  better / 3 worse case by case on 301 questions. That is not a shipping
  margin, and it has not been through the recorded-answer regression on both
  banks.
- *Add a guard that refuses to rewrite federated questions.* Structurally
  justified (Q36) and probably right, but proposing it after seeing the tune
  half makes it post-hoc. It is recorded as a follow-up arm, not folded in.

**Reversible.** Both flags exist and are documented; the decision is which
default they carry, and the next experiment can change it on evidence.

## D-033 — The record is repaired in place by amendment, gated on currency, and the raw sidecars are committed (2026-09-09)

**Context.** A full audit of all 47 experiments on 2026-09-09 found every
headline number reproducible from the artifacts (45 of 47 exactly; two only
from copies the record did not reference) and the record's bookkeeping not:
thirteen experiments with blank contract files, impossible commits or false
descriptions; one `superseded_by` link among at least fourteen overturned
headlines; withdrawn values still in manifests and therefore "traced" into the
paper by a checker that asked whether a number existed, never whether it was
current; claim rows that had become changelogs; 424 MB of raw output since
9 August gitignored, so the September results reproduced only on one machine.

**Options.**
1. Re-run the affected experiments under the new protocol. Rejected: the
   numbers were not the defect, and a re-run would have replaced a reproducible
   record with a fresh one carrying the same bookkeeping gaps.
2. Rewrite the experiment folders. Rejected: it violates the append-only rule
   (D-008) and erases how each result got to where it is.
3. Repair by amendment, add the checks that would have caught each defect, and
   make currency — not only existence — a gated property. **Taken.**

**Decision.**
- Every correction to a completed experiment is an appended `AMENDMENT` naming
  old → new; manifests and `data/` are corrected in place as the machine-readable
  mirror of that amendment. A retracted value moves to `metrics.withdrawn` with
  its replacement; it is never deleted.
- Supersession is recorded in both manifests or in neither; six experiments
  (`EXP-2026-07-007`, `-07-010`, `-07-011`, `-08-003`, `-08-005`, `-09-002`) are
  `superseded`; refinements go in `related`.
- `CURRENT.md` is generated from the manifests and is the only place a number is
  quoted *from*. `make check-docs` fails any prose document that quotes a
  withdrawn or superseded figure without its replacement; the pre-commit hook
  runs it. The validator gains seven conditions (9–15).
- The ledgers are split: `CLAIMS.md` holds one current row per claim,
  `CLAIMS-HISTORY.md` every earlier row; answered questions move to
  `OPEN_QUESTIONS-ANSWERED.md`.
- The judgment sidecars and per-run roll-ups (≈21 MB) are committed; answer
  bodies (≈320 MB) stay gitignored and hash-pinned. A hash whose path is absent
  is skipped by the validator so a fresh clone still validates.
- Six top-level documents fold into `docs/ARCHITECTURE.md`; three orphaned
  files are deleted; every citing line, the docs-contract test and the
  global-rules skill move in the same commit.
- Four decisions were the operator's and were taken as recommended: delete
  rather than archive the orphaned files; correct the paper's numbers; commit
  sidecars only; flip the five whole-headline supersessions to `superseded`.

**Consequences.** `n_runs` now means system runs (grading passes are not runs),
so several manifests read lower than a reviewer might expect and the definition
is in `AGENT_INSTRUCTIONS.md` §3.1. There is still no CI; the hook and
`make check-record` are the gate, and the record says so where it once claimed
otherwise. Arm G (`EXP-2026-07-007`) is now recorded as having run with the
injected gold plan, which makes its contrast with Arm F cleaner than the July
write-up described and its role in refuted C-003 smaller. Pre-cleanup tree:
tag `pre-cleanup-2026-09-09`.

---

## D-034 — The rewrite stage ships, gated on the question citing no identifier, under a rule changed after the fact (2026-09-15)

**Decision.** `ARIADNE_REWRITE`, `ARIADNE_REWRITE_MODEL` and the new
`ARIADNE_REWRITE_ONLY_WITHOUT_ID` all ship **on**. This reverses `D-032` for the
gated configuration only. Operator decision, taken 2026-09-15 after seeing the
`EXP-2026-09-021` Step 5 numbers.

**What changed since `D-032`, and what did not.** `D-032` judged the stage
*ungated*, on a `T4`/`T5` ship rule. `EXP-2026-09-021` re-judged it on `T0`–`T3`,
found it breaking 32 answers where an identifier survives and fixing 44 where
none does, and gated it on that run-time condition. Gated: `T3` 0.1782 → **0.3267**,
`T1` and `T2` **exactly at baseline** (0.3917, 0.3667; outcome-identical on 239 of
240 variants). That is new evidence, and `D-032` said explicitly that "the next
experiment can change it on evidence".

**The threshold was relaxed after the value that failed it was known, and that
must be stated plainly.** The pre-registered rule capped `catalogue_dump` at
0.0915 per tier. The gated arm is **0.1089 at `T3`** and fails. The operator
elected to judge it instead against "not worse than the shipped baseline", which
it passes — baseline `T3` dumping is **0.1683**, so the change cuts dumping by a
third while raising `records_exact` by 0.1485.

`D-032` rejected exactly this move: *"Relax the threshold to fit the result.
Rejected… If 0.25 was the wrong bar, that is an argument to make before the next
run, not after this one."* That reasoning is not withdrawn and it still applies.
What overrides it here is not a better argument but an explicit operator call on
a product question — how much catalogue dumping an analyst tool may do — which is
theirs to make and not the experiment's. **The original verdict is preserved
unaltered** in `EXP-2026-09-021` `RESULTS.md` and in
`data/metrics_gate_verdict.json`: FAIL, 8 of 9 clauses. Nothing in the record is
re-scored to match the decision.

**The cost the operator has not ruled on, recorded so it cannot be said it was
buried.** At `T4`/`T5` — paraphrased name, description only; out of scope as
targets but real questions an analyst will ask — the stage roughly **triples
`wrong_entity`**: 0.1058 → **0.3077** at `T4` and → **0.2981** at `T5`, worse than
the ungated arm's 0.2404/0.2308. It buys that by converting abstentions into
answers (`records_exact` 0.0000 → 0.0962 / 0.1250). This is the same failure
`D-032` point 2 refused to ship, and `EXP-2026-09-021`'s own protocol said "a
lever that helps `T0`–`T3` by breaking the others is not a lever we would ship".
It ships anyway, by decision, and a question without a recognisable entity name is
now materially more likely to be answered about the wrong entity.

**Alternatives rejected.**
- *Hold the 0.0915 cap.* This is what the experiment recommended and what
  `D-032`'s reasoning implies. Rejected by the operator: `T3` is the tier the use
  case needs, the change improves dumping against what actually ships, and a cap
  taken from a whole-bank aggregate was being applied per tier.
- *Ship the gate flag alone.* A no-op: the gate is inert unless the stage runs.
- *Gate `T4`/`T5` separately before shipping.* Not attempted; it is the obvious
  follow-up and is filed as such rather than folded in post-hoc.

**Reversible, and verified.** Three flags in `.env`. An unreachable endpoint
degrades to the `abstain` rung and forwards the analyst's own words — tested
against a dead endpoint. The flag-off path is byte-identical across all 579
variants. Live through `iter_pipeline`: an identifier-bearing question records
`rung: skipped_identifier` and is untouched; "Which countermeasures apply to
Windows Management Instrumentation?" now renders a canonical question and returns
5 identifiers where it returned fewer before.

---

## D-035 — The model may fill any slot except the anchor (2026-09-15)

**Decision.** `ARIADNE_REWRITE_REQUIRE_RESOLVED_ANCHOR` ships **on**, alongside
the three flags `D-034` enabled. The rewrite stage now runs only when the
question cites no identifier **and** the anchor was bound by an exact lookup —
an identifier or a complete name. Operator decision, 2026-09-15, in response to
the `T4`/`T5` cost `D-034` recorded as accepted-but-unruled.

**Why this is the right cut.** `deterministic_fill` already refuses to guess an
anchor: `EXP-2026-08-020` measured the ranked name index's accept decision at 68%
precision, so it leaves the slot unbound rather than fill it. The model rung then
filled it anyway, from a candidate list. `EXP-2026-09-021` `A-1` counted where
that happens — the model chooses the anchor on **82 of 104** `T4` variants and
**88 of 104** `T5` variants, against **24 of 101** at `T3` — and `wrong_entity`
tracks it exactly. The principle is one the composer already follows elsewhere:
a model may propose *how* to traverse, never *what the question is about*.

**Result.** `T3` keeps its full gain (0.3267, unchanged to four decimals) while
`T4`/`T5` `wrong_entity` falls 0.3077 → **0.1442** and 0.2981 → **0.1346**,
removing about 81% of the cost `D-034` accepted. `T3`'s own `wrong_entity` drops
below baseline to 0.0693. `T1`/`T2` remain byte-equal to baseline.

**What it gives back.** `T4`/`T5` `records_exact` returns to 0.0000 from
0.0962/0.1250. Those were never targets, and the measurement says what they were:
answers bought by letting a model pick the entity, roughly a third of them about
the wrong one. Trading them for the wrong-entity reduction is the whole point of
the decision.

**The residual, not resolved.** `T4`/`T5` `wrong_entity` is still **+0.0384 and
+0.0288 above baseline**, so under `D-034`'s own rule those two clauses fail. The
source is visible — 7 `T4` and 7 `T5` variants carry a genuine complete-name bind
and legitimately reach the stage, and the deterministic rung fires on questions no
model touches. Closing it means refusing those too, which would also refuse the
`T3` cases that produce the gain. Recorded as a known residual rather than gated
away by a third rule invented after seeing the number.

**Alternatives rejected.**
- *Revert `D-034` entirely.* Rejected: it would give back `T3` 0.3267 → 0.1782,
  the only tier this programme has moved.
- *Keep `D-034` as shipped.* Rejected by the operator: a tripled wrong-entity rate
  on questions with no recognisable entity name is the failure mode the project
  exists to avoid, and `D-032` point 2 refused an earlier stage for it.
- *Add a third gate to close the last 0.03.* Not attempted. Post-hoc.

**Reversible.** One flag. The flag-off path is the `D-034` configuration, itself
one flag from the pre-2026-09-15 behaviour.


## D-036 — A one-word name is a lookup only when the question writes it as a name (2026-09-15)

**Context.** `EXP-2026-09-023` Step 0 measured what the exact-name matcher binds
when every source is asked: at T3 every unique bind is gold on both banks (60
of 60 exposed, 26 of 26 sealed), and at T4/T5/T6 every unique bind is wrong —
54 on the exposed bank, 43 on the sealed — and almost all of them are one
ordinary word that is also a node's name: the sub-technique named
"Credentials" (27), the sub-technique named "Malware" (23 on the sealed bank),
the tool named "at". The sealed bank's invented anchors bound a real node 15
times out of 40.

**Decision.** The pre-registered rule (H1: drop a one-word name whose token
occurs in more than 1 % of the corpus's own documents) is **falsified** and
never ships. It drops "Phishing" and "APT29", which are common words and also
the names analysts use; it cannot see "at", which the tokenizer never indexes;
and on a small corpus it drops everything. It is kept behind
`ARIADNE_EXACT_NAME_DISTINCT=df` so the record reproduces.

AMENDMENT A-1 replaces it with a **structural** test and is the rule the
`hygiene` and `anchor_first` arms carry: a one-word complete name binds only
when the question writes it as a standalone proper noun — the same casing as
the name, as a whole word, not inside a longer capitalised run after the
sentence-initial word, and at least one indexable token long. Multi-word names
are never touched. With it, and with seedless relation templates abstaining
instead of scanning (`ARIADNE_UNANCHORED_RELATION_ABSTAINS`), every catalogue
dump on every tier of both banks is gone and T6 answers nothing wrong.

**Why structural, not statistical.** The discriminating signal is not how rare
the word is but how the analyst wrote it: "what is Phishing" is a name,
"stolen credentials were used" is a word. No frequency threshold separates
those two, and casing does at zero T3 cost on either bank.

**Cost accepted.** A lower-cased one-word name ("what is phishing") no longer
binds by exact match; it falls to the closed-choice rung, which D-035 stops
from choosing the anchor. That case belongs to plan Step 9's disclosed
acceptance. And A-1 lets three sealed T3 questions reach the rewrite stage's
deterministic rung, which renders them wrongly (plan Steps 5–6); that is a
rendering defect the rule exposes, not a bind it loses.

**Caveat on the evidence.** A-1 was designed after the probe had run on both
banks; its harness-level sealed figures are the first that were not visible
during design. `EXP-2026-09-023` ISSUES.md.

**Not decided here.** Whether the three flags go on in the shipped `.env` is
plan Step 10's decision, taken on the plan's not-worse-than-baseline rule once
Steps 5–9 are measured.

**Reversible.** Three flags, all default off.

## D-037 — Four deterministic mechanisms ship around the rewrite stage, under the not-worse-than-baseline rule (2026-09-16)

**Context.** Plan `docs/plans/2026-09-15-open-question-correctness.md`,
Steps 3–6, each measured on the exposed bank and the sealed entity-held-out
bank (`EXP-2026-09-023`, `EXP-2026-09-025`) against the 2026-09-15 tree
(D-034 + D-035).

**Decision.** `ARIADNE_EXACT_NAME_DISTINCT=1`, `ARIADNE_UNANCHORED_RELATION_ABSTAINS=1`,
`ARIADNE_ANCHOR_BEFORE_ROUTING=1` and `ARIADNE_FORM_EXECUTE=1` go on in the
shipped `.env`. The rule is the one D-034 was shipped under: not worse than
baseline on `records_exact` on either bank at any tier, and better on the
guards. The stack meets it: exposed T1/T2 byte-identical; T3 0.3267 → 0.3762
exact and 0.6223 → 0.7042 recall; `wrong_entity` 0.0693 → 0.0495 at T3 and
0.0667 → 0 at T6; `catalogue_dump` 0 on every tier from 0.1287 / 0.1635 /
0.1250 at T3/T4/T5; sealed T3 0.6500 → 0.7000. T4/T5 `wrong_entity` moves by
one case in each direction across the two banks and is called unchanged.

**What each one is.** A-1 (D-036): a one-word name is a lookup only when the
question writes it as a name. The dump guard: a relation template with no
anchor abstains, the false anchor having been what kept those questions off
the seedless branch. Q59: identifiers and complete names are looked up in
every live source before the router picks a dataset; the router breaks
cross-source collisions and an unbroken one is reported. Direct execution:
the bound form becomes the plan (anchor id in the text, labels and relation
in `entities`, a second source through the declared join key), and a form
that names a target label is an enumerate even when the classifier called it
a lookup.

**Reversible.** Four flags, each default off in code; `ARIADNE_REWRITE=0`
still restores the pre-2026-09-15 behaviour byte-for-byte.

## D-038 — Four measured mechanisms stay off, and why (2026-09-16)

- **Expand on an unbound relation** (`ORCH_EXPAND_UNBOUND`, `EXP-2026-09-024`):
  T1/T2 recall + 0.05 with dumps and wrong-entity flat, and `records_exact`
  − 0.09 / − 0.125 because a superset of a one-record gold is not exact. The
  plan assumed a recall-primary rule from this step on; the operator has not
  confirmed it, so the exact rule stands and the flag stays off. The judged
  pass (below) is the instrument that can settle it.
- **Generic-only engine** (`SPECIALIST_GENERIC_ONLY`, `EXP-2026-09-026`):
  parity falsified — reverse mapping closed (16 → 2 template-only cases) but
  wider neighbourhoods lose 11/6/14 exposed answers at T1/T2/T3 against 0/1/0.
  The templates stay until the generic engine has declared shaping operations.
- **Relation lexicon** (`ARIADNE_RELATION_PARAPHRASES`, `EXP-2026-09-027`):
  T2/T3 + 0.03 each, T1 − 0.03 (nouns like "tool" bind USES too widely). Not
  shipped as generated; a verbs-only lexicon is the next pre-registered arm.
- **Disclosed anchor acceptance** (`ARIADNE_RERANK`, `ARIADNE_ANCHOR_DISCLOSED`,
  `EXP-2026-09-028`): safe on the sealed bank (wrong-entity 0.10 / 0.15, T6
  clean) but 0.35 wrong at T4 on the exposed bank. Per its own protocol it
  becomes a clarification — the top candidates returned as a question, no
  entity asserted — which is the remaining build from this plan and is not
  done.

**Reversible.** All are one flag; all are recorded with their falsifiers.

## D-039 — One decision model at a time: pplx-decider by default, d3-lite as the fallback, never both (2026-11-17)

**Operator, 2026-11-17.** pplx-decider and d3-lite will not run at the same time. Most users
will have only one of them, and so will the project most of the time. The agent is
configured with one decision model.
- **pplx-decider is the default.** It has better ratings and is about four to five times
  larger than d3-lite (0.85B).
- **d3-lite is the fallback.**

**What the data says** (`EXP-2026-11-014`, single-model setups only):

| Model | Relation choice (D4) | Grounding (D2+D3) |
|---|---|---|
| pplx | 0.7306 accuracy (plain readings, two option orders averaged); a 0.3125 gate when choosing from its own readings shortlist (not pre-registered) | 0.6952 accuracy; a 0.2091 gate with two orders |
| d3 | 0.6315 accuracy; a 0.222 gate with readings and two orders | 0.6776 accuracy; a 0.2796 gate with two orders |

So pplx leads clearly on relation choice, and the two are close on grounding.

**Not deployable**, though kept in the record as measurements: every cell that needs both
models.
- the pplx + d3 average, including the 0.4131 grounding gate;
- shortlists made by one model and chosen from by the other;
- agreement votes.

**The single-model recipe for every fast decision in Step 8 onward:**
1. Plain one-line readings as relation option text.
2. Every decision asked in two option orders, with the probabilities averaged.
3. For relation choice with pplx, a pplx shortlist and then a pplx choice from it. This is
   to be confirmed on held-out data.

**Reversible.** The decision model is one setting. If both servers become reliably available
together, the combined cells can be reconsidered.

## D-040 — The operator algebra stays behind its switches, both off by default (2026-11-23)

**By protocol (EXP-2026-11-022, Amendments 2 and 5), recorded 2026-11-23.**
`ARIADNE_ALGEBRA_CORE` and `ARIADNE_ALGEBRA_EXTENDED` stay off by default. Their code stays in the tree.

**Why:**
- The exposure helps on the probe: 0.82–0.91 of the core items exact, against 0 with the
  switches off.
- It is not shown to be harmless. Gemma's exact variant answers fell about 3 points on both core
  sittings, and the stop rule fired both times.
- The two further fix rounds Amendment 2 allowed each failed their proving bar.
- Extended was never sat in Phase H.

**What off guarantees:**
- the planner's messages and tool specs hash equal to the pre-exposure reference;
- the recorded steps compile byte-identically.

So everything after Step 9, Step 10 included, builds on today's typed planner unchanged.

**To revisit:** Q65 (Gemma's loss) and Q66 (describes kept under a union). Any revisit is a new
pre-registered experiment, with off-A and off-B both sat.

## D-041 — Qwen 4.0 35B is the default model; the Step 11 loop continues with its 0.90 gate recorded as missed (2026-12-12)

**By the operator, 2026-12-12.**
- `utils/llm/models.yaml` names `qwen40-35b` as the default (thinking high, 64 at a time).
  Qwen 3.8 27B stays registered and is down.
- The loop's third gate (0.90 of dev answers exact) is missed at 0.8428 (EXP-2026-12-005) and
  stays recorded as missed. The operator accepts the loop as close enough to carry on: the other
  two gates pass (bank coverage 0.8711 against 0.75; confidently wrong 25.8 against the rules-only
  116).
- `ARIADNE_AGENT_LOOP` stays off by default. Step 15 cannot claim the gate.

**Why:**
- On the open sets the model matches Qwen 3.8 27B on dev and is better on the tuning banks
  (EXP-2026-12-005).
- The same model writing one plan up front reaches 42.2 of 207 exact on dev against the loop's
  172.6 (EXP-2026-12-006).

**Open:** the model answers 13.7 of 25 questions the graph holds nothing for. This is to be fixed
before the held-out banks are opened.

**Reversible.** The default is one line in the registry.

## D-042 — Rule V9 stays on for the held-out run, as a trade the operator accepts (2026-12-13)

**By the operator, 2026-12-13.**
- The Step 11 held-out run carries validator rule V9 (`ARIADNE_AGENT_V9` left at its default, on).
- The cost is accepted: about 5.6 fewer exact answers of 384 on the tuning banks with the ladder
  (346.2 against 351.8, EXP-2026-12-008).
- What it buys: 18.2 of 25 nothing-in-graph questions ending in the exact status against 10.8,
  and 25.2 confidently wrong answers against 30.4.

**Why:** the operator weighs fewer confident wrong answers and correct "nothing here" exits above
five exact answers.

**Open:** how V9 lowers exact answers is not found (EXP-2026-12-008 ISSUES). EXP-2026-12-008's H1
stays recorded as failed; this decision does not change that record.

**Reversible** for later work (one environment variable). Not reversible for the held-out run:
the `card-sonnet` held-out banks are spent with V9 on.

## D-043 — Step 11 is closed: the correctness gate is read on the held-out banks, and the loop alone with the ladder is the default (2026-12-14)

**By the operator, 2026-12-14.**
- **The correctness gate (≥ 0.90 of answers given exact) is met.** The operator reads it on the
  held-out banks, "the unseen questions are more important": 0.9473 over five repeats
  (EXP-2026-12-009). The development-set figure, 0.8428 (EXP-2026-12-005; 0.8452 with V9,
  EXP-2026-12-007), stays in the record as measured and below 0.90. This replaces D-041's reading
  that the gate is missed; it does not change any recorded number.
- **The loop is on by default.** `ARIADNE_AGENT_LOOP` unset means on, and a request in mode
  `auto` goes to the loop alone. An off value means the pipeline alone.
- **The loop uses the ladder look-up by default.** `ARIADNE_GROUND_LADDER` unset means the ladder
  inside the loop's `resolve_entity`. The pipeline's own default is unchanged (D-038 stands
  there): unset still means today's look-up in the fast path and the planner.
  The typed planner builds the same tool set and keeps today's look-up too: the first version of
  this change moved it and six planner tests failed, so the default is scoped to the loop's own
  tool set (`Tools(for_loop=True)`).
- **The fast path first, then the loop, is not the default.** It stays reachable as
  `ARIADNE_AGENT_LOOP=fallback`.
- Rule V9 stays on (D-042).

**Why:**
- The default is the configuration that was measured on questions nobody had seen: 0.8914 exact
  of answerable, 0.0604 confidently wrong, 0.9473 of answers given (EXP-2026-12-009).
- The route as first built (fast path first) is confidently wrong on 207.7 of 404 held-out
  questions against the loop alone's 24.4, so switching it on unchanged would have shipped the
  worse arm. The operator chose the loop alone with the ladder when shown the three options.
- V9's cost on the held-out set is within run-to-run variation, 2.8 of 359 (EXP-2026-12-010).

**What this does not cover:**
- Nothing in the shipped pipeline or API calls `answer_request` yet, so `run_pipeline` and the
  HTTP API answer exactly as before. The default governs callers that go through the route.
- The gate is met on held-out questions from the same generator as the tuning banks, with one
  model (Qwen 4.0 35B). Step 15 may claim the gate as read here, and must say that the
  development-set figure is below it.

**Open, carried to later steps:** ambiguous questions are never flagged (0 of 11; Step 12); V9
fired on seven question-runs with an answer in five held-out runs; a second model; whether the
six unopened `card-2026-11-16-*-heldout` banks suffice for Step 15.

**Reversible:** two environment variables.

## D-044 — The shared-name rules are on by default: every entry's list, although the live check missed one bar (2026-12-27)

**By the operator, 2026-12-27.**
- **`ARIADNE_AGENT_CLARIFY` unset means on**, for `ask()`, the command line (`main.py --ask`) and the
  workbench's agent turns. An off value gives the answer as the model cited it, as before.
- When a name belongs to several entries and the question does not say which, the answer shows each
  entry's list, up to four; above that it asks. Only hard evidence decides for one entry: an
  identifier, the kind beside the name, the only entry with results, or a link.
- **The workbench's Agent switch stays off by default.** That is a separate decision.

**Why:**
- The counted measurement passed every gate (EXP-2026-12-023): every entry's list on 0.955 of the
  ambiguous questions against 0.071 for the loop without the rules, and no harm to clear questions (+0.002).
- **Known when deciding: the live check of the capitals fix did not pass.** Seven of eight bars hold; the
  control questions gave 26 of 30 against a bar of 29. The code before the fix gives the same 30 control
  answers, so the fix is not the cause. The check stays recorded as missed.

**What this does not cover:**
- A question put to several graphs at once: the rules read one graph.
- A caller of `ask()` that lets the model itself ask (`interactive`, rule X6) now gets the rules
  instead. The switch set to off, or `clarify=False`, keeps the old way.
- Nothing in the pipeline or the federated API route calls the loop, so their answers do not change.

**Reversible:** one environment variable.

## D-045 — Answer check V11, for reversed links, stays off by default until Step 15 has measured it (2026-12-29)

**By the operator, 2026-12-29.** `ARIADNE_AGENT_V11` unset still means off.

**Why** (EXP-2026-12-020, second round, six public graphs, Neo4j | Gremlin):
- V11 refused 17 answers: 15 false ones, one right one, and one refusal had no effect.
- The main score is 224 | 225 of 240 with it and 231 | 231 without. Of these, 4 | 3 and 10 | 9 are false when
  read, because some questions are worded against their known answer. So 220 | 222 are truly right with it and
  221 | 222 without.
- It was chosen after the answers on these graphs had been read, so this is not a fair test.
- On Step 11's saved answers it refused 50 and 53 of 1,110 right ones, in two tries.
- Its sentence names one entry only, also when several share the name.

**What follows:** Step 15 runs it on the closed graphs, where one run gives both results. The operator decides
again after that. If it is to be switched on, the gap with shared names is fixed first.
