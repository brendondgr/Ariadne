"""Era 2 Step 14: a graph nobody has seen goes through the whole protocol with no code change (offline).

The graph is made up and holds the awkward cases: its own ``id`` and ``eid`` properties, repeated links,
a list, a list of one, a date, a point, nodes with no name, shared names, a mixed-case link name, a name
with a space, and a tool's own label. The stores are held in memory, the model and the writer are scripted.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from utils.graph_loader import compare as C
from utils.graph_loader.protocol import harder as H
from utils.graph_loader.protocol import identify as I
from utils.graph_loader.protocol import probes as P
from utils.graph_loader.protocol import steps as S
from utils.graph_loader.protocol.registration import RegistrationError, parse
from utils.graph_loader.stores.gremlin import gremlin_edge_label
from utils.kg_builder import external as X
from utils.kg_builder.card import build_card
from utils.kg_builder.source import property_graph
from utils.llm.client import RawCompletion
from utils.llm.toolcalls import finalize
from utils.specialists.evalset import card_generator as CG
from utils.specialists.schema.build import lint_card


class Point:
    """Stands for the driver's map point, which the rules drop by its type name."""


def source() -> X.SourceGraph:
    boats = [X.SourceNode(f"b{i}", ("Asset", "Boat") if i % 2 else ("Boat",), {
        "id": i, "eid": f"old-{i}", "name": f"Vessel {i}" if i % 10 else "Twin", "built": f"19{i % 90 + 10}-05-04",
        "tags": ["red", "fast"][: i % 3], "at": Point(), "length": i / 2}) for i in range(80)]
    ports = [X.SourceNode(f"p{i}", ("Port",), {"portName": f"Harbour {i}"}) for i in range(40)]
    logs = [X.SourceNode(f"l{i}", ("Log Entry",), {"text": f"entry {i % 5}"}) for i in range(40)]
    tool = [X.SourceNode("t", ("_Viewer_",), {"name": "layout"})]
    links = [X.SourceLink("DocksAt", f"b{i}", f"p{i % 40}", {"since": 1990 + i}, f"d{i}") for i in range(80)]
    links += [X.SourceLink("DocksAt", "b1", "p1", {"since": 1991}, f"again{i}") for i in range(2)]
    links += [X.SourceLink("wrote", f"b{i}", f"l{i % 40}", {}, f"w{i}") for i in range(0, 80, 2)]
    links += [X.SourceLink("TOWED", f"b{i}", f"b{i + 1}", {}, f"t{i}") for i in range(70)]
    links += [X.SourceLink("wrote", "t", "l1", {}, "tool")]
    return X.SourceGraph(boats + ports + logs + tool, links)


class MemoryExact:
    """The exact backend's interface over records in memory."""

    def __init__(self, name: str, nodes: dict[str, dict[str, Any]], links: list[dict[str, Any]]) -> None:
        self.name, self._nodes, self._links = name, nodes, links

    def _hop(self, i: str, rel: str, direction: str, target: str | None) -> set[str]:
        out = {e["target_id"] for e in self._links if e["type"] == rel and e["source_id"] == i and direction != "in"}
        out |= {e["source_id"] for e in self._links if e["type"] == rel and e["target_id"] == i and direction != "out"}
        return {x for x in out if target is None or self._nodes[x]["label"] == target}

    def _ids(self, spec: Any) -> list[str]:
        return sorted(set().union(*(self._hop(s, spec.rel, spec.direction, spec.target_label) for s in spec.seeds)))

    def set_query(self, spec: Any) -> str:
        return f"memory {spec}"

    def stream(self, spec: Any, ceiling: int) -> tuple[list[str], bool]:
        return self._ids(spec), True

    def count(self, spec: Any) -> int:
        return len(self._ids(spec))

    def page(self, spec: Any, after: str | None, size: int) -> list[str]:
        return [i for i in self._ids(spec) if after is None or i > after][:size]

    def nodes(self, label: str) -> list[dict[str, Any]]:
        return [{"id": i, "name": n["name"] or "", "description": ""} for i, n in self._nodes.items() if n["label"] == label]

    def degrees(self, label: str, rel: str, direction: str, target: str | None) -> dict[str, int]:
        return {i: len(self._hop(i, rel, direction, target)) for i, n in self._nodes.items() if n["label"] == label}

    def anchors_found(self, seeds: tuple[str, ...]) -> list[str]:
        return [s for s in seeds if s in self._nodes]

    def anchor_facets(self, seeds: tuple[str, ...]) -> list[dict[str, Any]]:
        out = []
        for e in self._links:
            for me, other, d in ((e["source_id"], e["target_id"], "out"), (e["target_id"], e["source_id"], "in")):
                if me in seeds:
                    out.append({"rel": e["type"], "direction": d, "label": self._nodes[other]["label"], "n": 1})
        return out

    def property_values(self, ids: list[str], props: tuple[str, ...]) -> dict[str, dict[str, Any]]:
        return {i: {k: v for k, v in {**self._nodes[i]["properties"], "name": self._nodes[i]["name"]}.items()
                    if k in props and v is not None} for i in ids if i in self._nodes}

    def describe_ids(self, ids: list[str], props: tuple[str, ...] = ("name",)) -> list[dict[str, Any]]:
        vals = self.property_values(ids, props)
        return [{"id": i, "label": self._nodes[i]["label"], **{p: vals[i].get(p) for p in props}} for i in vals]

    def facet_counts(self, ids: list[str], prop: str | None) -> dict[str, int]:
        return {}

    def find_by_value(self, label: str, props: tuple[str, ...], value: str, limit: int = 26) -> list[dict[str, Any]]:
        return []


