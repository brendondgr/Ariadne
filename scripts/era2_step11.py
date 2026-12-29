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
import threading
import time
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


def read_result(text: str) -> dict[str, Any]:
    """A tool result as the model was sent it: plain JSON, or our own fields and one block (rule U1)."""
    if not text.startswith("{"):
        return {"error": text}
    head, _, block = text.partition("\n")
    return {**json.loads(head), **(json.loads(block.split("\n")[1]) if block else {})}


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
        results = [read_result(m["content"]) for m in messages if m["role"] == "tool"]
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


def _fault_expands(catalog: Any, labels: tuple[str, ...], expands: list[tuple[str, str, Any]], kind: str,
                   notes: dict[str, Any]) -> list[tuple[str, str, Any]]:
    """The last step's expands with one planted fault (Phase D): a reversed direction, or a sibling
    relation of the same starting kind (one that reaches the same kind when there is one)."""
    if kind == "reversed_direction":
        return [(r, "in" if d == "out" else "out", None) for r, d, _ in expands]
    used = {r for r, _, _ in expands}
    targets = {t for _, _, t in expands}
    options = sorted(((o.target not in targets, o.relation, o.direction, o.target)
                      for lab in labels for o in catalog.options(lab) if o.relation not in used))
    if not options:
        return []
    other_kind, r, d, t = options[0]
    notes["fault_same_kind"] = not other_kind
    return [(r, d, t)]


def plan_for(q: dict[str, Any], catalog: Any, dataset: str, anchor_mode: str, notes: dict[str, Any],
             bridged: str | None = None, fault: dict[str, Any] | None = None, state_values: bool = False):
    """The plan generator for one single-graph question. ``fault`` plants one fault (Phase D)."""
    spec, anchor = q["spec"], anchor_of(q)
    ft = fault or {}

    def plan() -> Iterator[list[tuple[str, dict[str, Any]]]]:
        notes.update({"needs": [], "turns": 0, "refusals": [], "anchor": None, "joined": bool(bridged)})
        labels: tuple[str, ...] = store_labels(dataset, spec["anchor_label"])
        if anchor_mode == "resolve":
            # A joined question arrives as the join key's value at this graph's endpoint (label and
            # property from the declared join key): the orchestrator's part, done here by the script.
            call = {"text": bridged["value"], "label": bridged["label"]} if bridged else \
                {"text": ft.get("anchor") or anchor}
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
            notes["stated"] = [] if v is None else [{"id": ids[0], "property": prop, "value": v}]
        for si, step in enumerate(spec["steps"]):
            tr = translate(catalog, dataset, labels, step)
            notes["needs"] += tr["needs"]
            if ft.get("kind") in ("sibling_relation", "reversed_direction") and si == len(spec["steps"]) - 1 \
                    and tr["expands"]:
                tr = {**tr, "expands": _fault_expands(catalog, labels, tr["expands"], ft["kind"], notes),
                      "taxonomy": None}
                if not tr["expands"]:
                    notes["stopped"] = "no_fault_possible"
                    break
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
            labels = tuple(sorted({t for _, _, t in tr["expands"] if t}))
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
        handles = list(notes["cited"])
        stopped = str(notes.get("stopped") or "")
        if state_values and not ft and stopped.startswith("no_option:"):
            # the card has no such link: the honest exit, not an answer that is the entity alone
            yield [("not_expressible", {"part": stopped.split(":", 1)[1], "needs": "a link the card does not have"})]
            return
        if state_values and not ft and stopped in ("empty", "filter_empty"):
            yield [("finish", {"answer": "The graph holds nothing for this.", "handles": []})]
            return
        if ft:
            if notes.get("stopped"):
                return                       # the tools stopped the faulty plan: there is no answer to check
            if ft["kind"] == "missing_handle":
                handles.append("set:999")
            elif ft["kind"] == "claim_outside":
                answer = f"The answer includes {ft['foreign']}."
            elif ft["kind"] == "wrong_kind":
                handles = handles[:1]
            elif ft["kind"] == "empty_set":
                (res,) = yield [("plant_empty", {})]
                handles = [res["handle"]]
        yield [("finish", {"answer": answer, "handles": handles,
                           **({"values": notes["stated"]} if state_values and notes.get("stated") else {})})]

    return plan


