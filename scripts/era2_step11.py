#!/usr/bin/env python3
"""Era 2 Step 11, Phase A: replay the dev bank's authored plans through the catalog's tools.

No model is called. Each dev question carries its authored plan (``spec``: an anchor and typed
steps in the bank's own predicate names). ``replay`` translates that plan into catalog tool
calls, runs them through the run driver (:mod:`utils.agent.runner`) with a scripted model, and
records the sets the run ends with. This is the most the tools, the driver and (later) the loop
can reach, so every question it misses is labelled with the reason.

  uv run python scripts/era2_step11.py replay --out <run dir> [--anchor resolve|id] [--lookups today|ladder]
  uv run python scripts/era2_step11.py score  --out <run dir>

The translation is fixed per predicate (``PREDICATES``), never per question, and reads no gold.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Iterator

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

DEV = REPO / "docs" / "evaluation" / "composition" / "bank" / "bank-dev.json"
AUTHORED = (REPO / "docs" / "evaluation" / "experiments" / "harness-attribution-qwen-walkfix-2026-11-16"
            / "generic_composed" / "answers")

#: The bank's predicate -> (the card's relation, flipped?). ``flipped`` means the card stores the
#: edge the other way round from the bank's reading (child ``subtechnique-of`` parent is stored as
#: parent ``HAS_SUBTECHNIQUE`` child). A predicate that is not here keeps its name, unflipped.
PREDICATES: dict[str, dict[str, tuple[str, bool]]] = {
    "attack": {
        "uses": ("USES", False), "mitigates": ("MITIGATES", False), "attributed-to": ("ATTRIBUTED_TO", False),
        "detects": ("DETECTS", False), "subtechnique-of": ("HAS_SUBTECHNIQUE", True),
        "kill_chain_phase": ("HAS_TECHNIQUE", True), "tactic_refs": ("HAS_TACTIC", False),
        "x_mitre_analytic_refs": ("HAS_ANALYTIC", False), "log_source": ("MONITORS", False),
    },
    "capec": {},
}
#: A bank predicate that the store splits by the labels at its ends.
SPLIT = {"capec": {"HAS_MEMBER": (("MEMBER_OF", True), ("IN_VIEW", True))}}
#: The bank's label -> the store's labels.
LABELS = {
    "attack": {"Technique": ("Technique", "SubTechnique")},
    "capec": {"CapecMitigation": ("Mitigation",), "Technique": ("TaxonomyEntry",)},
}
_TAXONOMY = re.compile(r"^MAPS_TO\[(.+)\]$")


def norm(i: Any) -> str:
    """One spelling for an id, so a store's spelling and a person's compare equal.

    Upper case; an ATT&CK taxonomy entry as the ATT&CK id it denotes; the second store's
    ``<graph>:<kind>:<n>`` as ``<GRAPH>-<n>``; any other taxonomy entry without its storage prefix;
    then every run of punctuation as one space (``CWE:204`` and ``CWE-204`` are one id).
    """
    s = str(i).strip().upper()
    m = re.match(r"^CAPEC:TAXONOMY:ATTACK:(\d+(?:\.\d+)?)$", s)
    if m:
        s = f"T{m.group(1)}"
    m = re.match(r"^CAPEC:(ATTACK-PATTERN|CATEGORY|VIEW):(\d+)$", s)
    if m:
        s = f"CAPEC-{m.group(2)}"
    s = re.sub(r"^CAPEC:TAXONOMY:", "", s)
    return re.sub(r"[^A-Z0-9.]+", " ", s).strip()


def load_dev() -> list[dict[str, Any]]:
    return json.loads(DEV.read_text())["questions"]


def sources_of(q: dict[str, Any]) -> list[str]:
    return list(q.get("sources") or [q["task"]["source"]])


def anchor_of(q: dict[str, Any]) -> str:
    seeds = (q.get("task") or {}).get("seed_ids") or q["assertions"].get("must_include_ids") or []
    return str(seeds[0]) if seeds else ""


# --------------------------------------------------------------------------- #
# Translation: one bank step -> one or more catalog expands
# --------------------------------------------------------------------------- #


def store_labels(dataset: str, label: str) -> tuple[str, ...]:
    base = label.split(":", 1)[0]
    return LABELS.get(dataset, {}).get(base, (base,))


def translate(catalog: Any, dataset: str, cur_labels: tuple[str, ...], step: dict[str, Any]) -> dict[str, Any]:
    """The expands a bank step needs: ``{"expands": [(relation, direction, to_label)], "needs": [...]}``."""
    pred, needs, taxonomy = step["predicate"], [], None
    m = _TAXONOMY.match(pred)
    if m:
        # Walked forward the step ends at that taxonomy's entries (a filter on the entries reached);
        # walked back it starts from one, and ends at the step's own label.
        pred = "MAPS_TO"
        taxonomy = None if step["reverse"] else m.group(1)
    cands = SPLIT.get(dataset, {}).get(pred) or (PREDICATES.get(dataset, {}).get(pred, (pred, False)),)
    targets = store_labels(dataset, "TaxonomyEntry" if taxonomy else step["label"])
    out: list[tuple[str, str, str]] = []
    for rel, flipped in cands:
        direction = "out" if bool(step["reverse"]) == flipped else "in"
        for cur in cur_labels:
            for o in catalog.options(cur, rel) if cur in catalog.model.labels else ():
                if o.direction == direction and o.target in targets and (rel, direction, o.target) not in out:
                    out.append((rel, direction, o.target))
    return {"expands": out, "needs": needs, "taxonomy": taxonomy}


# --------------------------------------------------------------------------- #
# The scripted model: a plan written as a generator of tool-call turns
# --------------------------------------------------------------------------- #


class PlanModel:
    """Replies with the next turn of a plan. ``plan`` yields a list of ``(tool, args)`` and is sent
    the list of their results. Deterministic: the same log gives the same replies."""

    served_model = "replay/0"

    def __init__(self, plan: Callable[[], Iterator[list[tuple[str, dict[str, Any]]]]]) -> None:
        self._plan = plan

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        from utils.llm.client import RawCompletion
        from utils.llm.toolcalls import finalize

        # Re-run the plan from the start against the log's results, so a resumed run replies the same.
        results = [json.loads(m["content"]) if m["content"].startswith("{") else {"error": m["content"]}
                   for m in messages if m["role"] == "tool"]
        turns = [len(m.get("tool_calls") or []) for m in messages if m["role"] == "assistant"]
        gen = self._plan()
        calls = next(gen)
        pos = 0
        for n in turns:
            try:
                calls = gen.send(results[pos:pos + n])
            except StopIteration:
                calls = []
            pos += n
        turn = len(turns)
        if not calls:
            raw = RawCompletion(content="nothing more to do", finish_reason="stop")
        else:
            raw = RawCompletion(finish_reason="tool_calls", tool_calls=[
                {"id": f"c{turn}_{i}", "name": n, "arguments": json.dumps(a)} for i, (n, a) in enumerate(calls)])
        raw.usage = {"prompt_tokens": 0, "completion_tokens": 0}
        return finalize(raw, "scripted", {t["function"]["name"] for t in tools})


def plan_for(q: dict[str, Any], catalog: Any, dataset: str, anchor_mode: str, notes: dict[str, Any],
             bridged: str | None = None):
    """The plan generator for one single-graph question."""
    spec, anchor = q["spec"], anchor_of(q)

    def plan() -> Iterator[list[tuple[str, dict[str, Any]]]]:
        notes.update({"needs": [], "turns": 0, "refusals": [], "anchor": None, "joined": bool(bridged)})
        labels: tuple[str, ...] = store_labels(dataset, spec["anchor_label"])
        if anchor_mode == "resolve":
            # A joined question arrives as the join key's value at this graph's endpoint (label and
            # property from the declared join key): the orchestrator's part, done here by the script.
            call = {"text": bridged["value"], "label": bridged["label"]} if bridged else {"text": anchor}
            (res,) = yield [("resolve_entity", call)]
            notes["anchor"] = {"status": res.get("status") or res.get("code"), "ids": res.get("ids"),
                               "kind": res.get("kind"), "match": res.get("match")}
            if not res.get("handle"):
                notes["stopped"] = "anchor_not_resolved"
                return
            cur: Any = res["handle"]
            labels = (res["kind"],)
        else:
            cur = [bridged["id"] if bridged else anchor]
            notes["anchor"] = {"status": "given", "ids": [anchor]}
        cited: list[str] = [cur] if isinstance(cur, str) else []
        if not spec["steps"]:
            # A property read: the value is on the entity, read with describe.
            ids = notes["anchor"].get("ids") or [anchor]
            (res,) = yield [("describe", {"target": ids[0]})]
            prop = spec["shapes"][0].split(".", 1)[1]
            v = (res.get("properties") or {}).get(prop)
            notes["values"] = None if v is None else [str(x) for x in (v if isinstance(v, list) else [v])]
            notes["describe"] = {k: res.get(k) for k in ("ok", "kind", "code")}
        for step in spec["steps"]:
            tr = translate(catalog, dataset, labels, step)
            notes["needs"] += tr["needs"]
            if not tr["expands"]:
                notes["stopped"] = f"no_option:{'|'.join(labels)} -[{step['predicate']}{'~' if step['reverse'] else ''}]-> {step['label']}"
                break
            results = yield [("expand", {"from": cur, "relation": r, "direction": d, "to_label": t})
                             for r, d, t in tr["expands"]]
            got = [r["handle"] for r in results if r.get("handle")]
            notes["refusals"] += [{"code": r.get("code"), "detail": r.get("detail")} for r in results
                                  if not r.get("handle")]
            if not got:
                notes["stopped"] = "empty"
                break
            cur = got[0]
            for other in got[1:]:
                (res,) = yield [("set_op", {"op": "union", "a": cur, "b": other})]
                cur = res["handle"]
            labels = tuple(sorted({t for _, _, t in tr["expands"]}))
            if tr["taxonomy"]:
                (res,) = yield [("filter", {"set": cur, "property": "taxonomy_name", "op": "=",
                                            "value": tr["taxonomy"]})]
                if not res.get("handle"):
                    notes["refusals"].append({"code": res.get("code"), "detail": res.get("detail")})
                    notes["stopped"] = "empty"
                    break
                cur = res["handle"]
            cited.append(cur)
        else:
            for f in spec.get("filters") or []:
                p = catalog.label_properties(store_labels(dataset, f["label"])[0]).get(f["property"])
                op = "contains" if p is not None and p.vtype == "list" else "="
                (res,) = yield [("filter", {"set": cur, "property": f["property"], "op": op, "value": f["value"]})]
                if not res.get("handle"):
                    notes["refusals"].append({"code": res.get("code"), "detail": res.get("detail")})
                    notes["stopped"] = "filter_empty"
                    cited.append(None)
                    break
                cur = res["handle"]
                cited.append(cur)
        notes["final"] = cited[-1] if cited else None
        notes["cited"] = [h for h in cited if h]
        answer = "; ".join(notes["values"]) if notes.get("values") else "replay"
        yield [("finish", {"answer": answer, "handles": notes["cited"]})]

    return plan


# --------------------------------------------------------------------------- #
# replay
# --------------------------------------------------------------------------- #


def clients() -> dict[str, Any]:
    from gremlin_python.driver import client as gc
    from gremlin_python.driver.serializer import GraphSONSerializersV3d0
    from neo4j import GraphDatabase

    drv = GraphDatabase.driver(os.environ["NEO4J_URI"], auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
                               notifications_min_severity="OFF")
    cli = gc.Client(os.environ["GREMLIN_URI"], "g", message_serializer=GraphSONSerializersV3d0())
    if cli.submit("g.V().limit(1).count()").all().result(timeout=20)[0] == 0:
        raise SystemExit("the Gremlin store is empty: reload it before a replay")
    return {"attack": drv, "capec": cli}


def replay_one(q: dict[str, Any], catalogs: dict[str, Any], cl: dict[str, Any], tmp: Path,
               anchor_mode: str, driver: str = "runner") -> dict[str, Any]:
    from utils.agent.contracts import AgentRequest, Budget
    from utils.agent.handles import HandleStore
    from utils.agent.log import RunLog
    from utils.agent.runner import drive, start
    from utils.agent.tools import build_toolbox, backend_for

    srcs = sources_of(q)
    row: dict[str, Any] = {"case_id": q["id"], "d_tier": q["d_tier"], "sources": srcs, "anchor_id": anchor_of(q)}
    bridged = None
    if len(srcs) != 1:
        # The one cross-graph shape in the bank: an ATT&CK technique, then the attack patterns that map
        # to it. The second graph holds the technique as a taxonomy entry, so the whole plan runs there
        # once the anchor is bridged. No tool does that bridging today: it is recorded as a need.
        first = (q["spec"]["steps"] or [{}])[0]
        if not (first.get("predicate") == "MAPS_TO[ATTACK]" and first.get("reverse") and "capec" in srcs):
            row.update({"status": "not_run", "stopped": "cross_graph", "needs": ["cross_graph"], "ids": []})
            return row
        from utils.planner.join_keys import get_join_key

        end = get_join_key("attack-technique-id").endpoint_for("capec")
        m = re.match(r"^T(\d+(?:\.\d+)?)$", row["anchor_id"].upper())
        if not m:
            row.update({"status": "not_run", "stopped": "cross_graph", "needs": ["cross_graph"], "ids": []})
            return row
        bridged = {"value": m.group(1), "label": end.labels[0], "id": f"capec:taxonomy:ATTACK:{m.group(1)}"}
        srcs = ["capec"]
    ds = srcs[0]
    cat = catalogs[ds]
    safe = re.sub(r"[^A-Za-z0-9]+", "_", q["id"])
    notes: dict[str, Any] = {}
    with RunLog(tmp / f"{safe}.sqlite") as log:
        rid = start(log, AgentRequest(question=q["question"], graph=ds, budget=Budget(steps=12, seconds=300)))
        store = HandleStore(tmp / f"{safe}.handles.db", rid)
        box, tools = build_toolbox(cat, backend_for(cat, cl[ds]), store)
        model = PlanModel(plan_for(q, cat, ds, anchor_mode, notes, bridged))
        if driver == "loop":
            from utils.agent import loop as agent_loop

            env = agent_loop.drive(log, rid, model, agent_loop.Session(box=box, handles=store))
        else:
            env = drive(log, rid, model, box)
        events = log.events(rid)
        ids: set[str] = set()
        totals: dict[str, int] = {}
        for h in notes.get("cited") or []:
            rec = store.get(h)
            ids |= {norm(i) for i in rec.ids}
            totals[h] = len(rec.ids)
        final = {norm(i) for i in store.get(notes["final"]).ids} if notes.get("final") else set()
        if anchor_mode == "id":
            ids.add(norm(row["anchor_id"]))
        env_ids = {norm(i) for s in (env.answer.sets if env.answer else []) for i in s.ids}
        row.update({
            "status": env.status, "reason": env.reason, "stopped": notes.get("stopped"),
            "needs": sorted(set(notes.get("needs") or [])), "anchor": notes.get("anchor"),
            "refusals": notes.get("refusals") or [], "describe": notes.get("describe"),
            "values": notes.get("values"), "joined": bool(notes.get("joined")),
            "answer_text": env.answer.text if env.answer else None,
            "ids": sorted(ids), "final_ids": sorted(final), "n_steps": len(q["spec"]["steps"]),
            "steps_done": len(q["spec"]["steps"]) if "stopped" not in notes else None,
            "envelope_ids": len(env_ids), "set_totals": totals,
            "model_calls": sum(1 for e in events if e.type == "model_call"),
            "tool_calls": [{"name": e.payload["name"], "arguments": e.payload["arguments"]}
                           for e in events if e.type == "tool_call"],
        })
        store.close()
    return row


def cmd_replay(args: argparse.Namespace) -> int:
    from utils.agent.catalog import catalog_for
    from utils.config import load_env
    from utils.planner.cards import load_source_cards

    load_env()
    if args.lookups == "ladder":
        os.environ["ARIADNE_GROUND_LADDER"] = "1"
    else:
        os.environ.pop("ARIADNE_GROUND_LADDER", None)
    views = load_source_cards(REPO / "data")
    catalogs = {k: catalog_for(v) for k, v in views.items()}
    cl = clients()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory() as td:
        for q in load_dev():
            rows.append(replay_one(q, catalogs, cl, Path(td), args.anchor, args.driver))
    name = args.name or f"replay_{args.anchor}_{args.lookups}"
    (out / f"{name}.json").write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    print(f"wrote {out / (name + '.json')}: {len(rows)} questions, "
          f"{collections.Counter(r['status'] for r in rows).most_common()}")
    cl["capec"].close()
    cl["attack"].close()
    return 0


# --------------------------------------------------------------------------- #
# score
# --------------------------------------------------------------------------- #


def authored_ids() -> dict[str, dict[str, Any]]:
    import era2_catalog_score as cs

    out = {}
    for cid, a in cs.load_dev(AUTHORED).items():
        cov = ((a.get("deterministic_scores") or {}).get("coverage") or {}).get("coverage")
        out[cid] = {"ids": {norm(i) for i in cs.dev_ids(a)}, "coverage": cov}
    return out


def gold_of(q: dict[str, Any]) -> set[str]:
    a = q["assertions"]
    return {norm(v) for k in ("must_include_ids", "must_include_related") for v in a.get(k) or []}


def score_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    dev = {q["id"]: q for q in load_dev()}
    auth = authored_ids()
    per: list[dict[str, Any]] = []
    for r in rows:
        q = dev[r["case_id"]]
        gold, anchor = gold_of(q), norm(r["anchor_id"])
        property_read = not q["spec"]["steps"]
        ids = set(r.get("ids") or []) | {norm(v) for v in r.get("values") or []}
        a = auth.get(r["case_id"], {"ids": set(), "coverage": None})
        # A property read's gold values are text, not ids: only its anchor can be covered by ids.
        cov = len(gold & ids) / len(gold) if gold else None
        same = (ids - {anchor}) == (a["ids"] - {anchor})
        eg = q["ex_gold"]
        expected = {norm(v) for v in eg.get("expected") or []}
        done_all = r.get("steps_done") == r.get("n_steps")
        final = set(r.get("final_ids") or []) if done_all and r.get("n_steps") else set()
        if r.get("stopped") == "filter_empty":
            final = set()
        if property_read:
            # A property read answers with values, not ids; text compares as normalised text.
            final = {norm(v) for v in r.get("values") or []}
            exact = final == expected
        else:
            exact = None if eg["kind"] != "set" else (final == expected)
        label = "exact" if exact else "same_as_authored" if same else (
            "cross_graph" if "cross_graph" in r["needs"] else
            "property_read" if property_read else
            "anchor_not_resolved" if r.get("stopped") == "anchor_not_resolved" else
            "wrong_anchor" if r.get("anchor") and r["anchor"].get("ids") and norm(r["anchor"]["ids"][0]) != anchor else
            "needs_filter" if any(n.startswith("filter") for n in r["needs"]) else
            "no_option" if str(r.get("stopped") or "").startswith("no_option") else
            "differs")
        per.append({"case_id": r["case_id"], "d_tier": r["d_tier"], "label": label, "coverage": cov,
                    "authored_coverage": a["coverage"], "same_as_authored": same, "exact_gold": exact,
                    "gold_missing": sorted(expected - final)[:6] if exact is False else [],
                    "gold_extra": sorted(final - expected)[:6] if exact is False else [], "needs": r["needs"],
                    "stopped": r.get("stopped"), "n_ids": len(ids), "n_authored": len(a["ids"]),
                    "missing": sorted((a["ids"] - ids) - {anchor})[:8], "extra": sorted((ids - a["ids"]) - {anchor})[:8],
                    "status": r["status"], "model_calls": r.get("model_calls", 0)})
    scored = [p for p in per if p["coverage"] is not None]
    both = [p for p in per if p["coverage"] is not None and p["authored_coverage"] is not None]
    summary = {
        "n": len(per),
        "gold_coverage": round(sum(p["coverage"] for p in scored) / len(scored), 4) if scored else None,
        "gold_coverage_n": len(scored),
        "authored_coverage_same_questions": round(sum(p["authored_coverage"] for p in both) / len(both), 4) if both else None,
        "same_as_authored": sum(p["same_as_authored"] for p in per),
        "exact_gold": sum(1 for p in per if p["exact_gold"]),
        "exact_gold_n": sum(1 for p in per if p["exact_gold"] is not None),
        "labels": dict(collections.Counter(p["label"] for p in per).most_common()),
        "status": dict(collections.Counter(p["status"] for p in per).most_common()),
        "by_tier": {t: {"n": sum(1 for p in per if p["d_tier"] == t),
                        "same": sum(p["same_as_authored"] for p in per if p["d_tier"] == t),
                        "coverage": round(sum(p["coverage"] for p in scored if p["d_tier"] == t)
                                          / max(1, sum(1 for p in scored if p["d_tier"] == t)), 4)}
                    for t in sorted({p["d_tier"] for p in per})},
        "model_calls_to_a_served_model": 0,
    }
    return {"summary": summary, "per_question": per}


def cmd_score(args: argparse.Namespace) -> int:
    out = Path(args.out)
    result = {}
    for p in sorted(out.glob("replay_*.json")):
        if p.name.endswith(".scored.json"):
            continue
        s = score_rows(json.loads(p.read_text()))
        (out / (p.stem + ".scored.json")).write_text(json.dumps(s, indent=1, sort_keys=True) + "\n")
        result[p.stem] = s["summary"]
        print(p.stem, json.dumps(s["summary"]))
    (out / "replay_summary.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay")
    r.add_argument("--out", required=True)
    r.add_argument("--anchor", choices=("resolve", "id"), default="resolve")
    r.add_argument("--lookups", choices=("today", "ladder"), default="today")
    r.add_argument("--driver", choices=("runner", "loop"), default="runner", help="the Step 3 driver, or the Step 11 loop")
    r.add_argument("--name", default=None)
    r.set_defaults(fn=cmd_replay)
    s = sub.add_parser("score")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_score)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