class MemoryStores:
    def __init__(self, canonical: Path) -> None:
        self.canonical = canonical
        self.held: dict[str, tuple[dict[str, Any], list[Any]]] = {}

    def load(self, backend: str) -> dict[str, Any]:
        nodes = [json.loads(x) for x in (self.canonical / "nodes.jsonl").read_text().splitlines()]
        links = [json.loads(x) for x in (self.canonical / "relationships.jsonl").read_text().splitlines()]
        self.held[backend] = ({n["id"]: n for n in nodes}, links)
        return {"loaded": True}

    def snapshot(self, backend: str, list_props: frozenset[str]) -> C.Snapshot:
        nodes, links = self.held[backend]
        g = backend == "gremlin"
        return C.canonical_snapshot(nodes.values(), links, link_name=gremlin_edge_label if g else str, one_label=g)

    def exact(self, backend: str, catalog: Any) -> MemoryExact:
        return MemoryExact(backend, *self.held[backend])

    def close(self) -> None:
        pass


def writer(system: str, user: str) -> str:
    assert "cybersecurity" not in system and "analyst" not in user
    if system in (CG.SYS_REWORD_GENERAL, CG.SYS_DESCRIBE_GENERAL):
        i = re.search(r"Identifier: (\S+)", user).group(1)
        MEANT[_letters(i)] = re.search(r"Name: (.+)", user).group(1)
        return f"the one called {_letters(i)}"
    ref = re.search(r"Refer to the known entity exactly as: (.+)", user).group(1)
    if plan := re.search(r"exactly what this plan finds: (.+)", user):
        value = re.search(r"value exactly as: (.+)", user)
        text = f"{'How many' if 'Count them.' in plan.group(1) else 'Which ones'} for {ref}, case {_letters(user)}" + \
            (f", with {value.group(1)}?" if value else "?")
        PLANNED[text] = plan.group(1)
        return text
    # One wording per question, so the scripted model can tell two questions about one entity apart.
    text = f"What goes with {ref}, case {_letters(user)}?"
    WANTED[text] = re.search(r"the question asks for the (.+?) entries on the other side", user).group(1)
    return text


#: What each written question was meant to ask for: the scripted judge reads kinds from here.
WANTED: dict[str, str] = {}
#: Which name each made-up description stands for.
MEANT: dict[str, str] = {}
#: The plan each harder question was written from.
PLANNED: dict[str, str] = {}