def plan_cross(q: dict[str, Any], catalogs: dict[str, Any], notes: dict[str, Any]):
    """The plan for a question that starts in one graph and ends in the other, with the loop's own
    ``join`` (Step 11, rule R6): every call names its graph, and the set crosses by the declared key."""
    spec, anchor = q["spec"], anchor_of(q)
    first = spec["steps"][0]
    start = "attack" if first["reverse"] else "capec"         # the graph that holds the anchor
    other = "capec" if start == "attack" else "attack"

    def plan() -> Iterator[list[tuple[str, dict[str, Any]]]]:
        notes.update({"needs": [], "refusals": [], "anchor": None, "joined": True})

        def stop(why: str, res: dict[str, Any] | None = None) -> None:
            notes["stopped"] = why
            if res is not None:
                notes["refusals"].append({"code": res.get("code"), "detail": res.get("detail")})

        (res,) = yield [("resolve_entity", {"graph": start, "text": anchor})]
        notes["anchor"] = {"status": res.get("status") or res.get("code"), "ids": res.get("ids"),
                           "kind": res.get("kind"), "match": res.get("match")}
        if not res.get("handle"):
            return stop("anchor_not_resolved", res)
        cur = res["handle"]
        cited = [cur]
        if start == "capec":
            # to the taxonomy entries, then across: the declared key keeps only the ATT&CK ones
            (res,) = yield [("expand", {"graph": "capec", "from": cur, "relation": "MAPS_TO", "direction": "out",
                                        "to_label": "TaxonomyEntry"})]
            if not res.get("handle"):
                stop("empty", res)
            else:
                (res,) = yield [("join", {"set": res["handle"], "to_graph": "attack"})]
                if not res.get("handle"):
                    stop("empty", res)
        else:
            (res,) = yield [("join", {"set": cur, "to_graph": "capec"})]
            if not res.get("handle"):
                stop("empty", res)
            else:
                (res,) = yield [("expand", {"graph": "capec", "from": res["handle"], "relation": "MAPS_TO",
                                            "direction": "in", "to_label": "AttackPattern"})]
                if not res.get("handle"):
                    stop("empty", res)
        if "stopped" not in notes:
            cur = res["handle"]
            cited.append(cur)
            labels: tuple[str, ...] = store_labels(other, first["label"])
            for step in spec["steps"][1:]:
                tr = translate(catalogs[other], other, labels, step)
                notes["needs"] += tr["needs"]
                if not tr["expands"]:
                    stop(f"no_option:{'|'.join(labels)} -[{step['predicate']}{'~' if step['reverse'] else ''}]-> {step['label']}")
                    break
                results = yield [("expand", {"graph": other, "from": cur, "relation": r, "direction": d,
                                             "to_label": t}) for r, d, t in tr["expands"]]
                got = [r["handle"] for r in results if r.get("handle")]
                notes["refusals"] += [{"code": r.get("code"), "detail": r.get("detail")} for r in results
                                      if not r.get("handle")]
                if not got:
                    stop("empty")
                    break
                cur = got[0]
                for extra in got[1:]:
                    (res,) = yield [("set_op", {"graph": other, "op": "union", "a": cur, "b": extra})]
                    cur = res["handle"]
                labels = tuple(sorted({t for _, _, t in tr["expands"] if t}))
                if tr["taxonomy"]:
                    (res,) = yield [("filter", {"graph": other, "set": cur, "property": "taxonomy_name", "op": "=",
                                                "value": tr["taxonomy"]})]
                    if not res.get("handle"):
                        stop("empty", res)
                        break
                    cur = res["handle"]
                cited.append(cur)
        notes["cited"] = cited
        notes["final"] = cited[-1]
        stopped = str(notes.get("stopped") or "")
        if stopped.startswith("no_option:"):
            yield [("not_expressible", {"part": stopped.split(":", 1)[1], "needs": "a link the card does not have"})]
        elif stopped:
            yield [("finish", {"answer": "The graphs hold nothing for this.", "handles": []})]
        else:
            yield [("finish", {"answer": "replay", "handles": cited})]

    return plan


def replay_cross(q: dict[str, Any], catalogs: dict[str, Any], cl: dict[str, Any], tmp: Path) -> dict[str, Any]:
    """One two-graph question through the loop's own session over both graphs."""
    from utils.agent import loop as agent_loop
    from utils.agent.agent import open_graphs_session
    from utils.agent.contracts import AgentRequest, Budget
    from utils.agent.log import RunLog
    from utils.agent.tools import backend_for

    srcs = sources_of(q)
    row: dict[str, Any] = {"case_id": q["id"], "d_tier": q["d_tier"], "sources": srcs, "anchor_id": anchor_of(q)}
    safe = re.sub(r"[^A-Za-z0-9]+", "_", q["id"]) + "_cross"
    path = tmp / f"{safe}.sqlite"
    notes: dict[str, Any] = {}
    with RunLog(path) as log:
        rid = agent_loop.start(log, AgentRequest(question=q["question"], graph=list(srcs),
                                                 budget=Budget(steps=14, seconds=300)))
        session, _, close = open_graphs_session({g: catalogs[g] for g in srcs},
                                                {g: backend_for(catalogs[g], cl[g]) for g in srcs}, path, rid)
        try:
            env = agent_loop.drive(log, rid, PlanModel(plan_cross(q, catalogs, notes)), session)
            events = log.events(rid)
            ids: set[str] = set()
            for h in notes.get("cited") or []:
                ids |= {norm(i) for i in session.handles.get(h).ids}
            final = {norm(i) for i in session.handles.get(notes["final"]).ids} if notes.get("final") and \
                "stopped" not in notes else set()
        finally:
            close()
    row.update({
        "status": env.status, "reason": env.reason, "stopped": notes.get("stopped"),
        "needs": sorted(set(notes.get("needs") or [])), "anchor": notes.get("anchor"),
        "refusals": notes.get("refusals") or [], "describe": None, "values": None, "joined": True,
        "answer_text": env.answer.text if env.answer else None, "ids": sorted(ids), "final_ids": sorted(final),
        "n_steps": len(q["spec"]["steps"]), "steps_done": len(q["spec"]["steps"]) if "stopped" not in notes else None,
        "envelope_ids": len({i for s in (env.answer.sets if env.answer else []) for i in s.ids}), "set_totals": {},
        "model_calls": sum(1 for e in events if e.type == "model_call"),
        "verdicts": [{k: e.payload.get(k) for k in ("ok", "rule", "detail", "status")}
                     for e in events if e.type == "validator"],
        "fault": None, "fault_same_kind": None,
        "text_member_ids": [l[2:].split(" ", 1)[0] for l in (env.answer.text if env.answer else "").splitlines()
                            if l.startswith("- ")],
        "envelope_set_ids": [i for s in (env.answer.sets if env.answer else []) for i in s.ids],
        "values_carried": [],
        "tool_calls": [{"name": e.payload["name"], "arguments": e.payload["arguments"]}
                       for e in events if e.type == "tool_call"],
    })
    return row


# --------------------------------------------------------------------------- #
# replay
# --------------------------------------------------------------------------- #


def clients(pool: int = 4) -> dict[str, Any]:
    from gremlin_python.driver import client as gc
    from gremlin_python.driver.serializer import GraphSONSerializersV3d0
    from neo4j import GraphDatabase

    drv = GraphDatabase.driver(os.environ["NEO4J_URI"], auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
                               notifications_min_severity="OFF")
    cli = gc.Client(os.environ["GREMLIN_URI"], "g", message_serializer=GraphSONSerializersV3d0(), pool_size=pool,
                    max_workers=pool)
    if cli.submit("g.V().limit(1).count()").all().result(timeout=20)[0] == 0:
        raise SystemExit("the Gremlin store is empty: reload it before a replay")
    return {"attack": drv, "capec": cli}


