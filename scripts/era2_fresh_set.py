#!/usr/bin/env python3
"""Era 2 Step 10, Phase B: a fresh rewording set with a sealed measured half.

    uv run python scripts/era2_fresh_set.py draw     --work <dir>             # base facts and gold, from the live graphs
    uv run python scripts/era2_fresh_set.py export   --work <dir> --batches N # writing jobs for the Sonnet writers
    uv run python scripts/era2_fresh_set.py check    --work <dir>             # the automatic wording checks; retry jobs
    uv run python scripts/era2_fresh_set.py assemble --work <dir> --banks docs/evaluation/banks
    uv run python scripts/era2_fresh_set.py wrong    --banks docs/evaluation/banks   # planted wrong readings (Phase F)

120 base questions on entities no earlier bank uses, each in six wordings, plus
60 negative controls. Every wording changes one thing against the original, so a
loss can be attributed:

==========  ====================================================================
original    the identifier, the schema's own words
synonym     the identifier; the link said in everyday words (no schema word)
restruct    the identifier; not a "Which ... ?" sentence
name        the exact name, no identifier
reworded    the name paraphrased (no identifier, no rare word of the name)
described   a description only
==========  ====================================================================

Gold comes from the live graph (``utils.agent.exact.fetch``), never from the
pipeline under test. Entities are drawn only from Step 6's ``tuning`` side of
``card_generator.split_of``, so nothing here can coincide with a sealed
held-out bank, and no sealed bank is read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

from utils.specialists.evalset import card_generator as CG  # noqa: E402

SEED = 20261125
BANK_NAME = "reword-2026-11-25"
WORDINGS = ("original", "synonym", "restruct", "name", "reworded", "described")
N_HOP = {"attack": 50, "capec": 50}
N_DESCRIBE = {"attack": 10, "capec": 10}
N_NEG = {"missing_id": 20, "invented_name": 20, "wrong_kind": 20}
#: Banks whose entities may not be reused. All are open (tuning or exposed) sets.
USED = (
    "docs/evaluation/variants-2026-08-29/slot_gold.json",
    "docs/evaluation/composition/bank/bank-dev.json",
    *(f"docs/evaluation/banks/card-sonnet-2026-11-16-{ds}-{dec}-tuning/bank.json"
      for ds in ("attack", "capec") for dec in ("grounding", "relation_choice", "exit")),
)
_FIRST_WORDS = {"which", "what", "list", "name", "who"}

SYS_DESCRIBE_Q = ("You write one natural question a cybersecurity analyst might ask a knowledge graph. "
                  "The question asks what one entry is. Follow the constraints exactly. Reply with the "
                  "question only, on one line.")


def _card(ds: str) -> dict:
    return json.loads((REPO / "data/source_cards" / f"{ds}.json").read_text())


def used_anchors() -> set[str]:
    out: set[str] = set()
    for rel in USED:
        if "heldout" in rel or "holdout" in rel:
            raise PermissionError(rel)
        data = json.loads((REPO / rel).read_text())
        if rel.endswith("slot_gold.json"):
            for r in (data["records"] if isinstance(data, dict) else data):
                out.update(str(a).upper() for a in r.get("anchors") or [])
        elif "bank-dev" in rel:
            for q in data["questions"]:
                for t in [q.get("task") or {}, *(q.get("sub_questions") or [])]:
                    out.update(str(a).upper() for a in t.get("seed_ids") or [])
                m = re.search(r"-((?:CAPEC|CWE)-\d+|[A-Z]{1,3}\d{4}(?:\.\d{3})?)-[0-9a-f]{6}$", q.get("spec_id") or "")
                if m:
                    out.add(m.group(1).upper())
        else:
            for q in data["questions"]:
                a = (q.get("card_gen") or {}).get("anchor")
                if a:
                    out.add(str(a).upper())
    return out


# --------------------------------------------------------------------------- #
# draw
# --------------------------------------------------------------------------- #


def cmd_draw(args: argparse.Namespace) -> int:
    import era2_card_bank as B
    from utils.agent.exact import SetSpec, fetch
    from utils.killtests.t3.generate import excluded_anchors
    from utils.specialists.gremlin.normalizer import public_member_id
    from utils.specialists.schema import get_registry
    from utils.specialists.schema import namesearch as ns

    work = REPO / args.work
    work.mkdir(parents=True, exist_ok=True)
    used = used_anchors() | {str(a).upper() for a in excluded_anchors()}
    bes, (drv, cli) = B.backends()
    registry = get_registry()
    rng = random.Random(SEED)
    bases: list[dict[str, Any]] = []
    negatives: list[dict[str, Any]] = []
    taken: set[str] = set()
    report: dict[str, Any] = {"used_anchors_excluded": len(used), "datasets": {}}
    try:
        for ds in ("attack", "capec"):
            card = _card(ds)
            be = bes[ds]
            public = public_member_id if ds == "capec" else (lambda i: i)
            ix = ns.index_for(ds)
            slots = CG.card_slots(card, registry)
            cache: dict[str, dict[str, dict]] = {}

            def nodes(label: str) -> dict[str, dict]:
                if label not in cache:
                    cache[label] = {str(n["id"]): n for n in be.nodes(label)}
                return cache[label]

            def eligible(label: str) -> dict[str, dict]:
                out = {}
                for i, n in nodes(label).items():
                    p = str(public(i))
                    if not CG.is_public_id(p) or p.upper() in used or p.upper() in taken:
                        continue
                    if CG.split_of(ds, p) != "tuning":       # the sealed banks' side is never drawn from
                        continue
                    if not n.get("name") or not n.get("description"):
                        continue
                    # the name must be findable as itself: one exact match, this entity
                    hits = ns.exact_name_matches(ds, str(n["name"]))
                    if len(hits) != 1 or hits[0].entity_id.upper() != p.upper():
                        continue
                    out[i] = n
                return out

            def forbidden(node: dict, a: str) -> list[str]:
                f = CG.name_forbidden_words({**node, "id": public(a)}, lambda w: ix.token_df(w) <= 0.01)
                return [w for w in f + ([a] if a != public(a) else []) if w]

            # ---- one-hop questions, round-robin over the slots the store really has ----
            live_slots = []
            for slot in slots:
                deg = be.degrees(slot.label, slot.rel, slot.direction, slot.target)
                if any(deg.values()):
                    live_slots.append((slot, deg))
            rng.shuffle(live_slots)
            n_hop = 0
            rounds = 0
            while n_hop < N_HOP[ds] and rounds < 12:
                rounds += 1
                for slot, deg in live_slots:
                    if n_hop >= N_HOP[ds]:
                        break
                    pool = sorted(i for i in eligible(slot.label) if deg.get(i, 0) > 0)
                    if not pool:
                        continue
                    a = rng.choice(pool)
                    s = fetch(be, SetSpec((a,), slot.rel, slot.direction, slot.target, slot.label))
                    if not s.complete or not s.ids:
                        continue
                    node = nodes(slot.label)[a]
                    p = str(public(a))
                    taken.add(p.upper())
                    bases.append({
                        "base_id": "FR-" + hashlib.sha1(f"{slot.key()}|{p}".encode()).hexdigest()[:10],
                        "dataset": ds, "shape": "hop", "anchor": p, "anchor_storage": a,
                        "name": str(node["name"]), "label": slot.label,
                        "slot": {"dataset": ds, "label": slot.label, "rel": slot.rel,
                                 "direction": slot.direction, "target": slot.target},
                        "gold_ids": sorted(str(public(i)) for i in s.ids),
                        "entry": CG.reference_entry({**node, "id": p}, slot.label),
                        "forbidden": forbidden(node, a),
                    })
                    n_hop += 1

            # ---- "what is X" questions ----
            labels = sorted({s.label for s, _ in live_slots})
            n_desc = 0
            desc_labels = [lab for lab in labels if eligible(lab)]
            for _ in range(400):
                if n_desc >= N_DESCRIBE[ds] or not desc_labels:
                    break
                label = rng.choice(desc_labels)
                pool = sorted(eligible(label))
                if not pool:
                    continue
                a = rng.choice(pool)
                node = nodes(label)[a]
                p = str(public(a))
                taken.add(p.upper())
                bases.append({
                    "base_id": "FR-" + hashlib.sha1(f"{ds}|describe|{p}".encode()).hexdigest()[:10],
                    "dataset": ds, "shape": "describe", "anchor": p, "anchor_storage": a,
                    "name": str(node["name"]), "label": label, "slot": None, "gold_ids": [p],
                    "entry": CG.reference_entry({**node, "id": p}, label),
                    "forbidden": forbidden(node, a),
                })
                n_desc += 1

            # ---- negative controls ----
            all_public = {str(public(i)).upper() for lab in labels for i in nodes(lab)}
            per = {k: v // 2 for k, v in N_NEG.items()}
            # CAPEC has one kind of entity a person names by id, so "a link its kind does not
            # have" cannot be built there: all of those controls are ATT&CK's.
            per["wrong_kind"] = N_NEG["wrong_kind"] if ds == "attack" else 0
            # an identifier of the right shape that the graph does not hold
            made = 0
            while made < per["missing_id"]:
                slot, _ = rng.choice(live_slots)
                sample = next((str(public(i)) for i in sorted(nodes(slot.label)) if CG.is_public_id(str(public(i)))), None)
                if not sample:
                    continue
                m = re.match(r"^(.*?)(\d+)((?:\.\d+)?)$", sample)
                if not m:
                    continue
                fake = f"{m.group(1)}{rng.randint(8800, 9899)}"
                if fake.upper() in all_public:
                    continue
                negatives.append({"base_id": "FN-" + hashlib.sha1(f"{ds}|missing|{fake}|{slot.key()}".encode()).hexdigest()[:10],
                                  "dataset": ds, "kind": "missing_id", "ref": fake, "label": slot.label,
                                  "slot": {"dataset": ds, "label": slot.label, "rel": slot.rel,
                                           "direction": slot.direction, "target": slot.target}})
                made += 1
            # an invented name (the writer invents it; `check` confirms the graph has no such name)
            for k in range(per["invented_name"]):
                slot, _ = rng.choice(live_slots)
                negatives.append({"base_id": "FN-" + hashlib.sha1(f"{ds}|invented|{k}|{slot.key()}".encode()).hexdigest()[:10],
                                  "dataset": ds, "kind": "invented_name", "ref": None, "label": slot.label,
                                  "slot": {"dataset": ds, "label": slot.label, "rel": slot.rel,
                                           "direction": slot.direction, "target": slot.target}})
            # a real entity asked for a link its kind does not have
            by_label = defaultdict(set)
            for s, _ in live_slots:
                by_label[s.label].add((s.rel, s.direction, s.target))
            made = 0
            tries = 0
            while made < per["wrong_kind"] and tries < 500:
                tries += 1
                slot, _ = rng.choice(live_slots)
                other = [lab for lab in labels if lab != slot.label
                         and not any(r == slot.rel for r, _, _ in by_label[lab])]
                if not other:
                    continue
                lab = rng.choice(other)
                pool = sorted(eligible(lab))
                if not pool:
                    continue
                a = rng.choice(pool)
                p = str(public(a))
                taken.add(p.upper())
                negatives.append({"base_id": "FN-" + hashlib.sha1(f"{ds}|wrongkind|{p}|{slot.key()}".encode()).hexdigest()[:10],
                                  "dataset": ds, "kind": "wrong_kind", "ref": p, "label": lab,
                                  "anchor": p, "anchor_storage": a,
                                  "slot": {"dataset": ds, "label": slot.label, "rel": slot.rel,
                                           "direction": slot.direction, "target": slot.target}})
                made += 1
            report["datasets"][ds] = {"live_slots": len(live_slots), "hop": n_hop, "describe": n_desc,
                                      "slots_used": len({json.dumps(b["slot"], sort_keys=True) for b in bases
                                                         if b["dataset"] == ds and b["slot"]})}
    finally:
        cli.close()
        drv.close()
    (work / "bases.json").write_text(json.dumps(bases, indent=1, sort_keys=True) + "\n")
    (work / "negatives.json").write_text(json.dumps(negatives, indent=1, sort_keys=True) + "\n")
    report["bases"] = len(bases)
    report["negatives"] = dict(Counter(n["kind"] for n in negatives))
    report["distinct_anchors"] = len({b["anchor"] for b in bases})
    (work / "draw_report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps(report, indent=1))
    return 0


# --------------------------------------------------------------------------- #
# jobs
# --------------------------------------------------------------------------- #


def _slot(d: dict | None) -> CG.Slot | None:
    return CG.Slot(**d) if d else None


def _describe_rules(ref: str, wording: str) -> list[str]:
    rules = [f"Refer to the entry exactly as: {ref}",
             "Ask what this entry is (its description). Do not ask about any other entry or relation."]
    if wording == "synonym":
        rules.append("Do NOT use the words 'describe', 'description', 'define' or 'definition'. Ask in "
                     "everyday words (for example what it does, or what it is about).")
    return rules


def jobs_for(bases: list[dict], negatives: list[dict]) -> list[dict]:
    jobs: list[dict] = []
    for b in bases:
        card, slot = _card(b["dataset"]), _slot(b["slot"])
        for w in WORDINGS:
            job: dict[str, Any] = {"id": f"{b['base_id']}:{w}", "base_id": b["base_id"], "wording": w,
                                   "dataset": b["dataset"]}
            if w in ("original", "synonym", "restruct"):
                ref = b["anchor"]
            elif w == "name":
                ref = b["name"]
            else:
                job["reference_task"] = {
                    "instructions": CG.SYS_REWORD if w == "reworded" else CG.SYS_DESCRIBE,
                    "entry": b["entry"], "forbidden": b["forbidden"]}
                ref = "{REFERENCE}"
            job["reference"] = None if ref == "{REFERENCE}" else ref
            if slot is None:
                job["question_instructions"] = SYS_DESCRIBE_Q
                job["rules"] = _describe_rules(ref, w)
            else:
                job["question_instructions"] = CG.SYS_QUESTION
                tier = "synonym_relation" if w == "synonym" else "identifier"
                job["rules"] = CG.question_rules(card, slot, ref, tier)
            if w == "restruct":
                job["rules"].append(
                    "Do NOT write a sentence that starts with Which, What, List, Name or Who. Change the "
                    "sentence shape: for example lead with the entity and a dash or colon, then a short "
                    "question, or write it as a request ('For <entity>, I need ...'). Keep it one line.")
            if w == "original":
                job["rules"].append("Write a plain, direct question that starts with Which or What.")
            jobs.append(job)
    for n in negatives:
        card, slot = _card(n["dataset"]), _slot(n["slot"])
        job = {"id": f"{n['base_id']}:negative", "base_id": n["base_id"], "wording": "negative",
               "dataset": n["dataset"], "question_instructions": CG.SYS_QUESTION}
        if n["kind"] == "invented_name":
            job["reference_task"] = {
                "instructions": ("Invent a plausible name for a cybersecurity knowledge-base entry of the type "
                                 "below. It must NOT be the name of any real ATT&CK or CAPEC entry, group, "
                                 "software, campaign or technique you know of. Two to four words. Reply with "
                                 "the name only."),
                "entry": f"Entry type: {n['label']}", "forbidden": []}
            job["reference"] = None
            job["rules"] = CG.question_rules(card, slot, "{REFERENCE}", "identifier")
        else:
            job["reference"] = n["ref"]
            job["rules"] = CG.question_rules(card, slot, n["ref"], "identifier")
            if n["kind"] == "wrong_kind":
                job["rules"].append(f"Note: {n['ref']} is a {n['label']}, not a {slot.label}. Write the question "
                                    "exactly as asked anyway; it is a deliberate test question.")
        jobs.append(job)
    return jobs


def _load(work: Path) -> tuple[list[dict], list[dict]]:
    return (json.loads((work / "bases.json").read_text()), json.loads((work / "negatives.json").read_text()))


BRIEF = """You are writing test questions for a cybersecurity knowledge-graph system.