def judge(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
    assert tools == []
    user = messages[-1]["content"]
    question = re.search(r"Question: (.+)", user, re.IGNORECASE).group(1)
    if messages[0]["content"] == I.SYSTEM:
        name = MEANT[re.search(r"the one called ([a-p]{8})", question).group(1)]
        hits = re.findall(rf"^(\d+)\. {re.escape(name)}(?: \(|$)", user, re.MULTILINE)
        return SimpleNamespace(text=", ".join(hits) or "none", status="ok")
    if messages[0]["content"] == H.SYSTEM_PLAN:
        return SimpleNamespace(text=re.search(rf"^(\d+)\. {re.escape(PLANNED[question])}$", user, re.MULTILINE).group(1), status="ok")
    if messages[0]["content"] == H.SYSTEM_NUMBER:
        return SimpleNamespace(text=json.dumps({"number": int(re.search(r"There are (\d+)", user).group(1))}), status="ok")
    kinds = re.findall(r"^- ([^:\n]+)", user, re.MULTILINE)
    if question in PLANNED:
        last = re.findall(r"Take the (.+?) that", PLANNED[question])[-1]
        return SimpleNamespace(text=next(k for k in kinds if CG.plural(CG.plain_label(k)) == last), status="ok")
    said = WANTED.get(question) or next((k for k in kinds if k.lower() in question.lower()), "cannot tell")
    return SimpleNamespace(text=said, status="ok")


def _letters(text: str) -> str:
    return "".join(chr(ord("a") + int(c, 16)) for c in hashlib.sha256(text.encode()).hexdigest()[:8])


class Oracle:
    """A model that knows each probe's plan: look the entity up, follow the link, cite the set."""

    served_model = "oracle/0"

    def __init__(self, probes: Path) -> None:
        self.probes = probes

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        asked = " ".join(str(m["content"]) for m in messages if m["role"] == "user")
        both = (self.probes, *(self.probes.with_name(f"probes.{x}.json") for x in S.LINES))
        q = next(q for p in both for q in json.loads(p.read_text()) if q["question"] in asked)
        cg, turn = q["card_gen"], sum(m["role"] == "assistant" for m in messages)
        last = next((json.loads(m["content"]) for m in reversed(messages) if m["role"] == "tool"), {})
        if cg["kind"] == "out_of_coverage":
            call = ("not_expressible", {"part": "all of it", "needs": "an operation the tools lack"})
        elif turn == 0:
            call = ("resolve_entity", {"text": cg["anchor"]})
        elif q["id"].startswith("HQ-"):
            steps, c = cg["slot"]["steps"], cg["condition"]
            if turn <= len(steps):
                rel, way, to = steps[turn - 1]
                call = ("expand", {"from": last["handle"], "relation": rel, "direction": way, "to_label": to})
            elif c and turn == len(steps) + 1:
                op = {"at least": ">=", "at most": "<=", "is": "=", "includes": "contains"}[c["op"]]
                call = ("filter", {"set": last["handle"], "property": c["property"], "op": op, "value": c["value"]})
            else:
                call = ("finish", {"answer": f"There are {len(cg['gold_ids'])}.", "handles": [last["handle"]]})
        elif turn == 1:
            s = cg["slot"]
            call = ("expand", {"from": last["handle"], "relation": s["rel"], "direction": s["direction"],
                               "to_label": s["target"]})
        elif last.get("handle"):
            call = ("finish", {"answer": "These.", "handles": [last["handle"]]})
        else:
            call = ("finish", {"answer": "The graph holds nothing for this.", "handles": []})
        raw = RawCompletion(finish_reason="tool_calls", tool_calls=[
            {"id": f"c{turn}", "name": call[0], "arguments": json.dumps(call[1])}])
        raw.usage = {"prompt_tokens": 1, "completion_tokens": 1}
        return finalize(raw, "scripted", {t["function"]["name"] for t in tools})


PINNED = "1515ed8441ec5e9a1717411b912e1ddcfe3b0a62b9fccaf9bd8fb369c072328f"
REG = {"name": "toy-boats", "group": "seen", "source": {"format": "made-up", "location": "nowhere"},
       "stores": {"neo4j": "bolt://localhost:1", "gremlin": "ws://localhost:2/gremlin"}, "licence": "ours", "publish": True}


@pytest.fixture
def run(tmp_path, monkeypatch):
    from utils.specialists.schema import namesearch

    monkeypatch.setitem(property_graph.READERS, "made-up", lambda location, **_: source())
    monkeypatch.setattr(namesearch, "REPO", tmp_path)
    monkeypatch.setenv("ARIADNE_GROUND_LADDER", "1")
    data = tmp_path / "new"
    r = S.Run(parse(REG), data, MemoryStores(data / "graphs" / "toy-boats" / "canonical"), writer=writer,
              provenance={"commit": "c", "code": "x", "dirty": False}, lookup_root=tmp_path, workers=4)
    r.model, r.judge = Oracle(r.work / "probes.json"), judge
    return r


@pytest.fixture
def built(tmp_path):
    canon = X.write_canonical(X.normalise(source()), tmp_path, "toy-boats")
    return canon, *([json.loads(x) for x in (canon / f).read_text().splitlines()]
                    for f in ("nodes.jsonl", "relationships.jsonl"))


# -- B1: the whole protocol ------------------------------------------------- #


def test_a_new_graph_passes_every_step_with_no_code_change(run, tmp_path):
    report = run.run()
    failed = {k: v.get("failed") for k, v in report["steps"].items() if not v["ok"]}
    assert not failed and report["passed"]
    assert list(report["steps"]) == list(S.STEPS)
    loop = report["steps"]["loop"]
    for b in S.BACKENDS:
        assert loop[b]["outcomes"].get("right") == report["steps"]["questions"]["answerable"]
        assert report["steps"]["scripted"][b]["exact"] == report["steps"]["scripted"]["questions"]
    assert all(report["steps"]["verdict"]["checks"].values())
    assert not (tmp_path / "data" / "graphs" / "toy-boats").exists()      # the look-up link is taken away


def test_every_probe_runs_on_the_budget_step_11_measured(run):
    from utils.agent.log import RunLog

    loop = run.run()["steps"]["loop"]
    assert loop["budget"] == {"steps": 16, "seconds": 600.0} and loop["neo4j"]["budget_exits"] == 0
    logs = sorted((run.work / "loop-gremlin").glob("*.sqlite"))
    assert logs
    for path in logs:
        with RunLog(path) as log:
            (one,) = log.runs()
            budget = log.request(one["id"]).budget
        assert (budget.steps, budget.seconds) == (16, 600.0)


def test_a_second_run_gives_the_same_files(run):
    first = run.run(last="questions")["steps"]
    again = run.run(last="questions")["steps"]
    assert first["register"]["hashes"] == again["register"]["hashes"]
    assert first["card"]["sha256"] == again["card"]["sha256"]
    assert first["questions"]["sha256"] == again["questions"]["sha256"]


def _made(run: S.Run) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    entry = run.run(last="questions")["steps"]["questions"]
    return json.loads((run.work / "probes.json").read_text()), entry


def test_only_a_described_node_has_its_name_reworded_and_the_other_kinds_fill_the_forty(run):
    qs, entry = _made(run)
    tiers = [q["card_gen"]["tier"] for q in qs if q["card_gen"]["kind"] == "answerable"]
    assert entry["described_nodes"] == 0 and "reworded_name" not in tiers and len(tiers) == 40
    assert max(tiers.count(t) for t in set(tiers)) - min(tiers.count(t) for t in set(tiers)) <= 1
    line = json.loads((run.work / "probes.described.json").read_text())
    assert 0 < len(line) == entry["described_questions"] <= 8 and "described" not in entry
    assert {q["card_gen"]["tier"] for q in line} == {"reworded_name"} and not {q["id"] for q in line} & {q["id"] for q in qs}
    assert all(CG.split_of("toy-boats", a) == "tuning" for q in line for a in CG.anchors_of(q))
    assert all(q["card_gen"]["told_apart"]["shown"] == min(41, q["card_gen"]["told_apart"]["of_kind"]) for q in line)
    held = json.loads((run.work / "questions-made.json").read_text())
    assert all(set(r) - {"plan"} == {"id", "part", "question", "reason"} for r in held["refused"])


def test_a_described_node_may_have_its_name_reworded(run, monkeypatch):
    monkeypatch.setitem(property_graph.READERS, "made-up", lambda location, **_: X.SourceGraph(
        [X.SourceNode(n.key, n.labels, {**n.properties, "description": f"A thing numbered {n.key}."})
         for n in source().nodes], source().links))
    qs, entry = _made(run)
    assert sum(q["card_gen"]["tier"] == "reworded_name" for q in qs) == 8 and entry["described_nodes"] > 100
    assert entry["described_questions"] == 0                           # nothing is worded from a bare name


def test_a_description_that_fits_several_entities_is_dropped_with_its_reason(run):
    def vague(messages, tools):
        r = judge(messages, tools)
        if messages[0]["content"] == I.SYSTEM:
            r.text = "1, 2"
        return r

    run.judge = vague
    _, entry = _made(run)
    assert entry["described_questions"] == 0 and entry["answerable"] == 40
    held = json.loads((run.work / "questions-made.json").read_text())
    said = [r["reason"] for r in held["refused"] if r["reason"].startswith("does not say which entity")]
    assert len(said) == entry["refused_by_reason"]["does not say which entity it means"] > 0
    assert all("2 entries" in s for s in said)


def test_the_described_questions_are_scored_apart_and_repeated_like_the_others(run, monkeypatch):
    monkeypatch.setattr(S.os, "getloadavg", lambda: (3.0, 3.0, 3.0))
    report = run.run()
    loop, n = report["steps"]["loop"], report["steps"]["questions"]["described_questions"]
    for b in S.BACKENDS:
        assert loop[b]["described"]["n"] == loop[b]["described"]["outcomes"]["right"] == n > 0
        assert loop[b]["n"] == len(json.loads((run.work / "probes.json").read_text()))
    path = run.work / "loop-gremlin.described.json"
    held = json.loads(path.read_text())
    cut = held["rows"][0]["case_id"]
    held["rows"][0] |= {"reason": "time budget of 600 s spent", "load": [90.0, 90.0], "status": "insufficient", "ids": [], "sets": []}
    path.write_text(json.dumps(held))
    assert run.repeat() == {"gremlin": [cut]}
    assert json.loads(path.read_text())["rows"][0]["status"] == "answered"
    scored = json.loads((run.work / "loop-gremlin.described.scored.json").read_text())
    assert scored["summary"]["outcomes"] == {"right": n}


def test_the_harder_questions_are_made_scored_apart_and_answered_by_the_right_plan(run):
    report = run.run()
    entry, loop = report["steps"]["questions"], report["steps"]["loop"]
    line = json.loads((run.work / "probes.harder.json").read_text())
    assert {f: v["made"] for f, v in entry["harder_forms"].items()} == dict(
        two_steps=4, condition=4, count_one_step=2, count_two_steps=2)
    assert len({q["card_gen"]["anchor"] for q in line}) == 12             # one entity starts one question
    assert all(CG.split_of("toy-boats", q["card_gen"]["anchor"]) == "tuning" for q in line)
    assert not {q["id"] for q in line} & {q["id"] for q in json.loads((run.work / "probes.json").read_text())}
    for b in S.BACKENDS:
        assert {f: v["right"] for f, v in loop[b]["harder"].items()} == {f: v["n"] for f, v in loop[b]["harder"].items()}
        assert loop[b]["n"] == len(json.loads((run.work / "probes.json").read_text()))


# -- which entity a description means ---------------------------------------- #


def _teams(n: int) -> I.Entities:
    nodes = [{"id": f"T{i}", "label": "Team", "name": f"Team {i}", "properties": {"city": f"c{i % 7}", "note": "x" * 61}}
             for i in range(n)] + [{"id": "P", "label": "Player", "name": "P", "properties": {}}]
    return I.Entities(nodes, [{"source_id": "P", "type": "IN", "target_id": t} for t in ("T0", "T9")])


def test_the_most_similar_of_the_kind_are_shown_and_a_small_kind_whole():
    others, size = _teams(60).similar("T0")
    assert len(others) == 40 and size == 60 and others[0] == "T9"      # one player in common is rarer than a city
    assert set(others[1:9]) == {f"T{i}" for i in range(7, 60, 7)}
    assert _teams(12).similar("T0")[1] == 12 and len(_teams(12).similar("T0")[0]) == 11


@pytest.mark.parametrize(("replies", "kept"), [
    (["it", "it"], True), (["Reasons.\n**it**", "it"], True), (["garbage", "it", "it"], True), (["it", "many"], False),
    (["it", "it, 1, 2"], False), (["none", "it"], False), (["99", "99", "99", "it"], False)])
def test_a_description_counts_only_when_both_replies_name_the_entity_alone(replies, kept):
    left, lists = list(replies), []

    def reader(messages, tools):
        user = messages[1]["content"]
        entries = re.findall(r"^\d+\. (.+)", user, re.MULTILINE)
        if entries not in lists:
            lists.append(entries)
        assert "xxx" not in user
        at = next(k for k, e in enumerate(entries, 1) if e.startswith("Team 3 "))
        return SimpleNamespace(text=left.pop(0).replace("it", str(at)))

    why, shown = I.not_told_apart("Who plays for the one?", "T3", _teams(12), reader)
    assert (why is None) is kept and shown == {"shown": 12, "of_kind": 12}
    assert lists[0] == lists[1][::-1] and not left


def test_a_question_that_asks_for_another_kind_is_dropped_with_its_reason(run):
    wrong: set[str] = set()

    def careless(messages, tools):
        question = re.search(r"Question: (.+)", messages[-1]["content"]).group(1)
        r = judge(messages, tools)
        if _letters(question)[0] in "ab":                              # some are read as asking for something else
            wrong.add(question)
            r.text = "Boat" if r.text != "Boat" else "Port"
        return r

    run.judge = careless
    qs, entry = _made(run)
    assert wrong and not wrong & {q["question"] for q in qs}
    held = json.loads((run.work / "questions-made.json").read_text())
    said = [r for r in held["refused"] if r["reason"].startswith("asks for another kind")]
    assert {r["question"] for r in said} == wrong and entry["refused_by_reason"]["asks for another kind"] == len(said)
    assert re.search(r"wants \w.*, read as \w+ and \w+", said[0]["reason"])


def test_a_question_is_dropped_for_its_kind_only_if_both_replies_name_another():
    q = {"question": "Which people sail?", "card_gen": {"slot": {"target": "Person"}}}
    order: list[list[str]] = []

    def says(*replies):
        left = list(replies)
        return lambda question, kinds: (order.append(kinds), left.pop(0))[1]

    assert P.wrong_kind(q, ["Boat", "Person"], says("Person", "Person")) is None
    assert order == [["Boat", "Person"], ["Person", "Boat"]]
    assert P.wrong_kind(q, ["Boat", "Person"], says("Person", "Boat")) is None
    assert P.wrong_kind(q, ["Boat", "Person"], says("Boat", "cannot tell")) is None
    assert "read as Boat and Boat" in P.wrong_kind(q, ["Boat", "Person"], says("Boat", "Boat"))
    assert "read as Boat and Port" in P.wrong_kind(q, ["Boat", "Person", "Port"], says("Boat", "Port"))


def test_no_question_is_asked_twice(run, monkeypatch):
    real = CG.generate

    def doubled(*a, **kw):
        got = real(*a, **kw)
        got.questions += [copy.deepcopy(q) | {"question": q["question"].upper()} for q in got.questions
                          if q["card_gen"]["kind"] == "out_of_coverage"]
        return got

    monkeypatch.setattr(CG, "generate", doubled)
    qs, entry = _made(run)
    texts = [q["question"].lower() for q in qs]
    assert len(set(texts)) == len(texts) and len({q["id"] for q in qs}) == len(qs)
    assert entry["refused_by_reason"]["the same question twice"] > 0


def test_questions_once_made_are_kept_until_the_graph_or_a_rule_changes(run, monkeypatch):
    first, entry = _made(run)
    assert entry["kept_from_before"] is False
    run.writer = run.judge = None                                      # nothing is written or read again
    second, entry = _made(run)
    assert second == first and entry["kept_from_before"] is True
    monkeypatch.setattr(P, "RULES", "another")
    assert "no writer model" in run.run(last="questions")["steps"]["questions"]["failed"]


def test_only_a_probe_cut_off_on_a_busy_machine_is_asked_again(run, monkeypatch):
    busy = {"reason": "time budget of 600 s spent without an accepted exit", "load": [90.0, 20.0]}
    assert S.overloaded(busy) and not S.overloaded({**busy, "load": [32.0, 30.0]})
    assert not S.overloaded({**busy, "reason": "step budget of 16 model calls spent"})
    monkeypatch.setattr(S.os, "getloadavg", lambda: (3.0, 3.0, 3.0))
    run.run()
    path = run.work / "loop-neo4j.json"
    held = json.loads(path.read_text())
    cut = held["rows"][0]["case_id"]
    held["rows"][0] |= {**busy, "status": "insufficient", "ids": [], "sets": []}
    path.write_text(json.dumps(held))
    others = held["rows"][1:]
    monkeypatch.setattr(S.os, "getloadavg", lambda: (90.0, 3.0, 3.0))
    with pytest.raises(S.StepFailed, match="the load is 90"):
        run.repeat()
    monkeypatch.setattr(S.os, "getloadavg", lambda: (3.0, 3.0, 3.0))
    assert run.repeat() == {"neo4j": [cut]}
    rows = json.loads(path.read_text())["rows"]
    assert rows[0]["first_try"]["reason"] == busy["reason"] and rows[0]["status"] == "answered" and rows[1:] == others
    scored = json.loads((run.work / "loop-neo4j.scored.json").read_text())["per_question"]
    assert next(p for p in scored if p["case_id"] == cut)["outcome"] == "right"
    assert run.repeat() == {}                                          # once only


def test_no_probe_touches_the_half_kept_for_step_15(run):
    run.run(last="questions")
    for q in json.loads((run.work / "probes.json").read_text()):
        assert all(CG.split_of("toy-boats", a) == "tuning" for a in CG.anchors_of(q))


def test_a_failure_stops_the_graph_and_later_steps_cannot_be_run_alone(run):
    run.writer = None
    report = run.run()
    assert not report["passed"] and not report["steps"]["questions"]["ok"] and "loop" not in report["steps"]
    with pytest.raises(S.StepFailed, match="run questions first"):
        run.run(first="loop")


def test_a_fault_of_ariadnes_is_reported_and_the_graph_stays_in(run, monkeypatch):
    monkeypatch.setattr(P, "scripted", lambda qs, *_, **__: {
        q["id"]: ["refused"] for q in qs if q["card_gen"]["kind"] == "answerable"})

    def crash(messages, tools):
        raise ZeroDivisionError("planted")
    run.model = crash
    monkeypatch.setattr("utils.agent.loop.drive", lambda *a, **k: crash(None, None))
    report = run.run()
    assert not report["steps"]["scripted"]["ok"] and not report["steps"]["loop"]["ok"]
    assert [k[:2] for k in report["steps"]["verdict"]["ariadne_failed"]] == ["P6", "P7"]
    assert report["promoted"] and not report["passed"]


def test_a_card_edited_by_hand_is_noticed(run):
    run.run(last="card")
    card = json.loads(run.card_path.read_text())
    card["entity_descriptions"] = {"nodes": {"Boat": "a boat"}}
    run.card_path.write_text(json.dumps(card))
    assert "card fix" in run.run(first="lint", last="lint")["steps"]["lint"]["failed"]


def test_code_changed_half_way_or_uncommitted_never_passes(run):
    run.run(last="lint")
    run.provenance = {"commit": "d", "code": "y", "dirty": False}
    report = run.run(first="load")
    assert [k[:2] for k in report["steps"]["verdict"]["ariadne_failed"]] == ["P8"]
    assert report["promoted"] and not report["passed"]
    run.provenance = {"commit": "d", "code": "y", "dirty": True}
    assert not run.run(first="verdict")["passed"]


# -- the rules every graph gets --------------------------------------------- #


def test_the_canonical_rules(built):
    canon, nodes, links = built
    boat = next(n for n in nodes if n["properties"].get("source_eid") == "old-5")
    assert re.fullmatch(r"NODE-\d+", boat["id"]) and boat["properties"]["source_id"] == 5
    assert boat["name"] == "Vessel 5" and "name" not in boat["properties"] and "at" not in boat["properties"]
    assert next(n for n in nodes if n["label"] == "Port")["name"].startswith("Harbour")
    assert {n["label"] for n in nodes} == {"Boat", "Port", "Log_Entry"}
    assert all(n["name"] == n["id"] for n in nodes if n["label"] == "Log_Entry")
    assert sum(e["type"] == "DocksAt" for e in links) == 82               # the repeats are kept
    notes = json.loads((canon / "manifest.json").read_text())["notes"]
    assert notes["tool_labels_left_out"] == {"_Viewer_": 1} and notes["links_left_out_with_them"] == 1
    assert notes["values_dropped"] == {"Boat.at": 80}


def test_a_label_with_no_naming_property_takes_one_that_is_unique():
    def names(*rows: dict[str, Any]) -> list[str]:
        g = X.SourceGraph([X.SourceNode(str(i), ("Host",), r) for i, r in enumerate(rows)], [])
        return [n["name"] for n in X.normalise(g).nodes]
    assert names({"address": "10.0.0.1", "zone": "a"}, {"address": "10.0.0.2", "zone": "a"}) == ["10.0.0.1", "10.0.0.2"]
    assert names({"userId": 7, "zone": "a"}, {"userId": 9, "zone": "a"}) == ["7", "9"]
    assert names({"orderID": "a1", "shipName": "Al"}, {"orderID": "a2", "shipName": "Al"}) == ["a1", "a2"]
    assert names({"orderID": "a1", "companyName": "Al"}, {"orderID": "a2", "companyName": "Bo"}) == ["Al", "Bo"]
    assert names({"zone": "a"}, {"zone": "a"}) == ["NODE-1", "NODE-2"]
    assert names({"note": "x" * 90}, {"note": "y" * 90}) == ["NODE-1", "NODE-2"]


def test_the_shipped_loader_accepts_the_files(built, tmp_path):
    from utils.graph_loader.config import LoaderConfig
    from utils.graph_loader.loader import load_backend
    from utils.graph_loader.stores.memory import MemoryGraphStore

    card = build_card(built[0])
    (tmp_path / "source_cards").mkdir()
    (tmp_path / "source_cards" / "toy-boats.json").write_text(json.dumps(card))
    for b in S.BACKENDS:
        r = load_backend(dataset="toy-boats", backend=b, config=LoaderConfig(data_dir=tmp_path),
                         store_factory=lambda *_: MemoryGraphStore(), check_reachability=False)
        assert r.success, r.error


def test_names_that_would_merge_are_refused():
    def two(a: str, b: str) -> X.SourceGraph:
        n = [X.SourceNode("1", ("A",), {}), X.SourceNode("2", ("A",), {})]
        return X.SourceGraph(n, [X.SourceLink(a, "1", "2", {}), X.SourceLink(b, "1", "2", {})])
    with pytest.raises(X.SourceError, match="both become"):
        X.normalise(two("goes to", "goes-to"))
    with pytest.raises(X.SourceError, match="stored as 'GOES_TO' in Gremlin"):
        X.normalise(two("goesTo", "GOES_TO"))


def test_card_types_come_from_the_data(built):
    props = build_card(built[0])["node_properties"]["Boat"]
    assert {k: v["type"] for k, v in props.items()} == {
        "id": "string", "name": "string", "source_id": "integer", "source_eid": "string", "built": "date",
        "tags": "array", "length": "number", "other_labels": "array"}
    assert props["tags"]["optional"] and not props["built"]["optional"]


# -- the card check --------------------------------------------------------- #


def test_lint_finds_each_kind_of_wrong_card(built):
    canon, nodes, links = built
    card = build_card(canon)
    clean = lint_card(card, nodes, links)
    assert clean["errors"] == []
    assert "40 of 40 Log_Entry nodes have no readable name" in clean["warnings"]
    assert "no node has a description" in clean["warnings"]

    def errors(change) -> list[str]:
        c = copy.deepcopy(card)
        change(c)
        return lint_card(c, nodes, links)["errors"]

    assert errors(lambda c: c["node_labels"].append("Ghost")) == ["label on the card but not in the graph: Ghost"]
    assert errors(lambda c: c["relationship_types"].remove("wrote")) == ["link type in the graph but not on the card: wrote"]
    assert errors(lambda c: c["node_properties"]["Port"].pop("name")) == ["Port property in the graph but not on the card: name"]
    assert errors(lambda c: c["safety"]["allowed_edge_patterns"].pop("TOWED")) == ["link type TOWED has no direction on the card"]
    assert "cannot be written" in " ".join(errors(lambda c: c["node_labels"].append("Log Entry")))
    assert "are one in Gremlin" in " ".join(errors(lambda c: c["relationship_types"].append("docksAt")))
    assert lint_card(card, [*nodes, nodes[0]], links)["errors"] == [f"id used twice: {nodes[0]['id']}"]


# -- B2: planted faults ----------------------------------------------------- #


def _fault_missing_node(ns, es):
    ns.pop()


def _fault_changed_value(ns, es):
    next(n for n in ns if n["label"] == "Boat")["properties"]["length"] = 1234.5


def _fault_dropped_repeat(ns, es):
    es.remove(next(e for e in es if e["type"] == "DocksAt" and e["properties"] == {"since": 1991}))


def _fault_reversed_link(ns, es):
    e = next(e for e in es if e["type"] == "TOWED")
    e["source_id"], e["target_id"] = e["target_id"], e["source_id"]


def _fault_link_name(ns, es):
    next(e for e in es if e["type"] == "wrote")["type"] = "TOWED"


@pytest.mark.parametrize(("fault", "found"), [
    (_fault_missing_node, {"nodes_missing"}), (_fault_changed_value, {"properties_differ"}),
    (_fault_dropped_repeat, {"links_missing"}), (_fault_reversed_link, {"links_missing", "links_extra"}),
    (_fault_link_name, {"links_missing", "links_extra"})])
def test_the_comparison_finds_each_planted_fault(built, fault, found):
    _, nodes, links = built
    want = C.canonical_snapshot(nodes, links)
    assert C.differences(want, C.canonical_snapshot(nodes, links))["same"]
    ns, es = copy.deepcopy(nodes), copy.deepcopy(links)
    fault(ns, es)
    got = C.differences(want, C.canonical_snapshot(ns, es))
    assert not got["same"] and {k for k, v in got["counts"].items() if v} == found


def test_a_fault_in_one_store_stops_the_graph(run):
    held = run.stores.load

    def load(b: str) -> dict[str, Any]:
        out = held(b)
        if b == "gremlin":
            run.stores.held[b][1].pop()
        return out
    run.stores.load = load
    report = run.run()
    assert report["steps"]["load"]["failed"].endswith("gremlin") and "catalog" not in report["steps"]


@pytest.mark.parametrize(("a", "b", "same"), [
    (1, 1.0, True), (True, 1, False), ("1", 1, False), (0.1 + 0.2, 0.3, True), (["a"], "a", False)])
def test_what_counts_as_the_same_value(a, b, same):
    assert C._same(C._plain(a), C._plain(b)) is same


# -- registration ----------------------------------------------------------- #


@pytest.mark.parametrize("change", [
    {"name": "attack"}, {"name": "Toy"}, {"group": "new"}, {"publish": "yes"}, {"exception": "for this graph"},
    {"stores": {"neo4j": "bolt://localhost:5456", "gremlin": "ws://localhost:2/gremlin"}},
    {"stores": {"neo4j": "bolt://localhost:1", "gremlin": "ws://localhost:6455/gremlin"}}])
def test_a_registration_that_could_do_harm_or_hide_an_exception_is_refused(change):
    with pytest.raises(RegistrationError):
        parse({**REG, **change})


def test_a_source_key_is_the_same_after_every_restore():
    a, b = "4:4f7c1cad-fdf9-4bef-b008-cda1ea5baabd:80", "4:d1c2ccae-1c92-4558-88ce-debeccffd2ff:80"
    assert property_graph.stable_key(a) == property_graph.stable_key(b) == "4:80"
    assert property_graph.stable_key("5:x:81") != property_graph.stable_key("5:x:80")


def test_every_try_stays_on_record(run):
    run.writer, w = None, run.writer
    run.run()
    run.writer = w
    run.run()
    tries = [json.loads(x) for x in (run.work / "attempts.jsonl").read_text().splitlines()]
    assert [(list(t["failed"]), t["passed"]) for t in tries] == [(["questions"], False), ([], True)]


def test_the_sheet_for_a_person_hides_the_verdict_and_agreement_is_counted(run):
    from utils.graph_loader.protocol import handcheck as H

    run.run()
    qs = json.loads((run.work / "probes.json").read_text())
    assert H.draw(qs) == H.draw(list(reversed(qs))) and len(set(H.draw(qs))) == 20
    kinds = {next(q for q in qs if q["id"] == i)["card_gen"]["kind"] for i in H.draw(qs)}
    assert kinds == {"answerable", "ambiguous", "insufficient", "out_of_coverage"}
    path = H.write(run.work, "toy-boats", run._records()[0])
    text = path.read_text()
    assert text.count("Your verdict") == 21 and "right_exit" not in text and "gold" not in text and "NODE-" in text
    with pytest.raises(FileExistsError):
        H.write(run.work, "toy-boats", [])
    scored = json.loads((run.work / "loop-neo4j.scored.json").read_text())
    ask = "Your verdict (right, wrong or unsure): "
    filled = text.replace(ask, ask + "right").replace(ask + "right", ask + "unsure", 1).replace(ask + "right", ask + "wrong", 1)
    got = H.agreement(filled, scored)
    assert (got["checked"], got["agree"], got["person_wrong_computer_right"], got["unsure"]) == (19, 18, 1, 1)
    assert H.agreement(text, scored)["blank"] == 20


# -- the ATT&CK pair: the same facts with links as objects ------------------ #


def test_links_as_objects_answer_the_same_questions_and_turn_back(run, tmp_path):
    """The second shape gets the first one's questions, and its scripted answers are the same."""
    g = source()
    # the first shape: public ids, and half of the links marked as facts of their own
    made = tmp_path / "made"
    made.mkdir()
    (made / "nodes.jsonl").write_text("".join(json.dumps(
        {"id": f"src:{n.key}", "label": n.labels[0], "labels": list(n.labels),
         "name": n.properties.get("name") or n.properties.get("portName"),
         "properties": {**{k: v for k, v in n.properties.items() if k != "at"}, "attack_id": f"{n.key.upper()}-REF"}}) + "\n"
        for n in g.nodes if n.key != "t"))
    (made / "relationships.jsonl").write_text("".join(json.dumps(
        {"id": k.key, "type": k.type, "source_id": f"src:{k.source}", "target_id": f"src:{k.target}",
         "properties": {**k.properties, "relationship_type": "own-word",
                        "stix_type": "derived" if k.type == "wrote" else "relationship"}}) + "\n"
        for k in g.links if k.source != "t"))

    def graph(name: str, fmt: str, **more: Any) -> S.Run:
        r = S.Run(parse({**REG, "name": name, "source": {"format": fmt, "location": str(made)}, **more}), run.data_dir,
                  MemoryStores(run.data_dir / "graphs" / name / "canonical"), writer=writer, judge=judge, provenance=run.provenance,
                  lookup_root=tmp_path, workers=4)
        r.run(last="scripted")
        return r
    a = graph("shape-links", "canonical")
    b = graph("shape-objects", "canonical-objects", probes_from="shape-links")
    ra, rb = (json.loads(r.report_path.read_text())["steps"] for r in (a, b))
    assert [e.get("failed") for e in (*ra.values(), *rb.values()) if not e["ok"]] == []
    assert ra["questions"]["sha256"] == rb["questions"]["sha256"] and rb["scripted"]["questions"] >= 30

    # E1: the objects turned back are the links they came from
    ns, es = b._records()
    objects = {n["id"]: n for n in ns if n["label"] == "Relationship"}
    ends = {(e["source_id"], e["type"]): e["target_id"] for e in es if e["type"] in ("SOURCE_REF", "TARGET_REF")}
    back = sorted((o["properties"]["relationship_type"], ends[i, "SOURCE_REF"], ends[i, "TARGET_REF"],
                   o["properties"]["stix_relationship_type"]) for i, o in objects.items())
    back += sorted((e["type"], e["source_id"], e["target_id"], e["properties"]["relationship_type"]) for e in es
                   if e["type"] not in ("SOURCE_REF", "TARGET_REF"))
    want = [(e["type"], e["source_id"], e["target_id"], e["properties"]["relationship_type"]) for e in a._records()[1]]
    assert sorted(back) == sorted(want) and len(objects) == 152


def test_wording_for_cards_without_the_field_is_unchanged():
    """B3: ATT&CK's and CAPEC's cards do not have ``audience``; what they send the writer is pinned here."""
    slot = CG.Slot("d", "Group", "USES", "out", "Technique")
    sent = [CG.SYS_QUESTION, CG.SYS_REWORD, CG.SYS_DESCRIBE,
            *(r for t in CG.TIERS for r in CG.question_rules({"dataset": "d"}, slot, "G1", t))]
    assert hashlib.sha256("\n".join(sent).encode()).hexdigest() == PINNED


def test_link_kinds_are_drawn_evenly():
    class F:
        def __init__(self, r: str, d: str, n: str) -> None:
            self.rel_type, self.direction, self.neighbour_label = r, d, n

    class Reg:
        def label_facets(self, label: str, dataset: str | None = None) -> list[F]:
            return [F("MANY", "out", f"L{i}") for i in range(30)] + [F("ONE", "out", "L0"), F("TWO", "in", "L1")]
    got = P.draw_slots({"dataset": "x", "node_labels": ["A"]}, Reg(), n=4)
    assert {s.rel for s in got} == {"MANY", "ONE", "TWO"} and len(got) == 4


def test_the_graphs_held_out_for_step_15_are_refused_until_its_switch_is_set(monkeypatch):
    from scripts import new_graph
    from utils.graph_loader.protocol import registration as reg

    files = sorted(new_graph.REGISTRATIONS.glob("*.yaml"))
    held = [r for r in (reg.load(p, listing=True) for p in files) if r.held_out]
    assert [r.name for r in held] == ["openstreetmap", "twitter-trolls"]
    dumps = [reg.load(p, listing=True).source_location for p in files]
    monkeypatch.delenv(reg.HELD_OUT_SWITCH, raising=False)
    monkeypatch.setattr(new_graph, "provenance", lambda: {"commit": "c", "code": "c", "dirty": False})
    monkeypatch.setattr(new_graph.subprocess, "run", lambda *a, **k: pytest.fail("a command ran for a closed graph"))
    for r in held:
        assert dumps.count(r.source_location) == 1          # nor is its dump open under another name
        for command in (["run", r.name], ["run", r.name, "--draft", "--to", "register"], ["up", r.name]):
            with pytest.raises(reg.RegistrationError, match="held out for Step 15"):
                new_graph.main(command)
        monkeypatch.setenv(reg.HELD_OUT_SWITCH, "open")
        assert reg.load(new_graph.registration_file(r.name)).name == r.name
        monkeypatch.delenv(reg.HELD_OUT_SWITCH)


def test_a_private_graph_is_registered_outside_git_and_reported_by_totals_only(tmp_path, monkeypatch, capsys):
    import subprocess

    from scripts import new_graph

    assert not list(new_graph.REGISTRATIONS.glob("private-*"))
    where = new_graph.registration_file("private-7")
    assert subprocess.run(["git", "check-ignore", "-q", str(where)], cwd=new_graph.REPO, check=False).returncode == 0
    monkeypatch.setattr(new_graph, "DATA", tmp_path)
    monkeypatch.setattr(new_graph, "REGISTRATIONS", tmp_path / "none")
    where = new_graph.registration_file("private-7")
    where.parent.mkdir(parents=True)
    where.write_text(yaml.safe_dump({"name": "private-7", "group": "format-seen", "licence": "x", "publish": True,
                                     "source": {"format": "canonical", "location": "real-place"},
                                     "stores": {"neo4j": "bolt://localhost:5999", "gremlin": "ws://localhost:6999/g"}}))
    work = tmp_path / "reports" / "private-7"
    work.mkdir(parents=True)
    (work / "report.json").write_text(json.dumps({"steps": {
        "register": {"counts": {"nodes": 12, "relationships": 34}}, "card": {"link_kinds": 56}}}))
    (work / "attempts.jsonl").write_text(json.dumps({"code": {"dirty": False}, "failed": {"load": "SecretKind differs"},
                                                     "passed": False, "promoted": False, "ariadne_failed": []}) + "\n")
    new_graph.main(["report"])
    out = capsys.readouterr().out
    assert "| private-7 | format-seen | 12 | 34 | — |" in out
    assert "SecretKind" not in out and "real-place" not in out and "56" not in out


def test_the_answer_v11_refused_can_be_scored_as_if_the_rule_were_off(tmp_path):
    from utils.agent.contracts import AgentRequest
    from utils.agent.handles import HandleStore
    from utils.agent.log import RunLog
    from utils.agent.loop import start
    from utils.graph_loader.protocol.steps import without_v11

    path = tmp_path / "run.sqlite"
    with RunLog(path, commit="c") as log:
        rid = start(log, AgentRequest(question="Who?", graph="toy"))
        handles = HandleStore(path, rid)
        one, two = handles.put("Person", ["p2"]), handles.put("Person", ["p3"])
        for n, (ok, rule, h) in enumerate(((False, "V4", two), (False, "V11", one), (True, "V11", two))):
            log.append(rid, "model_call", {"tool_calls": [{"id": f"f{n}", "name": "finish", "arguments": {
                "answer": f"text {n}", "handles": [h.handle]}}]})
            log.append(rid, "validator", {"call_id": f"f{n}", "ok": ok, "rule": rule, "detail": ""})
            if n == 0:
                assert without_v11(log.events(rid), handles) is None
        got = without_v11(log.events(rid), handles)
        handles.close()
    assert (got["status"], got["answer_text"], got["ids"]) == ("answered", "text 1", ["P2"])


def test_a_run_with_v11_says_so_and_keeps_within_its_slots(monkeypatch):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    from scripts import new_graph

    assert new_graph.way_check() is False
    monkeypatch.setenv("ARIADNE_AGENT_V11", "on")
    assert new_graph.provenance()["v11"] is True
    now, most, lock = [0], [0], threading.Lock()

    class Model:
        served_model = "m/1"

        def __call__(self, messages, tools):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            time.sleep(0.02)
            with lock:
                now[0] -= 1

    model = new_graph.Slots(Model(), 3)
    with ThreadPoolExecutor(12) as ex:
        list(ex.map(lambda _: model([], []), range(24)))
    assert (model.served_model, most[0]) == ("m/1", 3)
