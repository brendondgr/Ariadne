#!/usr/bin/env python3
"""Era 2 Step 10, Phases D-H: build the run sets, score runs, and compare two configurations.

The runs themselves are ``scripts/variant_harness.py compare --rewrite <posture>`` (postures
``fast0``, ``fast_ladder``, ``fast_link``, ``fast_all``). This script only prepares their inputs
and reads their outputs.

  build   the four run sets: the reworded bank, dev and Step 6's tuning banks (copied from the
          Phase A run, with its reference capture) and the fresh tuning half
  score   per set and wording: exact, abstained, wrong entity, confidently wrong, negatives answered
  pair    question-by-question differences between two configurations (lost, gained, changed)
  ground  the ladder on its own: status per wording, how often ``found`` is the gold entity,
          and whether the gold entity is among the candidates

Sealed banks are never opened: every path is on ``ALLOWED`` and none may contain ``measured``
or ``heldout`` unless ``--measured`` is given (Phase H only).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import era2_fastpath_inventory as inv  # noqa: E402

PHASE_A = "docs/evaluation/experiments/fastpath-baseline-2026-11-25"
FRESH_TUNING = "docs/evaluation/banks/reword-2026-11-25-tuning/bank.json"
FRESH_MEASURED = "docs/evaluation/banks/reword-2026-11-25-measured/bank.json"
SETS = ("variants", "dev", "card", "fresh")
NO_NAME = inv.NO_NAME_TIERS | {"reworded", "described"}


def _load_bank(rel: str, *, measured: bool = False) -> dict[str, Any]:
    if ("measured" in rel or "heldout" in rel) and not (measured and rel == FRESH_MEASURED):
        raise PermissionError(f"{rel} is sealed")
    if rel not in (FRESH_TUNING, FRESH_MEASURED):
        raise PermissionError(f"{rel} is not on this script's allowlist")
    return json.loads((REPO / rel).read_text())


def fresh_set(rel: str = FRESH_TUNING, *, measured: bool = False) -> dict[str, Any]:
    """The fresh bank as harness rows and gold slots (the same shape as Phase A's card set)."""
    bank = _load_bank(rel, measured=measured)
    rows, gold = [], {}
    for q in bank["questions"]:
        cg = q["card_gen"]
        slot = cg.get("slot") or {}
        row = {"case_id": q["id"], "bank": slot.get("dataset") or "attack", "tier": q["tier"],
               "question": q["question"]}
        rows.append(row)
        anchor = str(cg.get("anchor") or "").upper()
        negative = cg.get("kind") != "answerable"
        gold[inv._key(row)] = {
            "anchors": [anchor] if anchor and not negative else [],
            "relations": [slot["rel"]] if slot.get("rel") and cg.get("shape") != "describe" else [],
            "gold_ids": sorted({str(g).upper() for g in cg.get("gold_ids") or []}),
            "negative": negative, "kind": cg.get("kind"), "reference": cg.get("reference"),
            "label": cg.get("label") or slot.get("label"), "slot": slot, "shape": cg.get("shape"),
            "name": cg.get("name"), "base_id": q.get("base_id"),
        }
    return {"variants": rows, "gold": gold}


def cmd_proof(args: argparse.Namespace) -> int:
    """Part 3's small proof sets: the reworded bank's 120 gold questions, and the fresh tuning
    half's name, paraphrased and described wordings (180)."""
    out = REPO / args.out
    src = REPO / PHASE_A / "variants"
    d = out / "proof_variants"
    d.mkdir(parents=True, exist_ok=True)
    rows = [r for r in json.loads((src / "variants.json").read_text()) if r["tier"] == "T0"]
    gold = json.loads((src / "gold_slots.json").read_text())
    (d / "variants.json").write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    (d / "gold_slots.json").write_text(json.dumps({inv._key(r): gold[inv._key(r)] for r in rows}, indent=1, sort_keys=True) + "\n")
    shutil.copy(src / "reference.json", d / "reference.json")
    data = fresh_set(FRESH_TUNING)
    keep = [r for r in data["variants"] if r["tier"] in ("name", "reworded", "described")]
    d2 = out / "proof_fresh"
    d2.mkdir(parents=True, exist_ok=True)
    (d2 / "variants.json").write_text(json.dumps(keep, indent=1, sort_keys=True) + "\n")
    (d2 / "gold_slots.json").write_text(json.dumps({inv._key(r): data["gold"][inv._key(r)] for r in keep}, indent=1, sort_keys=True) + "\n")
    ref = []
    for v in keep:
        g = data["gold"][inv._key(v)]
        ids = sorted(set(g["gold_ids"]) | set(g["anchors"]))
        ref.append({"case_id": v["case_id"], "entity_ids": ids, "queries": [], "claims": [], "record_count": len(ids)})
    (d2 / "reference.json").write_text(json.dumps(ref, indent=1, sort_keys=True) + "\n")
    print(f"proof sets: {len(rows)} gold questions, {len(keep)} fresh tuning questions")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    out = REPO / args.out
    for name in ("variants", "dev", "card"):
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        for f in ("variants.json", "gold_slots.json", "reference.json"):
            shutil.copy(REPO / PHASE_A / name / f, d / f)
    data = fresh_set(FRESH_MEASURED if args.measured else FRESH_TUNING, measured=args.measured)
    d = out / ("measured" if args.measured else "fresh")
    d.mkdir(parents=True, exist_ok=True)
    (d / "variants.json").write_text(json.dumps(data["variants"], indent=1, sort_keys=True) + "\n")
    (d / "gold_slots.json").write_text(json.dumps(data["gold"], indent=1, sort_keys=True) + "\n")
    ref, seen = [], set()
    for v in data["variants"]:
        if v["case_id"] in seen:
            continue
        seen.add(v["case_id"])
        g = data["gold"][inv._key(v)]
        ids = sorted(set(g["gold_ids"]) | set(g["anchors"]))
        ref.append({"case_id": v["case_id"], "entity_ids": ids, "queries": [], "claims": [],
                    "record_count": len(ids)})
    (d / "reference.json").write_text(json.dumps(ref, indent=1, sort_keys=True) + "\n")
    print(f"built {d.relative_to(REPO)}: {len(data['variants'])} items")
    return 0


# --------------------------------------------------------------------------- #
# score and pair
# --------------------------------------------------------------------------- #


def _judged(out: Path, sname: str, cfg: str, authored: dict[str, set[str]], known: set[str]) -> dict[str, dict]:
    """``{row key: {row, verdict}}`` for one set and configuration."""
    gold = json.loads((out / sname / "gold_slots.json").read_text())
    rows = json.loads((out / sname / f"scored_{cfg}.json").read_text())
    res: dict[str, dict] = {}
    kind = "variants" if sname.endswith("variants") else ("dev" if sname == "dev" else "card")
    for row in rows:
        key = inv._key(row)
        if "error" in row:
            res[key] = {"row": row, "error": True, "tier": row["tier"]}
            continue
        g = gold[key]
        if kind == "card" and g.get("gold_ids"):
            # The pipeline reports an ATT&CK taxonomy entry under the ATT&CK id it denotes; the
            # bank's gold holds its storage id. Both name one node, so they are compared as one.
            g = {**g, "gold_ids": [_public_id(x) for x in g["gold_ids"]]}
        j = inv.judge(kind, row, g, known, authored)
        # "right": exact, or (a "what is X" question) the entity itself is returned. Its
        # dossier may list neighbours, which the strict comparison counts against it.
        ids = {str(i).upper() for i in row.get("entity_ids") or []}
        if g.get("shape") == "describe" and not g["negative"]:
            right = bool(g["anchors"]) and set(g["anchors"]) <= ids and not j["abstained"]
        else:
            right = bool(j["exact"])
        res[key] = {"row": row, "tier": row["tier"], "gold": gold[key], **j, "right": right}
    return res


def _public_id(storage_id: str) -> str:
    m = re.match(r"^CAPEC:TAXONOMY:ATTACK:(\d+(?:\.\d+)?)$", str(storage_id))
    return f"T{m.group(1)}" if m else storage_id


def _answered(v: dict) -> bool:
    return not v.get("error") and bool(v["row"].get("entity_ids")) and not v["abstained"]


def cmd_score(args: argparse.Namespace) -> int:
    out = REPO / args.out
    authored, known = inv._dev_authored(), inv._known_relations()
    result: dict[str, Any] = {}
    for cfg in args.configs.split(","):
        result[cfg] = {}
        for sname in args.sets.split(","):
            if not (out / sname / f"scored_{cfg}.json").exists():
                continue
            by: dict[str, Counter] = defaultdict(Counter)
            for v in _judged(out, sname, cfg, authored, known).values():
                c = by[v["tier"]]
                c["n"] += 1
                if v.get("error"):
                    c["errors"] += 1
                    continue
                for k in ("exact", "right", "abstained", "wrong_entity", "confidently_wrong"):
                    c[k] += bool(v[k])
                c["negative_answered"] += v["label"] == "negative_answered"
                rt = (v["row"].get("rewrite") or {}).get("route") or {}
                if rt:
                    c[f"route:{rt.get('outcome')}"] += 1
                    if rt.get("outcome") == "answer_now":
                        c["fast_right"] += bool(v["right"])
                c["lat_ms_sum"] += int(1000 * float((v["row"].get("timing") or {}).get("latency_s") or 0.0))
            result[cfg][sname] = {t: dict(c) for t, c in sorted(by.items())}
            print(f"\n== {cfg} / {sname}")
            for t, c in sorted(by.items()):
                extra = " ".join(f"{k}={n}" for k, n in sorted(c.items()) if k.startswith(("route:", "fast_")))
                print(f"  {t:38s} n={c['n']:4d} exact={c['exact']:4d} abst={c['abstained']:4d} "
                      f"right={c['right']:4d} wrong={c['wrong_entity']:3d} cw={c['confidently_wrong']:3d} "
                      f"neg_ans={c['negative_answered']:2d} err={c['errors']:2d} {extra}")
    if args.name:
        (out / args.name).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    return 0


def cmd_pair(args: argparse.Namespace) -> int:
    """``b`` against ``a``: lost, gained, and answers that changed where ``a`` was exact."""
    out = REPO / args.out
    authored, known = inv._dev_authored(), inv._known_relations()
    summary: dict[str, Any] = {}
    detail: list[dict[str, Any]] = []
    for sname in args.sets.split(","):
        a = _judged(out, sname, args.a, authored, known)
        b = _judged(out, sname, args.b, authored, known)
        c = Counter()
        for key in a:
            va, vb = a[key], b[key]
            if va.get("error") or vb.get("error"):
                c["errors"] += 1
                continue
            ida, idb = sorted(va["row"].get("entity_ids") or []), sorted(vb["row"].get("entity_ids") or [])
            c["n"] += 1
            c["same_ids"] += ida == idb
            kind = None
            if va["exact"] and not vb["exact"]:
                kind = "lost"
            elif vb["exact"] and not va["exact"]:
                kind = "gained"
            elif va["exact"] and ida != idb:
                kind = "changed_still_exact"
            if vb["confidently_wrong"] and not va["confidently_wrong"]:
                c["new_confidently_wrong"] += 1
                kind = kind or "new_confidently_wrong"
            if va["confidently_wrong"] and not vb["confidently_wrong"]:
                c["fixed_confidently_wrong"] += 1
            if vb["label"] == "negative_answered" and va["label"] != "negative_answered":
                kind = "negative_now_answered"
            if kind:
                c[kind] += 1
                detail.append({"set": sname, "kind": kind, "tier": va["tier"], "case_id": va["row"]["case_id"],
                               "question": va["row"]["question"], "a_ids": ida[:8], "b_ids": idb[:8],
                               "gold_anchors": va["gold"]["anchors"], "gold_relations": va["gold"]["relations"],
                               "b_form": (vb["row"].get("rewrite") or {}).get("form"),
                               "b_route": (vb["row"].get("rewrite") or {}).get("route")})
        summary[sname] = dict(c)
        print(sname, dict(c))
    name = args.name or f"pair_{args.a}_vs_{args.b}.json"
    (out / name).write_text(json.dumps({"a": args.a, "b": args.b, "summary": summary, "detail": detail},
                                       indent=1, sort_keys=True) + "\n")
    return 0


# --------------------------------------------------------------------------- #
# ground: the ladder on its own
# --------------------------------------------------------------------------- #


def _ids_for(text: str, datasets: list[str]) -> dict[str, tuple[str, ...]]:
    from utils.planner.canonical import _ids_in

    from utils.specialists.resolve import ladder as L

    return {ds: tuple(dict.fromkeys(_ids_in(text, ds) + L.held_ids(text, ds))) for ds in datasets
            if _ids_in(text, ds) or L.held_ids(text, ds)}


def cmd_ground(args: argparse.Namespace) -> int:
    """Status per wording in both scopes, on the fresh tuning half and Step 6's grounding items."""
    from utils.planner.cards import load_source_cards
    from utils.specialists.resolve import _schema_word_set
    from utils.specialists.resolve import ladder as L

    out = REPO / args.out
    cards = load_source_cards()
    live = [d for d in ("attack", "capec") if d in cards]
    words = {d: _schema_word_set(cards[d]) for d in live}
    vocab = {d: L.live_vocabulary({k: cards[k] for k in live}) for d in live}
    res: dict[str, Any] = {}
    wrong: list[dict[str, Any]] = []
    for sname in ("fresh", "card"):
        rows = json.loads((out / sname / "variants.json").read_text())
        gold = json.loads((out / sname / "gold_slots.json").read_text())
        for scope in L.SCOPES:
            by: dict[str, Counter] = defaultdict(Counter)
            for row in rows:
                g = gold[inv._key(row)]
                if sname == "card" and not row["tier"].startswith(("grounding", "exit")):
                    continue
                text = row["question"] if scope == "question" else str(g.get("reference") or "")
                if not text:
                    continue
                r = L.ground(text, scope=scope, datasets=live, ids=_ids_for(text, live),
                             schema_words=words if scope == "question" else None,
                             card_words=vocab if scope == "question" else None)
                c = by[row["tier"]]
                c["n"] += 1
                c[r.status] += 1
                anchors = set(g["anchors"])
                got = {m.entity_id.upper() for m in r.matches}
                if r.status == L.FOUND:
                    ok = bool(anchors) and got <= anchors
                    c["found_right"] += ok
                    c[f"found_by_{r.how}"] += 1
                    if g["negative"] and g.get("kind") != "ambiguous":
                        c["negative_found"] += 1
                    if not ok:
                        wrong.append({"set": sname, "scope": scope, "tier": row["tier"], "text": text,
                                      "gold": sorted(anchors), "got": r.to_dict(), "kind": g.get("kind")})
                elif anchors:
                    c["gold_in_matches"] += bool(anchors & got)
                    top1 = r.matches[0].entity_id.upper() if r.matches else ""
                    c["gold_top1"] += top1 in anchors
            res[f"{sname}:{scope}"] = {t: dict(c) for t, c in sorted(by.items())}
            print(f"\n== {sname} / {scope} scope")
            for t, c in sorted(by.items()):
                print(f"  {t:34s} n={c['n']:3d} found={c['found']:3d} right={c['found_right']:3d} "
                      f"amb={c['ambiguous']:3d} cand={c['candidates']:3d} none={c['none']:3d} "
                      f"not_found={c['not_found']:3d} gold_in_cands={c['gold_in_matches']:3d} "
                      f"top1={c['gold_top1']:3d} neg_found={c['negative_found']:2d}")
    (out / args.name).write_text(json.dumps({"statuses": res, "found_not_gold": wrong}, indent=1, sort_keys=True) + "\n")
    print(f"\nfound but not gold: {len(wrong)}")
    return 0


def _link_items(out: Path) -> list[dict[str, Any]]:
    """Every tuning question with a gold option: the fresh half's hops and Step 6's relation items."""
    items: list[dict[str, Any]] = []
    for sname in ("fresh", "card"):
        rows = json.loads((out / sname / "variants.json").read_text())
        gold = json.loads((out / sname / "gold_slots.json").read_text())
        for r in rows:
            g = gold[inv._key(r)]
            slot = g.get("slot") or {}
            if g["negative"] or not g["anchors"]:
                continue
            items.append({"set": sname, "tier": r["tier"], "question": r["question"], "dataset": r["bank"],
                          "anchor": g["anchors"][0], "label": g.get("label"), "slot": slot,
                          "relations": g["relations"], "reference": g.get("reference"), "name": g.get("name"),
                          "base_id": g.get("base_id") or r["case_id"], "shape": g.get("shape")})
    return items


def cmd_link(args: argparse.Namespace) -> int:
    """K5-K7 on the tuning data: is the top option the gold one, and what margin makes accepts safe?

    The entity is taken as found (its gold kind and the words that named it), so this
    measures the relation choice alone. Fit on even base questions, judge on odd.
    """
    from utils.agent import link_choice as K
    from utils.agent.catalog import catalog_for
    from utils.planner.cards import load_source_cards
    from utils.specialists.resolve import ladder as L

    out = REPO / args.out
    cards = load_source_cards()
    cats = {d: catalog_for(cards[d]) for d in ("attack", "capec")}
    items = [i for i in _link_items(out) if i["slot"].get("rel") and i["shape"] != "describe"
             and i["tier"] in ("original", "synonym", "restruct", "name")]
    bases = sorted({i["base_id"] for i in items})
    half = {b: n % 2 for n, b in enumerate(bases)}
    res: dict[str, Any] = {}
    for mode in K.ALIAS_MODES:
        rows = []
        for it in items:
            cat = cats[it["dataset"]]
            mention = it["anchor"] if it["tier"] != "name" else (it["name"] or it["reference"])
            mentions = [mention] + list(L.held_ids(it["question"], it["dataset"]))
            ch = K.choose(it["question"], mentions=mentions, kinds=[it["label"]], catalog=cat, aliases=mode,
                          values=(0.0, 1.0))
            slot = it["slot"]
            def is_gold(o: Any) -> bool:
                return (o.relation, o.direction, o.target) == (slot["rel"], slot["direction"], slot["target"])
            opts = ch.options
            if ch.rule.startswith("K3"):
                rows.append({**it, "k3": True, "right": is_gold(ch.accepted[0]), "top": 99.0, "ratio": 99.0,
                             "half": half[it["base_id"]], "rule": ch.rule})
                continue
            top = opts[0] if opts else None
            second = opts[1].score if len(opts) > 1 else 0.0
            rows.append({**it, "k3": False, "right": bool(top) and is_gold(top.option),
                         "top": top.score if top else 0.0,
                         "ratio": (top.score / second) if top and second else 99.0,
                         "gold_rank": next((n for n, s in enumerate(opts) if is_gold(s.option)), -1),
                         "half": half[it["base_id"]], "rule": ch.rule,
                         "got": top.option.relation + ":" + top.option.direction + ":" + top.option.target if top else ""})
        by: dict[str, Counter] = defaultdict(Counter)
        for r in rows:
            c = by[r["tier"]]
            c["n"] += 1
            c["k3"] += r["k3"]
            c["k3_right"] += r["k3"] and r["right"]
            c["top_right"] += r["right"]
            c["gold_top3"] += r["k3"] and r["right"] or (0 <= r.get("gold_rank", -1) < 3)
        # fit: the smallest margin (then floor) with accepted precision >= 0.98 on the fit half
        best = None
        scored = [r for r in rows if not r["k3"] and r["top"] > 0]
        for margin in (1.0, 1.05, 1.1, 1.15, 1.2, 1.25, 1.3, 1.4, 1.5, 1.75, 2.0, 2.5, 3.0):
            for floor in (0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0):
                acc = [r for r in scored if r["half"] == 0 and r["top"] >= floor and r["ratio"] >= margin]
                if not acc:
                    continue
                prec = sum(r["right"] for r in acc) / len(acc)
                if prec >= 0.98 and (best is None or len(acc) > best[2]):
                    best = (floor, margin, len(acc), prec)
        fit = {"floor": best[0], "margin": best[1]} if best else None
        judged = None
        if best:
            for h, name in ((0, "fit_half"), (1, "judged_half")):
                acc = [r for r in scored if r["half"] == h and r["top"] >= best[0] and r["ratio"] >= best[1]]
                part = {"scored": sum(1 for r in scored if r["half"] == h), "accepted": len(acc),
                        "accepted_right": sum(r["right"] for r in acc)}
                judged = {**(judged or {}), name: part}
        k3 = [r for r in rows if r["k3"]]
        res[mode] = {"tiers": {t: dict(c) for t, c in sorted(by.items())}, "fit": fit, "halves": judged,
                     "k3": {"n": len(k3), "right": sum(r["right"] for r in k3)},
                     "k3_wrong": [{"q": r["question"], "slot": r["slot"], "rule": r["rule"]} for r in k3 if not r["right"]][:20]}
        print(f"\n== aliases={mode}  fit={fit}  halves={judged}  K3 {res[mode]['k3']}")
        for t, c in sorted(by.items()):
            print(f"  {t:36s} n={c['n']:3d} k3={c['k3']:3d} k3_right={c['k3_right']:3d} top_right={c['top_right']:3d} gold_top3={c['gold_top3']:3d}")
        if mode == args.show:
            for r in rows:
                if not r["right"] and r["set"] == "fresh":
                    print("   x", r["tier"], "|", r["question"][:80], "| want", r["slot"]["rel"], r["slot"]["direction"], r["slot"]["target"], "| got", r.get("got") or r["rule"], round(r["ratio"], 2))
    (out / args.name).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    return 0


WRONG_TUNING = "docs/evaluation/banks/reword-2026-11-25-tuning/wrong_readings.json"


def cmd_checks(args: argparse.Namespace) -> int:
    """Phase F: each check on every planted reading. False alarms on right readings, catches on wrong ones.

    The store is asked only for the baseline (does a wrong reading retrieve records at all?).
    Thresholds are fitted on even base questions and judged on odd ones.
    """
    from utils.agent import reading_check as C
    from utils.agent.catalog import catalog_for
    from utils.planner.cards import load_source_cards
    from utils.specialists.resolve import _schema_word_set
    from utils.specialists.resolve import ladder as L
    from utils.specialists.schema import namesearch as ns

    out = REPO / args.out
    cards = load_source_cards()
    live = ["attack", "capec"]
    cats = {d: catalog_for(cards[d]) for d in live}
    words_ = {d: _schema_word_set(cards[d]) for d in live}
    vocab = {d: L.live_vocabulary({k: cards[k] for k in live}) for d in live}
    rows = json.loads((out / "fresh" / "variants.json").read_text())
    gold = json.loads((out / "fresh" / "gold_slots.json").read_text())
    by_id = {r["case_id"]: (r, gold[inv._key(r)]) for r in rows}
    items = json.loads((REPO / WRONG_TUNING).read_text())
    bases = sorted({i["base_id"] for i in items})
    half = {b: n % 2 for n, b in enumerate(bases)}
    backends = None
    if not args.no_store:
        import era2_card_bank as cb

        backends, _handles = cb.backends()
    names = {d: {e.entity_id: e.name for e in L.exact_index(d).entries if e.how == "name"} for d in live}
    recs: list[dict[str, Any]] = []
    for it in items:
        row, g = by_id[it["id"]]
        ds = row["bank"]
        cat = cats[ds]
        q = it["question"]
        ground = L.ground(q, scope="question", datasets=[ds], ids=_ids_for(q, [ds]), schema_words=words_,
                          card_words=vocab)
        mentions = [m for m in (g.get("reference"), g["anchors"][0] if g["anchors"] else None) if m]
        for rd in it["readings"]:
            name = rd.get("anchor_name") or names[ds].get(rd["anchor"]) or g.get("name") or rd["anchor"]
            reading = C.Reading(ds, rd["anchor"], name, rd["label"], rd["rel"], rd["direction"], rd["target"],
                                ns.description_of(ds, rd["anchor"]))
            others = [C.Reading(ds, m.entity_id, m.name, m.label, rd["rel"], rd["direction"], rd["target"],
                                ns.description_of(ds, m.entity_id))
                      for m in ground.matches if m.entity_id.upper() != rd["anchor"].upper()]
            kind = C.kind_check(q, cat, reading, mentions=mentions)
            rb = C.read_back(q, cat, reading, C.siblings_of(cat, reading, others))
            nonempty = None
            if backends is not None:
                from utils.agent.exact import SetSpec, fetch

                seed = rd["anchor"]
                m = __import__("re").match(r"^CAPEC-(\d+)$", seed)
                if ds == "capec" and m:
                    seed = f"capec:attack-pattern:{m.group(1)}"
                try:
                    got = fetch(backends[ds], SetSpec((seed,), rd["rel"], rd["direction"], rd["target"], rd["label"]))
                    nonempty = bool(got.ids)
                except Exception:  # noqa: BLE001 - an option the store refuses retrieves nothing
                    nonempty = False
            recs.append({"id": it["id"], "tier": it["tier"], "half": half[it["base_id"]], "kind": rd["kind"],
                         "kind_check": kind, "rank": rb.rank, "ratio": rb.ratio, "nonempty": nonempty,
                         "status": ground.status})
    right = [r for r in recs if r["kind"] == "right"]
    wrong = [r for r in recs if r["kind"] != "right"]
    kinds = sorted({r["kind"] for r in wrong})

    def table(passes: Any, part: list[dict[str, Any]]) -> dict[str, Any]:
        rs = [r for r in part if r["kind"] == "right"]
        outp = {"right": len(rs), "right_rejected": sum(1 for r in rs if not passes(r))}
        for k in kinds:
            ws = [r for r in part if r["kind"] == k]
            outp[k] = {"n": len(ws), "caught": sum(1 for r in ws if not passes(r))}
        return outp

    res: dict[str, Any] = {"n_right": len(right), "n_wrong": len(wrong)}
    res["verifier_alone"] = {k: {"n": sum(1 for r in wrong if r["kind"] == k and r["nonempty"] is not None),
                                 "retrieves_records": sum(1 for r in wrong if r["kind"] == k and r["nonempty"])}
                             for k in kinds}
    res["kind_check"] = {"all": table(lambda r: r["kind_check"] is not False, recs),
                         "fit_half": table(lambda r: r["kind_check"] is not False, [r for r in recs if r["half"] == 0]),
                         "judged_half": table(lambda r: r["kind_check"] is not False, [r for r in recs if r["half"] == 1]),
                         "no_kind_word": sum(1 for r in right if r["kind_check"] is None)}
    # read-back: the loosest margin on the fit half with false alarms <= 0.02
    fit = [r for r in recs if r["half"] == 0]
    margin = None
    for m in (3.0, 2.0, 1.5, 1.3, 1.2, 1.15, 1.1, 1.05, 1.02, 1.0):
        t = table(lambda r, m=m: r["rank"] == 0 and r["ratio"] >= m, fit)
        if t["right"] and t["right_rejected"] / t["right"] <= 0.02:
            margin = m
            break
    res["read_back"] = {"margin_fitted": margin,
                        "rank0_any_margin": table(lambda r: r["rank"] == 0, recs),
                        "by_tier_rank0": {t: table(lambda r: r["rank"] == 0, [r for r in recs if r["tier"] == t])
                                          for t in sorted({r["tier"] for r in recs})}}
    if margin is not None:
        res["read_back"]["fit_half"] = table(lambda r: r["rank"] == 0 and r["ratio"] >= margin, fit)
        res["read_back"]["judged_half"] = table(lambda r: r["rank"] == 0 and r["ratio"] >= margin,
                                                [r for r in recs if r["half"] == 1])
    both = lambda r: r["kind_check"] is not False and r["rank"] == 0  # noqa: E731
    res["kind_and_read_back_rank0"] = table(both, recs)
    print(json.dumps(res, indent=1))
    (out / args.name).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    (out / "checks_rows.json").write_text(json.dumps(recs) + "\n")
    return 0


def _ranked(text: str, live: list[str], drop: set[str] = frozenset(), k: int = 10) -> list[Any]:
    from utils.specialists.schema import namesearch as ns

    hits = [h for ds in live for h in ns.search_in(ds, text, top_k=k + len(drop))
            if h.entity_id.upper() not in drop]
    hits.sort(key=lambda h: -h.score)
    return hits[:k]


def cmd_none(args: argparse.Namespace) -> int:
    """L8: fit a floor on the top score and a gap to the runner-up; judge on the other half.

    *Absent* items: the no-name wordings with their gold entity removed from the ranking,
    and the invented-name controls. *Present* items: the same wordings, untouched.
    Halves are split by base question (even and odd position in sorted base ids).
    """
    out = REPO / args.out
    live = ["attack", "capec"]
    rows = json.loads((out / "fresh" / "variants.json").read_text())
    gold = json.loads((out / "fresh" / "gold_slots.json").read_text())
    bases = sorted({gold[inv._key(r)]["base_id"] for r in rows})
    half = {b: i % 2 for i, b in enumerate(bases)}
    items: list[dict[str, Any]] = []
    for scope in ("question", "phrase"):
        for r in rows:
            g = gold[inv._key(r)]
            text = r["question"] if scope == "question" else str(g.get("reference") or "")
            if r["tier"] in ("reworded", "described"):
                for absent in (False, True):
                    hits = _ranked(text, live, set(g["anchors"]) if absent else set())
                    top = hits[0].score if hits else 0.0
                    second = hits[1].score if len(hits) > 1 else 0.0
                    items.append({"scope": scope, "half": half[g["base_id"]], "absent": absent, "top": top,
                                  "ratio": top / second if second else 99.0, "tier": r["tier"]})
            elif r["tier"] == "negative:invented_name":
                hits = _ranked(text, live)
                top = hits[0].score if hits else 0.0
                second = hits[1].score if len(hits) > 1 else 0.0
                items.append({"scope": scope, "half": half[g["base_id"]], "absent": True, "top": top,
                              "ratio": top / second if second else 99.0, "tier": r["tier"]})
    res: dict[str, Any] = {}
    for scope in ("question", "phrase"):
        sub = [i for i in items if i["scope"] == scope]
        fit = [i for i in sub if i["half"] == 0]
        judge = [i for i in sub if i["half"] == 1]
        floors = sorted({round(i["top"], 2) for i in fit})
        best = None
        for floor in floors:
            fa = sum(1 for i in fit if not i["absent"] and i["top"] < floor)
            present = sum(1 for i in fit if not i["absent"])
            if present and fa / present > 0.05:
                break
            rec = sum(1 for i in fit if i["absent"] and i["top"] < floor)
            best = (floor, rec, fa)
        floor = best[0] if best else 0.0

        def rates(part: list[dict[str, Any]]) -> dict[str, Any]:
            pres = [i for i in part if not i["absent"]]
            abs_ = [i for i in part if i["absent"]]
            return {"present": len(pres), "false_alarms": sum(1 for i in pres if i["top"] < floor),
                    "absent": len(abs_), "caught": sum(1 for i in abs_ if i["top"] < floor)}

        res[scope] = {"floor": floor, "fit_half": rates(fit), "judged_half": rates(judge),
                      "top_score_quartiles": {
                          "present": _quartiles([i["top"] for i in sub if not i["absent"]]),
                          "absent": _quartiles([i["top"] for i in sub if i["absent"]])},
                      "ratio_quartiles": {
                          "present": _quartiles([i["ratio"] for i in sub if not i["absent"]]),
                          "absent": _quartiles([i["ratio"] for i in sub if i["absent"]])}}
        print(scope, json.dumps(res[scope]))
    (out / args.name).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    return 0


def _quartiles(xs: list[float]) -> list[float]:
    xs = sorted(xs)
    return [round(xs[int(q * (len(xs) - 1))], 2) for q in (0.1, 0.25, 0.5, 0.75, 0.9)] if xs else []


def cmd_rerank(args: argparse.Namespace) -> int:
    """The shipped reranker (off by default) as an orderer of candidates: top-1 with and without."""
    from utils.specialists.schema import rerank as rr

    out = REPO / args.out
    rows = json.loads((out / "fresh" / "variants.json").read_text())
    gold = json.loads((out / "fresh" / "gold_slots.json").read_text())
    res: dict[str, Counter] = defaultdict(Counter)
    backend_seen = ""
    for r in rows:
        g = gold[inv._key(r)]
        if r["tier"] not in ("name", "reworded", "described"):
            continue
        ds = r["bank"]
        from utils.specialists.schema import namesearch as ns

        pool = ns.search_in(ds, r["question"], top_k=rr.pool_size())
        try:
            ordered, backend_seen = rr.rerank(r["question"], pool, dataset=ds)
        except Exception as exc:  # noqa: BLE001 - recorded, not hidden
            print(f"reranker unavailable: {type(exc).__name__}: {exc}")
            (out / args.name).write_text(json.dumps({"error": f"{type(exc).__name__}: {exc}"}) + "\n")
            return 0
        c = res[r["tier"]]
        c["n"] += 1
        anchors = set(g["anchors"])
        c["bm25_top1"] += bool(pool) and pool[0].entity_id.upper() in anchors
        c["rerank_top1"] += bool(ordered) and ordered[0].entity_id.upper() in anchors
        c["bm25_top8"] += any(h.entity_id.upper() in anchors for h in pool[:8])
        c["rerank_top8"] += any(h.entity_id.upper() in anchors for h in ordered[:8])
    final = {"backend": str(backend_seen), "tiers": {t: dict(c) for t, c in sorted(res.items())}}
    print(json.dumps(final, indent=1))
    (out / args.name).write_text(json.dumps(final, indent=1, sort_keys=True) + "\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", required=True)
    b.add_argument("--measured", action="store_true", help="Phase H only: open the sealed measured half")
    b.set_defaults(fn=cmd_build)
    pf = sub.add_parser("proof")
    pf.add_argument("--out", required=True)
    pf.set_defaults(fn=cmd_proof)
    s = sub.add_parser("score")
    s.add_argument("--out", required=True)
    s.add_argument("--configs", required=True)
    s.add_argument("--sets", default=",".join(SETS))
    s.add_argument("--name", default=None)
    s.set_defaults(fn=cmd_score)
    p = sub.add_parser("pair")
    p.add_argument("--out", required=True)
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--sets", default=",".join(SETS))
    p.add_argument("--name", default=None)
    p.set_defaults(fn=cmd_pair)
    g = sub.add_parser("ground")
    g.add_argument("--out", required=True)
    g.add_argument("--name", default="ground.json")
    g.set_defaults(fn=cmd_ground)
    n = sub.add_parser("none")
    n.add_argument("--out", required=True)
    n.add_argument("--name", default="none_rule.json")
    n.set_defaults(fn=cmd_none)
    lk = sub.add_parser("link")
    lk.add_argument("--out", required=True)
    lk.add_argument("--name", default="link_fit.json")
    lk.add_argument("--show", default="")
    lk.set_defaults(fn=cmd_link)
    ck = sub.add_parser("checks")
    ck.add_argument("--out", required=True)
    ck.add_argument("--name", default="checks.json")
    ck.add_argument("--no-store", action="store_true")
    ck.set_defaults(fn=cmd_checks)
    rk = sub.add_parser("rerank")
    rk.add_argument("--out", required=True)
    rk.add_argument("--name", default="rerank.json")
    rk.set_defaults(fn=cmd_rerank)
    args = ap.parse_args()
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
