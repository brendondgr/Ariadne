#!/usr/bin/env python3
"""EXP-2026-11-023 (Era 2 Step 10, Phase A): the rules-only baseline and where it loses.

    uv run python scripts/era2_fastpath_inventory.py listen --port 18999 --log <file>   # counts model calls
    uv run python scripts/era2_fastpath_inventory.py build --out <dir>       # item and gold files
    uv run python scripts/era2_fastpath_inventory.py components --out <dir>  # look-ups on their own
    uv run python scripts/era2_fastpath_inventory.py label --out <dir>       # loss labels and metrics

``build`` writes, for each of three question sets, a ``variants.json`` the
variant harness can run (``scripts/variant_harness.py compare --out <dir>/<set>``)
and the gold slots this script labels against. ``label`` reads the scored rows
of the two configurations (``off`` = arm R, ``fast0`` = the shipped deterministic
switches with the rewrite model off) and gives every question that is not exact
one loss label (PROTOCOL "Metrics").

Nothing here calls a model, and only the paths in ``ALLOWED`` are opened as
question sets; ``scripts/tests/test_fastpath_inventory.py`` asserts no sealed bank
is among them.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import socket
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

SEED = 20261125
VARIANTS = "docs/evaluation/variants-2026-08-29/variants_with_control.json"
SLOT_GOLD = "docs/evaluation/variants-2026-08-29/slot_gold.json"
DEV = "docs/evaluation/composition/bank/bank-dev.json"
CARD_BANKS = tuple(
    f"docs/evaluation/banks/card-sonnet-2026-11-16-{ds}-{dec}-tuning/bank.json"
    for ds in ("attack", "capec") for dec in ("grounding", "relation_choice", "exit")
)
AUTHORED = ("docs/evaluation/experiments/harness-attribution-qwen-walkfix-2026-11-16")
LOST_CODINGS = "docs/research/experiments/EXP-2026-11-009-harness-attribution/data/codings.jsonl"
#: Every question-set path this script may open. Sealed banks are never listed.
ALLOWED = (VARIANTS, SLOT_GOLD, DEV, *CARD_BANKS, LOST_CODINGS)

CONFIGS = ("off", "fast0")
#: Wordings that carry neither an identifier nor the entity's exact name.
NO_NAME_TIERS = {"T4", "T5", "grounding:reworded_name", "grounding:description"}
NEGATIVE_TIERS = {"T6"}
KS_ENTITY = (1, 5, 8, 10)
KS_RELATION = (1, 3, 5)


def _open(rel: str) -> Any:
    if rel not in ALLOWED:
        raise PermissionError(f"{rel} is not on this script's allowlist")
    if "heldout" in rel:
        raise PermissionError(f"{rel} is a sealed bank")
    return json.loads((REPO / rel).read_text())


def _norm_rel(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(name).upper())


def _dataset_of(anchor: str) -> str:
    return "capec" if str(anchor).upper().startswith(("CAPEC", "CWE")) else "attack"


# --------------------------------------------------------------------------- #
# listen: a socket that counts connections (the "model calls: 0" check)
# --------------------------------------------------------------------------- #


def cmd_listen(args: argparse.Namespace) -> int:
    log = Path(args.log)
    log.write_text("")
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", args.port))
    srv.listen(64)
    print(f"listening on 127.0.0.1:{args.port}, logging to {log}", flush=True)
    while True:
        conn, addr = srv.accept()
        with log.open("a") as fh:
            fh.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} connection from {addr[0]}:{addr[1]}\n")
        conn.close()


# --------------------------------------------------------------------------- #
# build
# --------------------------------------------------------------------------- #


def build_sets() -> dict[str, dict[str, Any]]:
    """``{set: {"variants": [...], "gold": {case_key: slots}}}`` for the three sets."""
    out: dict[str, dict[str, Any]] = {}

    # -- the reworded bank: scored against the reference capture ------------- #
    variants = _open(VARIANTS)
    slot_raw = _open(SLOT_GOLD)
    slot = {r["case_id"]: r for r in (slot_raw["records"] if isinstance(slot_raw, dict) else slot_raw)}
    gold: dict[str, Any] = {}
    for v in variants:
        s = slot.get(v["case_id"], {})
        gold[_key(v)] = {
            "anchors": [str(a).upper() for a in s.get("anchors") or []],
            "relations": [s["relation"]] if s.get("relation") else [],
            "negative": v["tier"] in NEGATIVE_TIERS,
            "kind": "negative" if v["tier"] in NEGATIVE_TIERS else "answerable",
        }
    out["variants"] = {"variants": variants, "gold": gold}

    # -- dev: scored against the authored-plan answers ----------------------- #
    dev = _open(DEV)["questions"]
    rows, gold = [], {}
    for q in dev:
        task = q.get("task") or {}
        subs = q.get("sub_questions") or []
        sources = sorted({s_.get("source") for s_ in ([task] if task else subs) if s_.get("source")})
        seeds = list(task.get("seed_ids") or [])
        for s_ in subs:
            seeds.extend(s_.get("seed_ids") or [])
        if not seeds:  # two-step questions name their anchor in the spec id
            m = re.search(r"-((?:CAPEC|CWE)-\d+|[A-Z]{1,3}\d{4}(?:\.\d{3})?)-[0-9a-f]{6}$", q.get("spec_id") or "")
            seeds = [m.group(1)] if m else []
        row = {"case_id": q["id"], "bank": sources[0] if len(sources) == 1 else "federated",
               "tier": q["d_tier"], "question": q["question"]}
        rows.append(row)
        gold[_key(row)] = {
            "anchors": sorted({str(a).upper() for a in seeds}),
            "relations": [re.sub(r"\[.*\]$", "", st["predicate"]) for st in q["spec"].get("steps") or []],
            "negative": False, "kind": "answerable",
        }
    out["dev"] = {"variants": rows, "gold": gold}

    # -- Step 6's Sonnet tuning banks ---------------------------------------- #
    rows, gold = [], {}
    for path in CARD_BANKS:
        bank = _open(path)
        dataset = bank["meta"]["dataset"]
        for q in bank["questions"]:
            cg = q["card_gen"]
            slot_ = cg.get("slot") or {}
            tier = f"{cg['decision']}:{q['tier']}" if cg.get("kind") == "answerable" else f"exit:{cg.get('kind')}"
            row = {"case_id": q["id"], "bank": slot_.get("dataset") or dataset, "tier": tier,
                   "question": q["question"]}
            rows.append(row)
            anchor = str(cg.get("anchor") or "").upper()
            gold[_key(row)] = {
                "anchors": [anchor] if anchor else [],
                "relations": [slot_["rel"]] if slot_.get("rel") else [],
                "gold_ids": sorted({str(g).upper() for g in cg.get("gold_ids") or []}),
                "negative": cg.get("kind") != "answerable",
                "kind": cg.get("kind"),
                "reference": cg.get("reference"),
                "label": slot_.get("label"),
            }
    out["card"] = {"variants": rows, "gold": gold}
    return out


def _key(row: dict[str, Any]) -> str:
    return f"{row['case_id']}|{row['tier']}|{row['question']}"


def cmd_build(args: argparse.Namespace) -> int:
    out = REPO / args.out
    sets = build_sets()
    for name, data in sets.items():
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "variants.json").write_text(json.dumps(data["variants"], indent=1, sort_keys=True) + "\n")
        (d / "gold_slots.json").write_text(json.dumps(data["gold"], indent=1, sort_keys=True) + "\n")
        if name != "variants":
            # The harness needs a reference row per case. For these sets the gold is
            # not a capture, so the reference holds the gold ids (dev: none; scored
            # in `label` against the authored answers instead).
            ref = []
            seen: set[str] = set()
            for v in data["variants"]:
                if v["case_id"] in seen:
                    continue
                seen.add(v["case_id"])
                g = data["gold"][_key(v)]
                ids = sorted(set(g.get("gold_ids") or []) | set(g["anchors"]))
                ref.append({"case_id": v["case_id"], "entity_ids": ids, "queries": [], "claims": [],
                            "record_count": len(ids)})
            (d / "reference.json").write_text(json.dumps(ref, indent=1, sort_keys=True) + "\n")
        print(f"{name}: {len(data['variants'])} items -> {d.relative_to(REPO)}")
    return 0


# --------------------------------------------------------------------------- #
# components: the look-ups on their own
# --------------------------------------------------------------------------- #


def _search_union(text: str, datasets: list[str], k: int) -> list[Any]:
    from utils.specialists.schema import namesearch as ns

    hits: list[Any] = []
    for ds in datasets:
        hits.extend(ns.search_in(ds, text, top_k=k))
    hits.sort(key=lambda h: -h.score)
    return hits[:k]


def _datasets_for(bank: str, anchors: list[str]) -> list[str]:
    if bank in ("attack", "capec"):
        return [bank]
    ds = sorted({_dataset_of(a) for a in anchors}) or ["attack", "capec"]
    return ["attack", "capec"] if bank == "federated" else ds


def _schema_index() -> dict[str, tuple[Any, list[dict[str, Any]]]]:
    """Per dataset, the same BM25 index ``find_schema`` builds (utils/agent/tools.py)."""
    from utils.agent.catalog import words
    from utils.agent.tools import _toks
    from utils.planner.cards import load_source_cards
    from utils.planner.typed import catalogs_for
    from utils.specialists.schema.namesearch import NameIndex

    cards = load_source_cards()
    cats = catalogs_for({k: v for k, v in cards.items() if k in ("attack", "capec")})
    out = {}
    for ds, cat in cats.items():
        docs_src = cat.search_documents()
        docs = []
        for i, d in enumerate(docs_src):
            name_toks = _toks(words(d["name"]))
            docs.append((str(i), d["kind"], words(d["name"]), name_toks * 3 + _toks(d["text"])))
        out[ds] = (NameIndex(docs), docs_src)
    return out


def _relation_ranks(index: tuple[Any, list[dict[str, Any]]], text: str, k: int) -> list[str]:
    idx, docs = index
    seen: list[str] = []
    for h in idx.search(text, top_k=k * 12):
        d = docs[int(h.entity_id)]
        if d["kind"] != "relation":
            continue
        n = _norm_rel(d["name"])
        if n not in seen:
            seen.append(n)
        if len(seen) >= k:
            break
    return seen


def _lookup_status(dataset: str, text: str) -> tuple[str, list[str]]:
    """What ``resolve_entity`` reports for ``text`` (the logic of ``Tools._run_resolve_entity``)."""
    from utils.specialists.schema import namesearch as ns

    exact = ns.exact_name_matches(dataset, text)
    if len(exact) > 1:
        return "ambiguous_anchor", [x.entity_id.upper() for x in exact]
    one = exact[0] if exact else ns.resolve_in(dataset, text)
    if one is not None:
        return ("found:exact_name" if exact else "found:ranked"), [one.entity_id.upper()]
    hits = ns.search_in(dataset, text, top_k=5)
    if hits:
        return "candidates", [h.entity_id.upper() for h in hits]
    return "empty", []


def _names_by_id() -> dict[str, str]:
    out: dict[str, str] = {}
    for ds in ("attack", "capec"):
        path = REPO / "data" / "graphs" / ds / "canonical" / "nodes.jsonl"
        for line in path.read_text().splitlines():
            n = json.loads(line)
            nid = str(n.get("attack_id") or n.get("id") or "")
            m = re.match(r"capec:[a-z-]+:(\d+)$", nid)
            if m:
                nid = f"CAPEC-{m.group(1)}"
            if n.get("name"):
                out.setdefault(nid.upper(), str(n["name"]))
    return out


def _alias_census() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for ds in ("attack", "capec"):
        path = REPO / "data" / "graphs" / ds / "canonical" / "nodes.jsonl"
        names: dict[str, set[str]] = defaultdict(set)
        aliases: dict[str, set[str]] = defaultdict(set)
        with_alias = 0
        for line in path.read_text().splitlines():
            n = json.loads(line)
            nid = str(n.get("attack_id") or n.get("id") or "")
            if n.get("name"):
                names[str(n["name"]).strip().lower()].add(nid)
            props = n.get("properties") or {}
            al: list[str] = []
            for key in ("aliases", "x_mitre_aliases"):
                v = props.get(key) or n.get(key) or []
                if isinstance(v, str):
                    try:
                        v = json.loads(v)
                    except ValueError:
                        v = [v]
                al.extend(str(a) for a in v if isinstance(a, str))
            al = [a for a in al if a.strip().lower() != str(n.get("name") or "").strip().lower()]
            if al:
                with_alias += 1
            for a in al:
                aliases[a.strip().lower()].add(nid)
        shared = {a for a, ids in aliases.items() if len(ids) > 1}
        vs_name = {a for a, ids in aliases.items() if a in names and names[a] - ids}
        one_word = {a for a in aliases if len(a.split()) == 1}
        out[ds] = {"nodes_with_alias": with_alias, "distinct_aliases": len(aliases),
                   "shared_by_two_nodes": len(shared), "equal_to_another_nodes_name": len(vs_name),
                   "one_word": len(one_word)}
    return out


def cmd_components(args: argparse.Namespace) -> int:
    from utils.specialists.schema import namesearch as ns

    out = REPO / args.out
    sets = build_sets()
    schema = _schema_index()
    names = _names_by_id()
    res: dict[str, Any] = {"entity_recall": {}, "accept": {}, "relation_recall": {}, "lookup": {}}

    # -- name index and accept rule, whole question text --------------------- #
    for sname in ("variants", "card"):
        cells: dict[str, Counter] = defaultdict(Counter)
        acc: dict[str, Counter] = defaultdict(Counter)
        for v in sets[sname]["variants"]:
            g = sets[sname]["gold"][_key(v)]
            if g["negative"] or not g["anchors"]:
                continue
            gold = set(g["anchors"])
            dss = _datasets_for(v["bank"], g["anchors"])
            hits = [h.entity_id.upper() for h in _search_union(v["question"], dss, max(KS_ENTITY))]
            c = cells[v["tier"]]
            c["n"] += 1
            for k in KS_ENTITY:
                c[f"r@{k}"] += bool(gold & set(hits[:k]))
            a = acc[v["tier"]]
            a["n"] += 1
            accepted = [r for r in (ns.resolve_in(ds, v["question"]) for ds in dss) if r is not None]
            if accepted:
                best = max(accepted, key=lambda r: r.score)
                a["accepted_gold" if best.entity_id.upper() in gold else "accepted_wrong"] += 1
            else:
                a["refused_gold_top1" if hits[:1] and hits[0] in gold else "refused_other"] += 1
        res["entity_recall"][sname] = {t: dict(c) for t, c in sorted(cells.items())}
        res["accept"][sname] = {t: dict(c) for t, c in sorted(acc.items())}

    # -- find_schema: is the gold relation among the top matches? ------------ #
    for sname in ("variants", "card", "dev"):
        cells = defaultdict(Counter)
        for v in sets[sname]["variants"]:
            g = sets[sname]["gold"][_key(v)]
            if g["negative"] or not g["relations"]:
                continue
            want = _norm_rel(g["relations"][0])
            dss = [d for d in _datasets_for(v["bank"], g["anchors"]) if d in schema]
            ranks = [_relation_ranks(schema[d], v["question"], max(KS_RELATION)) for d in dss]
            c = cells[v["tier"]]
            c["n"] += 1
            for k in KS_RELATION:
                c[f"r@{k}"] += any(want in r[:k] for r in ranks)
        res["relation_recall"][sname] = {t: dict(c) for t, c in sorted(cells.items())}

    # -- resolve_entity on the entity phrase alone (H9) ---------------------- #
    cells = defaultdict(Counter)
    examples: list[dict[str, Any]] = []
    phrases: list[tuple[str, str, str, set[str]]] = []
    for v in sets["variants"]["variants"]:
        g = sets["variants"]["gold"][_key(v)]
        if v["tier"] != "T3" or not g["anchors"]:
            continue
        for a in g["anchors"]:
            if a in names:
                phrases.append(("T3 name", _dataset_of(a), names[a], {a}))
    for v in sets["card"]["variants"]:
        g = sets["card"]["gold"][_key(v)]
        if g["negative"] or not g["anchors"]:
            continue
        a = g["anchors"][0]
        if v["tier"] == "grounding:name" and a in names:
            phrases.append((v["tier"], v["bank"], names[a], {a}))
        elif v["tier"] in ("grounding:reworded_name", "grounding:description") and g.get("reference"):
            phrases.append((v["tier"], v["bank"], g["reference"], {a}))
    for tier, ds, text, gold in sorted(set((t, d, x, tuple(sorted(g))) for t, d, x, g in phrases)):
        status, ids = _lookup_status(ds, text)
        c = cells[tier]
        c["n"] += 1
        c[status] += 1
        if status.startswith("found"):
            ok = bool(set(ids) & set(gold))
            c[status + (":gold" if ok else ":wrong")] += 1
            if not ok and len(examples) < 40:
                examples.append({"tier": tier, "text": text, "gold": list(gold), "got": ids, "status": status})
        elif status == "candidates":
            c["candidates:gold_in_top5" if set(ids) & set(gold) else "candidates:gold_absent"] += 1
    res["lookup"] = {"by_tier": {t: dict(c) for t, c in sorted(cells.items())}, "wrong_examples": examples}

    res["aliases"] = _alias_census()
    (out / "components.json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: res[k] for k in ("entity_recall", "accept", "relation_recall")}, indent=1)[:6000])
    print(json.dumps(res["lookup"]["by_tier"], indent=1))
    print(json.dumps(res["aliases"], indent=1))
    return 0


# --------------------------------------------------------------------------- #
# label
# --------------------------------------------------------------------------- #


def _known_relations() -> set[str]:
    from utils.planner.cards import load_source_cards

    rels: set[str] = set()
    for card in load_source_cards().values():
        for r in getattr(card, "relationship_types", None) or []:
            rels.add(_norm_rel(r))
    return rels


def _query_relations(row: dict[str, Any], known: set[str]) -> set[str]:
    found: set[str] = set()
    for q in row.get("queries") or []:
        for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", q):
            n = _norm_rel(tok)
            if n in known:
                found.add(n)
    form = (row.get("rewrite") or {}).get("form") or {}
    if form.get("relation"):
        found.add(_norm_rel(form["relation"]))
    return found


def _dev_authored() -> dict[str, set[str]]:
    sys.path.insert(0, str(REPO / "scripts"))
    import era2_catalog_score as cs

    authored = cs.load_dev(Path(cs.AUTHORED))
    return {i: cs.dev_ids(a) for i, a in authored.items()}


def judge(sname: str, row: dict[str, Any], g: dict[str, Any], known: set[str],
          authored: dict[str, set[str]]) -> dict[str, Any]:
    ids = {str(i).upper() for i in row.get("entity_ids") or []}
    anchors = set(g["anchors"])
    form = (row.get("rewrite") or {}).get("form") or {}
    form_anchors = {str(a).upper() for a in form.get("anchors") or []}
    abstained = bool(row.get("abstentions")) or not ids
    if sname == "variants":
        exact = bool(row.get("records_exact"))
        gold_ids = None
        wrong_entity = bool(row.get("wrong_entity"))
    else:
        gold_ids = authored.get(row["case_id"], set()) if sname == "dev" else set(g.get("gold_ids") or [])
        exact = (ids - anchors) == (gold_ids - anchors) and (bool(ids) or not (gold_ids - anchors))
        wrong_entity = bool(ids) and not (ids & (gold_ids | anchors))
    out: dict[str, Any] = {"exact": exact, "abstained": abstained, "wrong_entity": wrong_entity,
                           "confidently_wrong": wrong_entity and not abstained}
    if g["negative"]:
        answered = bool(ids - anchors)
        out["label"] = "negative_answered" if answered else "L7"
        out["exact"] = not answered
        return out
    if exact:
        out["label"] = "ok"
        return out
    found = bool(anchors & (ids | form_anchors)) if anchors else bool(ids)
    rels = _query_relations(row, known)
    want = {_norm_rel(r) for r in g["relations"]}
    ref_rels = g.get("reference_relations")
    if not found:
        if ids:
            out["label"] = "L2"
        else:
            out["label"] = "L6" if row["tier"] in NO_NAME_TIERS else "L1"
        return out
    if not want and ref_rels is not None:
        # Amendment 1: no relation slot in the gold. The relations the gold question's
        # own reference queries named stand in for it.
        ref = set(ref_rels)
        out["label"] = "L5" if rels == ref else ("L3" if ref and not rels else "L4")
    elif not want:
        out["label"] = "L5"
    elif not rels:
        out["label"] = "L3"
    elif not want <= rels:
        out["label"] = "L4"
    else:
        some_gold = bool((ids - anchors) & (gold_ids - anchors)) if gold_ids is not None else not wrong_entity and len(ids) > len(anchors & ids)
        out["label"] = "L5" if some_gold else "L4"
    if out["label"] == "L5" and gold_ids is not None:
        out["superset"] = (gold_ids - anchors) <= (ids - anchors)
    return out


def cmd_label(args: argparse.Namespace) -> int:
    out = REPO / args.out
    sets = build_sets()
    known = _known_relations()
    authored = _dev_authored()
    lost77 = set()
    for line in (REPO / LOST_CODINGS).read_text().splitlines():
        if line.strip():
            rec = json.loads(line)
            if rec.get("arm") == "generic_planned":  # the rules planner's lost questions
                lost77.add(rec["qid"])
    metrics: dict[str, Any] = {"n_runs": 1, "seed": SEED, "configs": {}}
    labelled: list[dict[str, Any]] = []
    for cfg in CONFIGS:
        metrics["configs"][cfg] = {}
        for sname in ("variants", "dev", "card"):
            path = out / sname / f"scored_{cfg}.json"
            rows = json.loads(path.read_text())
            ref_by_case = {}
            if sname == "variants":
                ref_by_case = {r["case_id"]: sorted(_query_relations(r, known))
                               for r in json.loads((out / sname / "reference.json").read_text())}
            by_tier: dict[str, Counter] = defaultdict(Counter)
            lat: dict[str, list[float]] = defaultdict(list)
            errors = 0
            for row in rows:
                if "error" in row:
                    errors += 1
                    continue
                g = dict(sets[sname]["gold"][_key(row)])
                if sname == "variants" and not g["relations"]:
                    g["reference_relations"] = ref_by_case.get(row["case_id"], [])
                j = judge(sname, row, g, known, authored)
                tiers = [row["tier"]]
                if sname == "dev" and row["case_id"] in lost77:
                    tiers.append("lost77")
                for t in tiers:
                    c = by_tier[t]
                    c["n"] += 1
                    c["exact"] += j["exact"]
                    c["abstained"] += j["abstained"]
                    c["wrong_entity"] += j["wrong_entity"]
                    c["confidently_wrong"] += j["confidently_wrong"]
                    c[j["label"]] += 1
                    if j.get("superset"):
                        c["L5_superset"] += 1
                    lat[t].append(float((row.get("timing") or {}).get("latency_s") or 0.0))
                labelled.append({"config": cfg, "set": sname, "case_id": row["case_id"], "tier": row["tier"],
                                 "question": row["question"], "label": j["label"],
                                 "anchors_gold": g["anchors"], "relations_gold": g["relations"],
                                 "entity_ids": (row.get("entity_ids") or [])[:12],
                                 "n_ids": len(row.get("entity_ids") or []),
                                 "query_relations": sorted(_query_relations(row, known)),
                                 "form": (row.get("rewrite") or {}).get("form")})
            cell = {}
            for t, c in sorted(by_tier.items()):
                d = dict(c)
                d["exact_rate"] = round(c["exact"] / c["n"], 4)
                xs = sorted(lat[t])
                if xs:
                    d["latency_p50_s"] = round(statistics.median(xs), 3)
                    d["latency_p95_s"] = round(xs[min(len(xs) - 1, int(0.95 * len(xs)))], 3)
                cell[t] = d
            metrics["configs"][cfg][sname] = {"tiers": cell, "errors": errors, "rows": len(rows)}
    (out / "labelled.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in labelled))
    # The hand-read sample: 40 non-exact, non-refusal questions, fixed seed.
    pool = [r for r in labelled if r["label"] not in ("ok", "L7")]
    random.Random(SEED).shuffle(pool)
    (out / "handread_sample.json").write_text(json.dumps(pool[:40], indent=1, sort_keys=True) + "\n")
    comp = out / "components.json"
    if comp.exists():
        metrics["components"] = {k: v for k, v in json.loads(comp.read_text()).items()}
        metrics["components"]["lookup"].pop("wrong_examples", None)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=1, sort_keys=True) + "\n")
    for cfg in CONFIGS:
        for sname in ("variants", "dev", "card"):
            print(f"\n== {cfg} / {sname}  (errors {metrics['configs'][cfg][sname]['errors']})")
            for t, d in metrics["configs"][cfg][sname]["tiers"].items():
                labels = {k: v for k, v in d.items() if k.startswith(("L", "negative"))}
                print(f"  {t:28s} n={d['n']:4d} exact={d['exact_rate']:.4f} abst={d['abstained']:3d} "
                      f"cw={d['confidently_wrong']:3d} {labels}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    li = sub.add_parser("listen")
    li.add_argument("--port", type=int, default=18999)
    li.add_argument("--log", required=True)
    for name in ("build", "components", "label"):
        p = sub.add_parser(name)
        p.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    return {"listen": cmd_listen, "build": cmd_build, "components": cmd_components, "label": cmd_label}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
