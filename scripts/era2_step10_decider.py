#!/usr/bin/env python3
"""EXP-2026-11-024 Part 2: the decision model's second opinion on the ladder's candidates (rule L10).

For every question of a run set whose ladder status is ``candidates``, one decision model is shown
the candidates and "none of these" in two option orders, and the two answers are averaged (G5). Its
pick reorders the candidates; the status never changes. Reported: how often the gold entity is
first in the list with and without the reordering.

  uv run python scripts/era2_step10_decider.py --out <run dir> --set measured --model d3
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import era2_fastpath_inventory as inv  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--set", default="measured")
    ap.add_argument("--model", choices=("d3", "pplx"), default="d3")
    ap.add_argument("--name", default=None)
    args = ap.parse_args()

    from utils.agent import fast_path
    from utils.decision import clients
    from utils.decision.items import NONE, Item
    from utils.planner.cards import load_source_cards
    from utils.specialists.resolve import ladder as L
    from utils.specialists.schema import namesearch as ns

    out = REPO / args.out
    rows = json.loads((out / args.set / "variants.json").read_text())
    gold = json.loads((out / args.set / "gold_slots.json").read_text())
    cards = {k: v for k, v in load_source_cards().items() if k in ("attack", "capec")}
    client = clients.D3() if args.model == "d3" else clients.Pplx()
    by: dict[str, Counter] = defaultdict(Counter)
    detail = []
    for r in rows:
        g = gold[inv._key(r)]
        if g["negative"] or not g["anchors"]:
            continue
        gr = fast_path.grounding_of(r["question"], cards)
        if gr["status"] != L.CANDIDATES:
            continue
        cands = gr["matches"]
        anchors = set(g["anchors"])
        ids = [m["id"] for m in cands]
        options = {m["id"]: f"{m['name']} ({m['label']}): {ns.description_of(m['graph'], m['id'])}"[:300] for m in cands}
        options[NONE] = "none of these"
        item = Item(id=r["case_id"], decision="grounding", group=g.get("base_id") or r["case_id"], stratum=r["tier"],
                    context="", question=r["question"], prompt="Which entry is this question about?",
                    options=options, gold="")
        probs: Counter = Counter()
        ms = 0.0
        for order in item.orders():
            d = client(item, order)
            ms += d.ms
            for k, v in d.probs.items():
                probs[k] += v / 2
        pick = max(probs, key=probs.get)
        after = L.reorder(L.Grounding(L.CANDIDATES, "question", tuple(
            L.Match(m["graph"], m["id"], m["label"], m["name"], "ranked") for m in cands)), [pick] if pick != NONE else [])
        c = by[r["tier"]]
        c["n"] += 1
        c["gold_in_list"] += bool(anchors & {i.upper() for i in ids})
        c["top1_before"] += ids[0].upper() in anchors
        c["top1_after"] += after.matches[0].entity_id.upper() in anchors
        c["picked_none"] += pick == NONE
        c["ms"] += int(ms)
        detail.append({"case_id": r["case_id"], "tier": r["tier"], "before": ids[0], "pick": pick,
                       "gold": sorted(anchors), "p_pick": round(probs[pick], 4)})
    res = {"model": args.model, "set": args.set, "tiers": {t: dict(c) for t, c in sorted(by.items())}}
    for t, c in sorted(by.items()):
        print(f"{t:12s} n={c['n']:3d} gold_in_list={c['gold_in_list']:3d} top1_before={c['top1_before']:3d} "
              f"top1_after={c['top1_after']:3d} none={c['picked_none']:3d} mean_ms={c['ms'] // max(c['n'], 1)}")
    (out / (args.name or f"decider_{args.model}_{args.set}.json")).write_text(
        json.dumps({**res, "detail": detail}, indent=1, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