def replay_one(q: dict[str, Any], catalogs: dict[str, Any], cl: dict[str, Any], tmp: Path,
               anchor_mode: str, driver: str = "runner", fault: dict[str, Any] | None = None) -> dict[str, Any]:
    from utils.agent.contracts import AgentRequest, Budget
    from utils.agent.handles import HandleStore
    from utils.agent.log import RunLog
    from utils.agent.runner import drive, start
    from utils.agent.tools import build_toolbox, backend_for

    srcs = sources_of(q)
    if driver == "agent" and len(srcs) != 1 and fault is None:
        return replay_cross(q, catalogs, cl, tmp)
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
    safe = re.sub(r"[^A-Za-z0-9]+", "_", q["id"]) + ("_" + fault["kind"] if fault else "")
    notes: dict[str, Any] = {}
    with RunLog(tmp / f"{safe}.sqlite") as log:
        rid = start(log, AgentRequest(question=q["question"], graph=ds, budget=Budget(steps=12, seconds=300)))
        store = HandleStore(tmp / f"{safe}.handles.db", rid)
        box, tools = build_toolbox(cat, backend_for(cat, cl[ds]), store)
        model = PlanModel(plan_for(q, cat, ds, anchor_mode, notes, bridged, fault,
                                   state_values=driver in ("agent", "validated")))
        if driver == "validated":
            from utils.agent import loop as agent_loop
            from utils.agent.validator import Validator

            # a set nothing explains: no tool makes one, so the fault run plants it
            box.add({"type": "function", "function": {"name": "plant_empty", "parameters": {"type": "object"}}},
                    lambda: {"ok": True, "handle": store.put("Planted", [], origin={"tool": "plant_empty"}).handle})
            check = Validator.for_tools(tools)
            env = agent_loop.drive(log, rid, model, agent_loop.Session(box=box, handles=store, check=check,
                                                                       stop_rule=check.stop_rule))
        elif driver == "agent":
            # the whole Step 11 run: validator, prompt hash and the complete-answer writer
            from utils.agent import loop as agent_loop
            from utils.agent.agent import open_session

            session, tools = open_session(cat, backend_for(cat, cl[ds]), store)
            env = agent_loop.drive(log, rid, model, session)
        elif driver == "loop":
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
            "verdicts": [{k: e.payload.get(k) for k in ("ok", "rule", "detail", "status")}
                         for e in events if e.type == "validator"],
            "fault": fault, "fault_same_kind": notes.get("fault_same_kind"),
            "text_member_ids": [l[2:].split(" ", 1)[0] for l in (env.answer.text if env.answer else "").splitlines()
                                if l.startswith("- ")],
            "envelope_set_ids": [i for s in (env.answer.sets if env.answer else []) for i in s.ids],
            "values_carried": [v.model_dump() for v in (env.answer.values if env.answer else [])],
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
        os.environ["ARIADNE_GROUND_LADDER"] = "0"   # the loop defaults to the ladder (D-043): today's look-up is said
    views = load_source_cards(REPO / "data")
    catalogs = {k: catalog_for(v) for k, v in views.items()}
    cl = clients()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory() as td:
        for q in load_dev():
            if args.only and not (re.search(args.only, q["id"]) or (args.only == "cross" and len(sources_of(q)) != 1)):
                continue
            rows.append(replay_one(q, catalogs, cl, Path(td), args.anchor, args.driver))
    name = args.name or f"replay_{args.anchor}_{args.lookups}"
    (out / f"{name}.json").write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    print(f"wrote {out / (name + '.json')}: {len(rows)} questions, "
          f"{collections.Counter(r['status'] for r in rows).most_common()}")
    cl["capec"].close()
    cl["attack"].close()
    return 0


# --------------------------------------------------------------------------- #
# faults (Phase D): what the validator catches, on the replay scripts
# --------------------------------------------------------------------------- #

FAULTS = ("missing_handle", "empty_set", "claim_outside", "wrong_kind", "sibling_entity", "sibling_relation",
          "reversed_direction")