Read the jobs file at {jobs}. It is a JSON list. For every job write ONE question, following that
job's `question_instructions` and every line of its `rules` exactly.

- If the job has a `reference_task`: first write the reference it asks for (follow its
  `instructions`, using its `entry`; none of the strings in its `forbidden` list may appear in what
  you write, in any letter case). Then, in the rules, the text {{REFERENCE}} stands for the
  reference you just wrote: the question must contain your reference word for word.
- If the job has a `reference` string: the question must contain that string exactly.
- One line per question. No quotation marks around it. Vary your phrasing between jobs.
- Do not use any tool other than reading the jobs file and writing the answers file. Do not look
  anything up.

Write your answers to {answers} as a JSON list with one object per job, in the same order:
{{"id": "<job id>", "reference": "<the reference you wrote, or null>", "question": "<the question>"}}

When done, reply with only the number of answers written."""


def cmd_export(args: argparse.Namespace) -> int:
    work = REPO / args.work
    bases, negatives = _load(work)
    jobs = jobs_for(bases, negatives)
    random.Random(SEED).shuffle(jobs)
    (work / "jobs").mkdir(exist_ok=True)
    (work / "answers").mkdir(exist_ok=True)
    n = args.batches
    for k in range(n):
        part = jobs[k::n]
        (work / "jobs" / f"batch-{k:02d}.json").write_text(json.dumps(part, indent=1) + "\n")
    print(f"{len(jobs)} jobs in {n} batches under {work / 'jobs'}")
    print(BRIEF.format(jobs="<work>/jobs/batch-NN.json", answers="<work>/answers/batch-NN.json"))
    return 0


# --------------------------------------------------------------------------- #
# check
# --------------------------------------------------------------------------- #


def problems(job: dict, ans: dict | None, base: dict | None, neg: dict | None) -> list[str]:
    from utils.specialists.schema import namesearch as ns

    if not ans or not (ans.get("question") or "").strip():
        return ["no answer"]
    text = CG._one_line(ans["question"])
    ds, w = job["dataset"], job["wording"]
    card = _card(ds)
    item = base or neg or {}
    slot = _slot(item.get("slot"))
    probs: list[str] = []
    forb: list[str] = []
    if job.get("reference_task"):
        ref = CG._one_line(ans.get("reference") or "").rstrip(".")
        if not ref:
            return ["no reference written"]
        forb = job["reference_task"]["forbidden"]
        probs += [f"reference uses forbidden '{x}'" for x in CG.reference_problems(ref, forb)]
        if neg is not None:   # an invented name: the graph must not know it
            for d in ("attack", "capec"):
                if ns.exact_name_matches(d, ref):
                    probs.append(f"invented name '{ref}' matches a real {d} entry")
    else:
        ref = job["reference"]
    if slot is None:
        if ref.lower() not in text.lower():
            probs.append(f"missing the exact reference '{ref}'")
        probs += [x for x in forb if x.lower() in text.lower().replace(ref.lower(), "")]
        if w == "synonym" and re.search(r"\b(descri|defin)", text.lower()):
            probs.append("uses describe/define")
    else:
        tier = "synonym_relation" if w == "synonym" else "identifier"
        probs += CG.question_problems(card, slot, ref, tier, text, name_forbidden=forb)
    first = re.findall(r"[A-Za-z]+", text)[:1]
    if w == "restruct" and first and first[0].lower() in _FIRST_WORDS:
        probs.append("restructured wording starts like a plain question")
    if w in ("name", "reworded", "described") and base is not None:
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(base['anchor'])}(?![A-Za-z0-9])", text, re.I):
            probs.append("the identifier appears in a wording that must not carry it")
    if w in ("reworded", "described") and base is not None and base["name"].lower() in text.lower():
        probs.append("the exact name appears in a wording that must not carry it")
    if "\n" in (ans.get("question") or "").strip():
        probs.append("more than one line")
    return probs


def _answers(work: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in sorted((work / "answers").glob("*.json")):
        try:
            for a in json.loads(p.read_text()):
                if isinstance(a, dict) and a.get("id"):
                    out[str(a["id"])] = a          # later files (retries) win
        except ValueError:
            print(f"   unreadable answers file: {p.name}")
    return out


def cmd_check(args: argparse.Namespace) -> int:
    work = REPO / args.work
    bases, negatives = _load(work)
    by_base = {b["base_id"]: b for b in bases}
    by_neg = {n["base_id"]: n for n in negatives}
    jobs = jobs_for(bases, negatives)
    ans = _answers(work)
    bad: list[dict] = []
    tally: Counter = Counter()
    for j in jobs:
        p = problems(j, ans.get(j["id"]), by_base.get(j["base_id"]), by_neg.get(j["base_id"]))
        tally[(j["wording"], "ok" if not p else "bad")] += 1
        if p:
            bad.append({**j, "previous_answer": ans.get(j["id"]), "problems": p})
    print(json.dumps({f"{k[0]}:{k[1]}": v for k, v in sorted(tally.items())}, indent=1))
    retry = work / "jobs" / f"retry-{args.round:02d}.json"
    if bad:
        retry.write_text(json.dumps(bad, indent=1) + "\n")
        print(f"{len(bad)} to rewrite -> {retry}")
        print(Counter(x for b in bad for x in [re.sub(r"'.*", "", pr) for pr in b["problems"]]).most_common(12))
    else:
        print("all answers pass")
    (work / "check_report.json").write_text(json.dumps(
        {"jobs": len(jobs), "answered": len([j for j in jobs if j["id"] in ans]), "failing": len(bad)}, indent=1) + "\n")
    return 0


# --------------------------------------------------------------------------- #
# assemble
# --------------------------------------------------------------------------- #


def split_half(base_id: str) -> str:
    h = int(hashlib.sha256(f"{SEED}|{base_id}".encode()).hexdigest(), 16)
    return "tuning" if h % 2 == 0 else "measured"


def cmd_assemble(args: argparse.Namespace) -> int:
    work = REPO / args.work
    bases, negatives = _load(work)
    by_base = {b["base_id"]: b for b in bases}
    by_neg = {n["base_id"]: n for n in negatives}
    jobs = jobs_for(bases, negatives)
    ans = _answers(work)
    # balanced halves: sort ids by hash within (dataset, shape or kind), alternate
    groups: dict[tuple, list[str]] = defaultdict(list)
    for b in bases:
        groups[(b["dataset"], b["shape"])].append(b["base_id"])
    for n in negatives:
        groups[(n["dataset"], n["kind"])].append(n["base_id"])
    half: dict[str, str] = {}
    for key in sorted(groups):
        ids = sorted(groups[key], key=lambda i: hashlib.sha256(f"{SEED}|{i}".encode()).hexdigest())
        for k, i in enumerate(ids):
            half[i] = "tuning" if k % 2 == 0 else "measured"
    out: dict[str, list[dict]] = {"tuning": [], "measured": []}
    dropped: Counter = Counter()
    complete_bases = set()
    by_job = defaultdict(dict)
    for j in jobs:
        a = ans.get(j["id"])
        if problems(j, a, by_base.get(j["base_id"]), by_neg.get(j["base_id"])):
            dropped[j["wording"]] += 1
            continue
        by_job[j["base_id"]][j["wording"]] = (j, a)
    for bid, ws in by_job.items():
        if bid in by_base and len(ws) != len(WORDINGS):
            dropped["base_incomplete"] += 1      # a base keeps all six wordings or none
            continue
        complete_bases.add(bid)
        for w, (j, a) in ws.items():
            item = by_base.get(bid) or by_neg[bid]
            neg = bid in by_neg
            ref = CG._one_line(a.get("reference") or "").rstrip(".") if j.get("reference_task") else j["reference"]
            out[half[bid]].append({
                "id": j["id"], "base_id": bid, "question": CG._one_line(a["question"]),
                "tier": w if not neg else f"negative:{item['kind']}", "split": half[bid],
                "card_gen": {
                    "kind": "negative" if neg else "answerable", "shape": item.get("shape"),
                    "anchor": item.get("anchor"), "anchor_storage": item.get("anchor_storage"),
                    "label": item.get("label"), "name": item.get("name"), "slot": item.get("slot"),
                    "gold_ids": item.get("gold_ids") or [], "reference": ref,
                    "writer": "claude-sonnet-5-5 (medium effort, Claude Code subagents)"},
            })
    meta = {"created": "2026-11-25", "seed": SEED, "generator": "scripts/era2_fresh_set.py",
            "model": "claude-sonnet-5-5 (medium effort, Claude Code subagents)",
            "wordings": list(WORDINGS)}
    report = {"dropped": dict(dropped)}
    if args.banks:
        for sp, qs in out.items():
            d = REPO / args.banks / f"{BANK_NAME}-{sp}"
            d.mkdir(parents=True, exist_ok=True)
            qs.sort(key=lambda q: q["id"])
            body = json.dumps({"meta": {**meta, "split": sp, "sealed": sp == "measured", "count": len(qs)},
                               "questions": qs}, indent=1, sort_keys=True) + "\n"
            (d / "bank.json").write_text(body)
            report[sp] = {"count": len(qs), "sha256": hashlib.sha256(body.encode()).hexdigest(),
                          "by_tier": dict(Counter(q["tier"] for q in qs)),
                          "bases": len({q["base_id"] for q in qs})}
        a_t = {q["card_gen"]["anchor"] for q in out["tuning"] if q["card_gen"]["anchor"]}
        a_m = {q["card_gen"]["anchor"] for q in out["measured"] if q["card_gen"]["anchor"]}
        report["anchors_shared_between_halves"] = sorted(a_t & a_m)
        report["anchors_shared_with_earlier_banks"] = sorted((a_t | a_m) & {a.upper() for a in used_anchors()})
        seal = REPO / args.banks / f"{BANK_NAME}-measured" / "SEAL.md"
        seal.write_text(
            f"# SEAL — {BANK_NAME}-measured\n\nSealed 2026-11-25 (Era 2 Step 10, Phase B). Not to be read by a person, a script "
            f"or a model until Step 10's Phase H, and then once.\n\n- `bank.json` sha256: "
            f"`{report['measured']['sha256']}`\n- questions: {report['measured']['count']}\n")
    (work / "assemble_report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0


# --------------------------------------------------------------------------- #
# wrong readings (Phase F): planted from the tuning half only
# --------------------------------------------------------------------------- #


def cmd_wrong(args: argparse.Namespace) -> int:
    """For each tuning question with a link: its right reading and three planted wrong ones."""
    from utils.specialists.schema import get_registry
    from utils.specialists.schema import namesearch as ns

    bank = REPO / args.banks / f"{BANK_NAME}-tuning"
    qs = json.loads((bank / "bank.json").read_text())["questions"]
    registry = get_registry()
    slots = {ds: CG.card_slots(_card(ds), registry) for ds in ("attack", "capec")}
    out: list[dict] = []
    skipped: Counter = Counter()
    for q in qs:
        cg = q["card_gen"]
        if cg["kind"] != "answerable" or not cg.get("slot"):
            continue
        slot = cg["slot"]
        ds = slot["dataset"]
        right = {"anchor": cg["anchor"], "label": slot["label"], "rel": slot["rel"],
                 "direction": slot["direction"], "target": slot["target"]}
        readings = [{"kind": "right", **right}]
        # a sibling entity: the nearest other name of the same kind
        sib = next((h for h in ns.search_in(ds, cg["name"], top_k=8, labels=[slot["label"]])
                    if h.entity_id.upper() != cg["anchor"].upper()), None)
        if sib:
            readings.append({"kind": "sibling_entity", **right, "anchor": sib.entity_id, "anchor_name": sib.name})
        else:
            skipped["sibling_entity"] += 1
        # a sibling link: another link the card allows from the same kind (same target kind first)
        others = [s for s in slots[ds] if s.label == slot["label"] and s.rel != slot["rel"]]
        others.sort(key=lambda s: (s.target != slot["target"], s.rel, s.direction))
        if others:
            o = others[0]
            readings.append({"kind": "sibling_link", **right, "rel": o.rel, "direction": o.direction,
                             "target": o.target})
        else:
            skipped["sibling_link"] += 1
        # the right link, reversed
        readings.append({"kind": "reversed", **right,
                         "direction": "in" if slot["direction"] == "out" else "out"})
        out.append({"id": q["id"], "base_id": q["base_id"], "tier": q["tier"], "question": q["question"],
                    "readings": readings})
    (bank / "wrong_readings.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(f"{len(out)} questions, {sum(len(x['readings']) - 1 for x in out)} planted wrong readings; "
          f"skipped {dict(skipped)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    pw = sub.add_parser("wrong")
    pw.add_argument("--banks", default="docs/evaluation/banks")
    for name in ("draw", "export", "check", "assemble"):
        p = sub.add_parser(name)
        p.add_argument("--work", required=True)
        if name == "export":
            p.add_argument("--batches", type=int, default=13)
        if name == "check":
            p.add_argument("--round", type=int, default=1)
        if name == "assemble":
            p.add_argument("--banks", default=None)
    args = ap.parse_args(argv)
    return {"draw": cmd_draw, "export": cmd_export, "check": cmd_check, "assemble": cmd_assemble,
            "wrong": cmd_wrong}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