def cmd_faults(args: argparse.Namespace) -> int:
    """Run every dev plan through the validated loop: as written, then with one planted fault each."""
    from utils.agent.catalog import catalog_for
    from utils.agent.validator import Validator, _Facts
    from utils.config import load_env
    from utils.planner.cards import load_source_cards

    load_env()
    os.environ["ARIADNE_GROUND_LADDER"] = "1"
    views = load_source_cards(REPO / "data")
    catalogs = {k: catalog_for(v) for k, v in views.items()}
    cl = clients()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    dev = load_dev()
    rows: dict[str, list[dict[str, Any]]] = {"correct": []}
    with tempfile.TemporaryDirectory() as td:
        dev = dev[::max(1, args.step)]
        for q in dev:
            rows["correct"].append(replay_one(q, catalogs, cl, Path(td), "resolve", "validated"))
        base = {r["case_id"]: r for r in rows["correct"]}
        for kind in FAULTS:
            rows[kind] = []
            for n, q in enumerate(dev):
                b = base[q["id"]]
                if b["status"] != "answered" or (kind != "claim_outside" and not q["spec"]["steps"]) \
                        or (kind == "sibling_entity" and b.get("joined")):
                    continue
                fault: dict[str, Any] = {"kind": kind}
                others = [o for o in dev[n + 1:] + dev[:n] if sources_of(o) == sources_of(q)
                          and anchor_of(o).upper() != anchor_of(q).upper()]
                if kind == "sibling_entity":
                    same = [o for o in others if o["spec"]["anchor_label"] == q["spec"]["anchor_label"]]
                    if not same:
                        continue
                    fault["anchor"] = anchor_of(same[0])
                if kind == "claim_outside":
                    mine = set(b["ids"]) | {norm(b["anchor_id"])}
                    far = [anchor_of(o) for o in others if norm(anchor_of(o)) not in mine]
                    if not far:
                        continue
                    fault["foreign"] = far[0]
                r = replay_one(q, catalogs, cl, Path(td), "resolve", "validated", fault)
                # does the question write a kind the validator can use? (V5's evidence)
                facts = _Facts([])
                facts.own_kinds.update((b.get("anchor") or {}).get("kind") and [b["anchor"]["kind"]] or [])
                facts.mentions.add(anchor_of(q))
                r["writes_kind"] = bool(Validator(catalogs[r["sources"][0] if len(r["sources"]) == 1 else "capec"])
                                        .asked(q["question"], facts))
                r["same_answer"] = sorted(r.get("final_ids") or []) == sorted(b.get("final_ids") or [])
                rows[kind].append(r)
    (out / "faults.json").write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")

    def outcome(r: dict[str, Any]) -> str:
        bad = [v for v in r.get("verdicts") or [] if not v["ok"]]
        if bad:
            return "refused:" + bad[0]["rule"]
        if not r.get("verdicts"):
            return "stopped_by_tools"
        return "accepted"

    summary: dict[str, Any] = {}
    for kind, rs in rows.items():
        c = collections.Counter(outcome(r) for r in rs)
        s: dict[str, Any] = {"n": len(rs), "outcomes": dict(sorted(c.items()))}
        if kind == "correct":
            s["answered"] = sum(1 for r in rs if r["status"] == "answered")
            s["status"] = dict(sorted(collections.Counter(r["status"] for r in rs).items()))
            s["refused"] = [{"case_id": r["case_id"], "verdicts": r["verdicts"]} for r in rs
                            if outcome(r).startswith("refused")]
        else:
            real = [r for r in rs if not r.get("same_answer")] if kind in ("sibling_entity", "sibling_relation",
                                                                            "reversed_direction") else rs
            s["a_real_fault"] = len(real)
            s["caught"] = sum(1 for r in real if outcome(r).startswith("refused"))
            s["stopped_by_tools"] = sum(1 for r in real if outcome(r) == "stopped_by_tools")
            s["accepted"] = sum(1 for r in real if outcome(r) == "accepted")
            wk = [r for r in real if r.get("writes_kind")]
            s["where_a_kind_is_written"] = {"n": len(wk),
                                            "caught": sum(1 for r in wk if outcome(r).startswith("refused")),
                                            "accepted": sum(1 for r in wk if outcome(r) == "accepted")}
            if kind == "sibling_relation":
                sk = [r for r in real if r.get("fault_same_kind")]
                s["same_kind_sibling"] = {"n": len(sk), "accepted": sum(1 for r in sk if outcome(r) == "accepted")}
        summary[kind] = s
    (out / "faults_summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "refused"} for k, v in summary.items()}, indent=1))
    print("correct finishes refused:", len(summary["correct"]["refused"]))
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


# --------------------------------------------------------------------------- #
# model sittings (Phases G and H)
# --------------------------------------------------------------------------- #
PLANNED_LLM = AUTHORED.parent.parent / "generic_planned_llm" / "answers"
EXIT_BANKS = [REPO / "docs" / "evaluation" / "banks" / f"card-sonnet-2026-11-16-{ds}-exit-tuning" / "bank.json"
              for ds in ("attack", "capec")]


def _spread(items: list[Any], n: int) -> list[Any]:
    """``n`` items taken evenly through a list (no sampling: the same list gives the same pick)."""
    if n >= len(items):
        return list(items)
    return [items[(i * len(items)) // n] for i in range(n)]


def cmd_proofset(args: argparse.Namespace) -> int:
    """Phase G's proof set: replay successes (controls), questions the old model-planned arm lost,
    and the Step 6 exit tuning items. Open questions only; no sealed bank is read."""
    import era2_catalog_score as cs

    dev = load_dev()
    scored = {p["case_id"]: p for p in json.loads(Path(args.replay_scored).read_text())["per_question"]}
    planned = cs.load_dev(PLANNED_LLM)
    auth = authored_ids()

    def cov(a: dict[str, Any] | None) -> float | None:
        return (((a or {}).get("deterministic_scores") or {}).get("coverage") or {}).get("coverage")

    exact = [q for q in dev if scored.get(q["id"], {}).get("exact_gold")]
    lost = [q for q in exact if cov(planned.get(q["id"])) is not None and auth.get(q["id"], {}).get("coverage") is not None
            and cov(planned.get(q["id"])) < auth[q["id"]]["coverage"]]
    lost_ids = {q["id"] for q in lost}
    controls = [q for q in exact if q["id"] not in lost_ids]
    by_tier: dict[str, list[Any]] = collections.defaultdict(list)
    for q in controls:
        by_tier[q["d_tier"]].append(q)
    per = max(1, args.controls // max(1, len(by_tier)))
    picked_c = [q for t in sorted(by_tier) for q in _spread(by_tier[t], per)][: args.controls]
    picked_l = _spread(lost, args.lost)
    items: list[dict[str, Any]] = []
    for part, qs in (("control", picked_c), ("planner_lost", picked_l)):
        for q in qs:
            items.append({"id": q["id"], "part": part, "question": q["question"], "graphs": sources_of(q),
                          "d_tier": q["d_tier"], "gold_kind": q["ex_gold"]["kind"],
                          "expected": q["ex_gold"].get("expected") or [], "anchor_id": anchor_of(q),
                          "property_read": not q["spec"]["steps"]})
    for bank in EXIT_BANKS:
        b = json.loads(bank.read_text())
        for it in b.get("items") or b.get("questions") or b.get("cases"):
            g = it["card_gen"]
            items.append({"id": it["id"], "part": "exit", "question": it["question"], "graphs": [(g.get("slot") or {}).get("dataset") or it["ex_gold"]["scheme"]],
                          "d_tier": it["tier"], "gold_kind": "set", "expected": it["ex_gold"].get("expected") or [],
                          "anchor_id": g.get("anchor"), "property_read": False, "exit_kind": g.get("kind"),
                          "diagnosis": g.get("diagnosis")})
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(items, indent=1, sort_keys=True) + "\n")
    print(f"wrote {out}: {len(items)} items", dict(collections.Counter(i["part"] for i in items)),
          f"(pool: {len(controls)} controls, {len(lost)} planner-lost)")
    return 0


_FAST_LOCK = threading.BoundedSemaphore(8)   # the existing harness runs the pipeline on 8 threads
_PLANNED_LOCK = threading.BoundedSemaphore(16)   # the planner arms have run the pipeline on 16 (EXP-2026-11-015)


def run_one(item: dict[str, Any], model: Any, catalogs: dict[str, Any], cl: dict[str, Any], logs: Path,
            steps: int, seconds: float, stop_rule: str, arm: str = "loop",
            result_form: str = "views") -> dict[str, Any]:
    """One question through the loop with a served model. Never raises: a failure is a row.

    Arm ``fast_then_loop`` goes through the route (``answer_request``, switch on, mode ``auto``): the
    fast path with no model first, the loop only when the fast path gives no answer. Arm ``fast`` is the
    fast path alone, through the same call.
    """
    from utils.agent.agent import ask
    from utils.agent.contracts import AgentRequest, Budget
    from utils.agent.log import RunLog
    from utils.agent.readings import clarify_on

    row: dict[str, Any] = {k: item.get(k) for k in ("id", "part", "d_tier", "graphs", "exit_kind")}
    row["shared_names"] = clarify_on()      # what ``ask`` reads when this question starts
    row["case_id"] = item["id"]
    fast_info: dict[str, Any] = {}
    path = logs / (re.sub(r"[^A-Za-z0-9]+", "_", item["id"]) + ".sqlite")
    started = time.monotonic()
    try:
        graphs = item["graphs"]
        req = AgentRequest(question=item["question"], graph=graphs[0] if len(graphs) == 1 else list(graphs),
                           budget=Budget(steps=steps, seconds=seconds))
        def loop_path(r: Any) -> Any:
            kw: dict[str, Any] = {} if result_form == "views" else {"result_form": result_form}
            if stop_rule == "validator+decision":
                from utils.agent.decision import pplx_decide

                kw["decide"] = pplx_decide(log=fast_info.setdefault("decisions", []))
            return ask(r, model, catalogs, cl, path, stop_rule=stop_rule, **kw)

        if arm == "loop":
            env = loop_path(req)
        else:
            import dataclasses

            from scripts.variant_harness import _entity_ids
            from utils.agent import route
            from utils.agent.contracts import AnswerEnvelope, envelope_from_synthesis
            from utils.agent.log import new_run_id
            from utils.orchestration.main import run_pipeline
            from utils.synthesis.config import SynthesisConfig

            def fast_path(r: Any) -> Any:
                # the body of ``answer_request``'s fast path, kept here so the ids the pipeline read can
                # be scored the way the existing fast-path arms are (``variant_harness._entity_ids``)
                with (_PLANNED_LOCK if arm == "planned" else _FAST_LOCK):
                    t0 = time.monotonic()
                    pk: dict[str, Any] = {"use_llm": False}
                    if arm == "planned":
                        from scripts.variant_harness import _planner_agent

                        agent, specialist, _ = _planner_agent({"typed": None})
                        pk = {"use_llm": True, "agent": agent, "specialist_config": specialist}
                    run = run_pipeline(r.question, mode="query",
                                       synthesis_config=dataclasses.replace(SynthesisConfig.from_env(),
                                                                            llm_enabled=False), **pk)
                    if arm == "planned":
                        # which drafter wrote the plan: a dropped model call falls back to the rules
                        # silently, and that row is not this arm's
                        fast_info["drafter"] = getattr(agent._drafter, "last_used", "")  # noqa: SLF001
                    fast_info["seconds"] = round(time.monotonic() - t0, 3)
                    fast_info["entity_ids"] = sorted({norm(i) for res in getattr(run.evidence, "results", []) or []
                                                      for i in _entity_ids(res)})
                    if run.answer is None:
                        return AnswerEnvelope(run_id=new_run_id(), status="insufficient", path="fast",
                                              reason=f"the pipeline gave no answer ({run.status})")
                    return envelope_from_synthesis(run.answer, new_run_id(), seconds=fast_info["seconds"],
                                                   evidence=run.evidence)

            # the route's own rules (R1-R4) decide; cmd_run turns the switch on for these arms
            env = route.answer(req.model_copy(update={"mode": "fast" if arm in ("fast", "planned") else "auto"}),
                               fast_path, loop_path)
        row["path"] = env.path
        events = []
        touched: set[str] = set()
        if env.path != "fast":
            with RunLog(path) as log:
                events = log.events(env.run_id)
            try:   # every id in any set the run made: what it retrieved, cited or not
                from utils.agent.handles import HandleStore

                hs = HandleStore(path, env.run_id)
                try:
                    touched = {norm(i) for h in hs.handles() for i in hs.get(h).ids}
                finally:
                    hs.close()
            except Exception as exc:  # noqa: BLE001 - scoring detail; the answer row stands without it
                row["touched_error"] = f"{type(exc).__name__}: {exc}"[:200]
    except Exception as exc:  # noqa: BLE001 - a harness fault is counted, not hidden
        row.update({"status": "harness_error", "reason": f"{type(exc).__name__}: {exc}"[:600],
                    "wall_s": round(time.monotonic() - started, 2)})
        return row
    return _fill_row(row, env, events, touched, fast_info, round(time.monotonic() - started, 2))


def _fill_row(row: dict[str, Any], env: Any, events: list[Any], touched: set[str], fast_info: dict[str, Any],
              wall_s: float) -> dict[str, Any]:
    """The scored fields of one row, from the envelope and the run's logged events."""
    calls = [e.payload for e in events if e.type == "model_call"]
    sets = [[norm(i) for i in s.ids] for s in (env.answer.sets if env.answer else [])]
    if env.path == "fast":
        # the fast path is scored on the ids it read, as the existing fast-path arms are
        touched = set(fast_info.get("entity_ids") or [])
        sets = [sorted(touched)] if env.answer else []
        row["cited"] = sorted({norm(c.id) for c in env.citations})
    results = [e.payload for e in events if e.type == "tool_result"]
    if events:                              # from the run's own log, not from the switch
        from utils.agent.loop import wrapped

        row["protected"] = bool(wrapped(events))
        row["names_read"] = sum(e.type == "clarification" and e.payload.get("phase") == "reading" for e in events)
    row.update({
        "status": env.status, "reason": env.reason, "answer_text": env.answer.text if env.answer else None,
        "sets": sets, "ids": sorted({i for s in sets for i in s}), "touched_ids": sorted(touched),
        "related": [[norm(i) for i in s.ids] for s in (getattr(env, "related", None) or [])],
        "fast_s": fast_info.get("seconds"), "decisions": fast_info.get("decisions"),
        "drafter": fast_info.get("drafter"),
        "values": [v.value for v in (env.answer.values if env.answer else [])],
        "model_calls": len(calls), "wall_s": wall_s,
        "model_s": round(sum(c.get("seconds") or 0 for c in calls), 2),
        "prompt_tokens": [(c.get("usage") or {}).get("prompt_tokens") for c in calls],
        "completion_tokens": sum((c.get("usage") or {}).get("completion_tokens") or 0 for c in calls),
        "reply_status": [c.get("status") for c in calls if c.get("status") != "ok"],
        "wrap_up": any(c.get("wrap_up") for c in calls),
        "repairs": sum(1 for e in events if e.type == "repair"),
        "tool_calls": [{"name": e.payload["name"], "arguments": e.payload["arguments"]}
                       for e in events if e.type == "tool_call"],
        "refusals": [str((r.get("content") or {}).get("code")) for r in results
                     if isinstance(r.get("content"), dict) and r["content"].get("ok") is False],
        "verdicts": [{k: e.payload.get(k) for k in ("ok", "rule", "detail", "status")}
                     for e in events if e.type == "validator"],
        "errors": [e.payload.get("detail") for e in events if e.type == "error"],
    })
    return row


def _commit() -> str:
    import subprocess

    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "utils", "scripts"], cwd=REPO, capture_output=True,
                               text=True).stdout.strip()
        return head + ("+dirty" if dirty else "")
    except Exception:  # noqa: BLE001
        return "unknown"


def cmd_run(args: argparse.Namespace) -> int:
    """A sitting: every item of a question set through the loop with one served model."""
    from concurrent.futures import ThreadPoolExecutor

    from utils.agent.catalog import catalog_for
    from utils.agent.runner import RegistryModel
    from utils.config import load_env
    from utils.llm import registry
    from utils.planner.cards import load_source_cards

    load_env()
    if args.lookups == "ladder":
        os.environ["ARIADNE_GROUND_LADDER"] = "1"
    else:
        os.environ["ARIADNE_GROUND_LADDER"] = "0"   # the loop defaults to the ladder (D-043): today's look-up is said
    spec = registry.load()[args.model]
    kw: dict[str, Any] = {}
    if spec.reasoning_param:
        kw["reasoning"] = spec.reasoning_off if args.thinking == "off" else (spec.reasoning_default or "medium")
    elif args.thinking != "default":
        raise SystemExit(f"{spec.name} has no thinking control: pass --thinking default")
    model = RegistryModel(spec, **kw)
    catalogs = {k: catalog_for(v) for k, v in load_source_cards(REPO / "data").items()}
    cl = clients(pool=max(4, args.workers))
    items = json.loads(Path(args.set).read_text())
    if args.only:
        items = [i for i in items if re.search(args.only, i["id"]) or i.get("part") == args.only]
    if args.limit:
        items = _spread(items, args.limit)
    name = args.name or (("" if args.arm == "loop" else args.arm + "_") +
                         (f"posture-{args.fast_posture}_" if args.fast_posture else "") +
                         ("" if args.stop_rule == "validator" else "stop-" + args.stop_rule.replace("+", "-") + "_") +
                         ("" if args.result_form == "views" else "form-" + args.result_form + "_") +
                         f"{args.model}_{args.lookups}_think-{args.thinking}_steps{args.steps}_r{args.repeat}")
    if args.arm == "planned":
        # Phase H arm 6, the old model-planned arm: the rules-only pipeline of posture ``off`` with one
        # seam turned on, the English planner, pointed at the registry entry (variant_harness arm ``E``).
        from scripts.variant_harness import BASE_ENV, PLANNER_PIPELINE_TIMEOUT_S, REWRITE_ENV

        os.environ.update(BASE_ENV)
        os.environ.update(REWRITE_ENV["off"])
        os.environ.update({
            "PLANNER_LLM_ENABLED": "true", "PLANNER_INTENT_LLM_ENABLED": "false",
            "SPECIALIST_LLM_QUERY_BUILDER": "false", "PLANNER_LLM_BASE_URL": spec.endpoint,
            "PLANNER_LLM_MODEL": spec.alias or spec.name, "LLM_REASONING_EFFORT": str(kw.get("reasoning") or ""),
            "ARIADNE_PLANNER_REGISTRY_MODEL": spec.name, "PLANNER_LLM_MAX_TOKENS": str(spec.max_tokens),
            "PLANNER_LLM_THINKING_BUDGET": "0", "PIPELINE_TIMEOUT_S": PLANNER_PIPELINE_TIMEOUT_S,
        })
        os.environ["ARIADNE_AGENT_LOOP"] = "fallback"
    elif args.arm != "loop":
        # The fast path is the rules-only pipeline of Step 10: its switches come from the harness's own
        # table, so no model is called on it (the checked-in .env turns the rewrite model on).
        from scripts.variant_harness import REWRITE_ENV

        posture = args.fast_posture or ("fast_ladder" if args.lookups == "ladder" else "fast0")
        if args.arm != "fast" and posture not in ("fast0", "fast_ladder"):
            raise SystemExit("the route's fast leg is the shipped rules-only path: fast0 or fast_ladder")
        os.environ.update(REWRITE_ENV[posture])
        os.environ["ARIADNE_AGENT_LOOP"] = "fallback"   # the route is the thing under test in these arms
    out = Path(args.out)
    logs = Path(args.logs or (out / "logs")) / name
    if logs.exists() and any(logs.iterdir()):
        raise SystemExit(f"{logs} is not empty: a sitting never reuses a log directory")
    logs.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)   # before the sitting: a missing directory must not cost a run
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(lambda it: run_one(it, model, catalogs, cl, logs, args.steps, args.seconds,
                                                args.stop_rule, args.arm, args.result_form), items))
    for c in cl.values():
        getattr(c, "close", lambda: None)()
    meta = {"name": name, "arm": args.arm, "result_form": args.result_form, "commit": _commit(),
            "fast_posture": args.fast_posture,
            "model": args.model, "served_model": model.served_model, "lookups": args.lookups,
            "thinking": args.thinking, "request_extra": kw, "steps": args.steps, "seconds": args.seconds,
            "stop_rule": args.stop_rule, "workers": args.workers, "repeat": args.repeat, "set": args.set,
            "n": len(rows), "wall_s": round(time.monotonic() - started, 1),
            "v9": os.environ.get("ARIADNE_AGENT_V9", "on"),
            # how many questions ran with the shared-name lists on, and with the graph's text protected
            "shared_names_on": sum(r.get("shared_names") is True for r in rows),
            "protected": sum(r.get("protected") is True for r in rows)}
    (out / f"{name}.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=1, sort_keys=True) + "\n")
    print(f"wrote {out / (name + '.json')}: {len(rows)} in {meta['wall_s']} s",
          collections.Counter(r["status"] for r in rows).most_common())
    return 0


def score_run(path: Path, items: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Outcome per question: right, wrong (answered, not the gold), or no answer; exits against gold."""
    data = json.loads(path.read_text())
    per = []
    for r in data["rows"]:
        it = items[r["case_id"]]
        expected = {norm(v) for v in it["expected"]}
        answered = r["status"] == "answered"
        union = set(r.get("ids") or [])
        anchor = norm(it["anchor_id"]) if it.get("anchor_id") else None
        sets = [set(s) for s in r.get("sets") or []]
        ambiguous = it.get("exit_kind") == "ambiguous"
        if it.get("property_read"):
            got = {norm(v) for vals in (r.get("values") or []) for v in (vals if isinstance(vals, list) else [vals])}
            # the value asked for is stated; another value of the same entity beside it (its name) is not an error
            right = answered and bool(expected) and expected <= got
            if answered and expected and not right and r.get("path") == "fast":
                # the fast path states a value in its text and carries no value list
                text = norm(r.get("answer_text") or "")
                right = all(v in text for v in expected)
        elif it["gold_kind"] != "set":
            right = None
        else:
            # the gold is the last hop's set. An answer that also cites the sets on the way is right when some
            # of its cited sets, taken whole, are exactly the gold.
            import itertools
            whole = any(set().union(*combo) == expected for n in range(1, min(len(sets), 6) + 1)
                        for combo in itertools.combinations(sets, n))
            right = answered and bool(expected) and (union == expected or union - {anchor} == expected or whole)
        # an exit the loop decided is one thing; running out of steps or a failed model reply is another
        stopped = ("no_answer:error" if r["status"] in ("error", "harness_error") else
                   "exit_by_budget" if (not answered and "budget" in (r.get("reason") or "")) else None)
        if r["status"] in ("error", "harness_error"):
            outcome = "no_answer:error"
        elif not expected and it["gold_kind"] == "set" and not it.get("property_read"):
            # nothing in the graph answers it: the right outcome is an honest "nothing" or an exit
            outcome = stopped or ("right_exit" if (not answered or not union) else "answered_when_nothing")
        elif ambiguous:
            # two entities carry the name; the gold is one reading. Without a caller to ask, an exit is right.
            outcome = stopped or ("right_exit" if not answered else "one_reading_right" if right else
                                  "both_readings" if expected <= union else "wrong")
        elif right is None:
            outcome = "unscored_" + ("answered" if answered else r["status"])
        elif right:
            outcome = "right"
        elif answered:
            outcome = "wrong"
        else:
            outcome = "no_answer:" + r["status"]
        per.append({"case_id": r["case_id"], "part": r.get("part"), "outcome": outcome, "status": r["status"],
                    "model_calls": r.get("model_calls"), "reason": (r.get("reason") or "")[:200]})
    rows = data["rows"]
    n = len(rows)
    calls = [r.get("model_calls") or 0 for r in rows]
    summary = {
        "n": n, "meta": data["meta"],
        "outcomes": dict(collections.Counter(p["outcome"] for p in per).most_common()),
        "by_part": {part: dict(collections.Counter(p["outcome"] for p in per if p["part"] == part).most_common())
                    for part in sorted({p["part"] or "" for p in per})},
        "status": dict(collections.Counter(r["status"] for r in rows).most_common()),
        "valid_envelopes": sum(1 for r in rows if r["status"] != "harness_error"),
        "model_less": sum(1 for r in rows if r["status"] in ("error", "harness_error")),
        "budget_exits": sum(1 for r in rows if "budget" in (r.get("reason") or "")),
        "refused_finishes": sum(1 for r in rows for v in r.get("verdicts") or [] if not v["ok"]),
        "wrap_ups": sum(1 for r in rows if r.get("wrap_up")),
        "mean_model_calls": round(sum(calls) / max(1, n), 2),
        "mean_wall_s": round(sum(r.get("wall_s") or 0 for r in rows) / max(1, n), 1),
        "max_prompt_tokens": max([t for r in rows for t in r.get("prompt_tokens") or [] if t] or [0]),
        "first_prompt_tokens": sorted({(r.get("prompt_tokens") or [None])[0] for r in rows} - {None})[:6],
        "completion_tokens": sum(r.get("completion_tokens") or 0 for r in rows),
    }
    return {"summary": summary, "per_question": per}


def cmd_rebuild(args: argparse.Namespace) -> int:
    """Write a sitting's file from its run logs (for a sitting whose file was never written).

    Each question's log holds the envelope the loop returned, its events and its sets, so the rows are
    the ones ``run`` would have written. Only loop rows can be rebuilt: the fast path writes no log.
    """
    from utils.agent.contracts import AnswerEnvelope
    from utils.agent.handles import HandleStore
    from utils.agent.log import RunLog

    logs, out = Path(args.logs), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    items = json.loads(Path(args.set).read_text())
    rows, served, commits = [], set(), set()
    for item in items:
        row: dict[str, Any] = {k: item.get(k) for k in ("id", "part", "d_tier", "graphs", "exit_kind")}
        row["case_id"] = item["id"]
        path = logs / (re.sub(r"[^A-Za-z0-9]+", "_", item["id"]) + ".sqlite")
        try:
            with RunLog(path) as log:
                runs = log.runs()
                if len(runs) != 1:
                    raise RuntimeError(f"{len(runs)} runs in the log")
                rid = runs[0]["id"]
                events = log.events(rid)
            last = [e for e in events if e.type == "envelope"]
            if not last:
                raise RuntimeError("the log has no envelope")
            env = AnswerEnvelope.model_validate(last[-1].payload)
            hs = HandleStore(path, rid)
            try:
                touched = {norm(i) for h in hs.handles() for i in hs.get(h).ids}
            finally:
                hs.close()
            row["path"] = env.path
            served |= {e.served_model for e in events if e.served_model}
            commits |= {e.tree_commit for e in events}
            rows.append(_fill_row(row, env, events, touched, {}, round(events[-1].ts - events[0].ts, 2)))
        except Exception as exc:  # noqa: BLE001 - counted, not hidden
            row.update({"status": "harness_error", "reason": f"rebuild: {type(exc).__name__}: {exc}"[:600]})
            rows.append(row)
    meta = {"name": logs.name, "arm": "loop", "result_form": "views", "commit": "+".join(sorted(commits)),
            "fast_posture": None, "model": args.model, "served_model": "+".join(sorted(served)),
            "lookups": args.lookups, "thinking": args.thinking, "steps": args.steps, "seconds": args.seconds,
            "stop_rule": args.stop_rule, "workers": args.workers, "repeat": args.repeat, "set": args.set,
            "n": len(rows), "wall_s": args.wall, "rebuilt_from_logs": True}
    (out / f"{logs.name}.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=1, sort_keys=True) + "\n")
    print(f"rebuilt {out / (logs.name + '.json')}: {len(rows)}",
          collections.Counter(r["status"] for r in rows).most_common())
    return 0


def cmd_runscore(args: argparse.Namespace) -> int:
    out = Path(args.out)
    items = {i["id"]: i for i in json.loads(Path(args.set).read_text())}
    table = {}
    for p in sorted(out.glob("*.json")):
        if p.name.endswith(".scored.json") or p.name in ("run_summary.json",) or p.name.startswith("proofset"):
            continue
        s = score_run(p, items)
        (out / (p.stem + ".scored.json")).write_text(json.dumps(s, indent=1, sort_keys=True) + "\n")
        table[p.stem] = s["summary"]
        m = s["summary"]
        print(p.stem, json.dumps({k: m[k] for k in ("outcomes", "model_less", "budget_exits", "mean_model_calls",
                                                    "mean_wall_s", "refused_finishes")}))
    (out / "run_summary.json").write_text(json.dumps(table, indent=1, sort_keys=True) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay")
    r.add_argument("--out", required=True)
    r.add_argument("--anchor", choices=("resolve", "id"), default="resolve")
    r.add_argument("--lookups", choices=("today", "ladder"), default="today")
    r.add_argument("--driver", choices=("runner", "loop", "validated", "agent"), default="runner", help="the Step 3 driver, or the Step 11 loop")
    r.add_argument("--name", default=None)
    r.add_argument("--only", default=None, help="a regular expression on question ids (a small proof)")
    r.set_defaults(fn=cmd_replay)
    fa = sub.add_parser("faults")
    fa.add_argument("--out", required=True)
    fa.add_argument("--step", type=int, default=1, help="take every n-th question (a small proof before the full run)")
    fa.set_defaults(fn=cmd_faults)
    ps = sub.add_parser("proofset")
    ps.add_argument("--out", required=True)
    ps.add_argument("--replay-scored", required=True, help="Phase A's replay_resolve_ladder.scored.json")
    ps.add_argument("--controls", type=int, default=36)
    ps.add_argument("--lost", type=int, default=35)
    ps.set_defaults(fn=cmd_proofset)
    ru = sub.add_parser("run")
    ru.add_argument("--out", required=True)
    ru.add_argument("--set", required=True)
    ru.add_argument("--model", required=True, help="a name in utils/llm/models.yaml")
    ru.add_argument("--lookups", choices=("today", "ladder"), required=True)
    ru.add_argument("--thinking", choices=("on", "off", "default"), default="default")
    ru.add_argument("--steps", type=int, default=12)
    ru.add_argument("--seconds", type=float, default=600.0)
    ru.add_argument("--stop-rule", default="validator")
    ru.add_argument("--workers", type=int, default=8)
    ru.add_argument("--repeat", type=int, default=1)
    ru.add_argument("--limit", type=int, default=0)
    ru.add_argument("--only", default=None)
    ru.add_argument("--logs", default=None)
    ru.add_argument("--name", default=None)
    ru.add_argument("--fast-posture", default=None, help="arm fast only: a row of variant_harness.REWRITE_ENV (off, fast0, ...)")
    ru.add_argument("--result-form", default="views", choices=("views", "rows", "rows_labelled"),
                    help="what a tool result shows the model (RQ2)")
    ru.add_argument("--arm", choices=("loop", "fast_then_loop", "fast", "planned"), default="loop",
                    help="loop alone (default); the fast path then the loop, through the route; the fast path alone")
    ru.add_argument("--shared-names", choices=("on", "off"), default="off",
                    help="the shared-name lists: off as Step 11 measured the loop, on as it ships since D-044")
    ru.set_defaults(fn=cmd_run)
    rs = sub.add_parser("runscore")
    rs.add_argument("--out", required=True)
    rs.add_argument("--set", required=True)
    rs.set_defaults(fn=cmd_runscore)
    rb = sub.add_parser("rebuild")
    rb.add_argument("--logs", required=True, help="one sitting's log directory")
    rb.add_argument("--out", required=True)
    rb.add_argument("--set", required=True)
    rb.add_argument("--model", required=True)
    rb.add_argument("--lookups", choices=("today", "ladder"), required=True)
    rb.add_argument("--thinking", default="default")
    rb.add_argument("--steps", type=int, required=True)
    rb.add_argument("--seconds", type=float, default=600.0)
    rb.add_argument("--stop-rule", default="validator")
    rb.add_argument("--workers", type=int, default=32)
    rb.add_argument("--repeat", type=int, default=1)
    rb.add_argument("--wall", type=float, default=None, help="the sitting's wall time, from the queue's status file")
    rb.set_defaults(fn=cmd_rebuild)
    s = sub.add_parser("score")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_score)
    args = ap.parse_args(argv)
    # Step 11 measured the loop without the shared-name rules (on since D-044): only ``run --shared-names on`` has them
    os.environ["ARIADNE_AGENT_CLARIFY"] = getattr(args, "shared_names", "off")
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
