"""The answer validator against its rules (docs/era-2-expansion/agent-loop.md § 4: V1-V9).

Era 2 Step 11, Phase D. The loop, the real tools and a scripted model over the invented graph
of ``test_tools``; no model server, no graph store.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from utils.agent import errors as E
from utils.agent import loop as L
from utils.agent.catalog import catalog_for
from utils.agent.contracts import AgentRequest, Budget
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel
from utils.agent.tools import build_toolbox
from utils.agent.validator import Validator


def _held(text: str) -> tuple[str, ...]:
    return tuple(t for t in re.findall(r"[a-z]\d+", text) if t in TT.NODES)


@pytest.fixture
def run(tmp_path):
    opened: list[Any] = []
    n = [0]

    def go(question, steps, *, stop_rule=None, decide=None, check=None):
        n[0] += 1
        path = tmp_path / f"v{n[0]}.sqlite"
        log = RunLog(path, commit="c")
        rid = L.start(log, AgentRequest(question=question, graph="toy", budget=Budget(steps=8, seconds=60)))
        handles = HandleStore(path, rid)
        opened.extend([log, handles])
        box, tools = build_toolbox(catalog_for(TT.CARD), TT.MemoryBackend(), handles, name_dataset="")
        kw = {} if stop_rule is None else {"stop_rule": stop_rule}
        v = check or Validator(tools.catalog, held_ids=_held, decide=decide, **kw)
        env = L.drive(log, rid, ScriptedModel(steps), L.Session(box=box, handles=handles, check=v,
                                                                stop_rule=v.stop_rule))
        verdicts = [e.payload for e in log.events(rid) if e.type == "validator"]
        results = [e.payload for e in log.events(rid) if e.type == "tool_result"]
        return env, verdicts, results

    yield go
    for o in opened:
        o.close()


CITY_Q = "Which cities does p1 live in?"
TO_CITY = [("expand", {"from": ["p1"], "relation": "livesIn", "direction": "out"})]        # set:1, a City
TO_PEOPLE = [("expand", {"from": ["p1"], "relation": "knows", "direction": "out"})]        # set:1, a Person


def fin(handles, answer="Here they are.", **kw):
    return [("finish", {"answer": answer, "handles": handles, **kw})]


def test_stop_rule_model_checks_handles_only(run):
    # a wrong kind and an id outside the cited set: only the validator would refuse these
    env, verdicts, _ = run(CITY_Q, [TO_PEOPLE, fin(["set:1"], "It is c2.")], stop_rule="model")
    assert env.status == "answered" and verdicts == [
        {"call_id": "c1_0", "ok": True, "rule": "V2", "detail": "", "status": "answered", "stop_rule": "model"}]
    env2, verdicts2, _ = run(CITY_Q, [TO_PEOPLE, fin(["set:4"]), fin(["set:1"])], stop_rule="model")
    assert [v["ok"] for v in verdicts2] == [False, True] and env2.status == "answered"


def test_stop_rule_validator_is_default(run):
    assert Validator(catalog_for(TT.CARD)).stop_rule == "validator"
    env, verdicts, _ = run(CITY_Q, [TO_PEOPLE, fin(["set:1"]), "stop"])
    assert env.status == "insufficient" and verdicts[0]["rule"] == "V5" and verdicts[0]["stop_rule"] == "validator"
    with pytest.raises(ValueError):
        Validator(catalog_for(TT.CARD), stop_rule="whatever")


def test_unknown_handle_refused(run):
    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:1", "set:7"]), fin(["set:1"])])
    refusal = results[1]["content"]
    assert env.status == "answered" and [v["rule"] for v in verdicts] == ["V2", "V5"]
    assert E.is_refusal(refusal) and "set:7" in refusal["detail"] and "set:1" in refusal["fix"]


def test_empty_set_refused(run, tmp_path):
    def empty_then_validate(request, args, events, handles):
        if "set:2" not in handles.handles():
            handles.put("City", [], origin={"tool": "filter"})          # an empty set nothing explains
        return Validator(catalog_for(TT.CARD), held_ids=_held)(request, args, events, handles)

    empty_then_validate.stop_rule = "validator"  # type: ignore[attr-defined]
    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:2"]), fin(["set:1"])], check=empty_then_validate)
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V3"), (True, "V5")]
    assert "no member" in results[1]["content"]["detail"] and env.status == "answered"


def test_set_operation_empty_is_explained(run):
    steps = [TO_CITY, [("expand", {"from": ["p2"], "relation": "livesIn", "direction": "out"})],
             [("set_op", {"op": "intersect", "a": "set:1", "b": "set:2"})], fin(["set:3"], "None in both.")]
    env, verdicts, _ = run("Which cities do both p1 and p2 live in?", steps)
    assert env.status == "answered" and env.answer.sets[0].total == 0 and verdicts[-1]["ok"]


def test_no_handles_needs_an_explained_empty(run):
    env, verdicts, results = run(CITY_Q, [fin([], "There are none."), "stop"])
    assert env.status == "insufficient" and "stopped without an exit" in env.reason
    assert verdicts[0] == {"call_id": "c0_0", "ok": False, "rule": "V3", "status": "answered", "stop_rule": "validator",
                           "detail": "the answer cites no set, and the store has not said that anything is empty"}
    assert "not_expressible" in results[0]["content"]["fix"]
    # p4 lives nowhere: the store says so, and then citing nothing is an honest "insufficient"
    nowhere = [("expand", {"from": ["p4"], "relation": "livesIn", "direction": "out"})]
    env2, verdicts2, results2 = run("Which cities does p4 live in?", [nowhere, fin([], "p4 lives in no city.")])
    assert results2[0]["content"]["code"] == "empty"
    assert env2.status == "insufficient" and "p4 lives in no city." in env2.reason
    assert results2[0]["content"]["detail"] in env2.reason and verdicts2[0]["status"] == "insufficient"


def test_written_id_outside_cited_sets_refused(run):
    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:1"], "p1 lives in c2."), fin(["set:1"], "p1 lives in c1.")])
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V4"), (True, "V5")]
    assert "['c2']" in results[1]["content"]["detail"] and env.status == "answered"


def test_anchor_id_may_be_written(run):
    # p1 is in the question and was the start; p3 was described; neither is in the cited set
    steps = [TO_CITY, [("describe", {"target": "p3"})], fin(["set:1"], "p1 lives in c1, as p3 does.")]
    env, verdicts, _ = run(CITY_Q, steps)
    assert env.status == "answered" and verdicts[-1]["ok"]


def test_id_inside_a_read_value_may_be_written(run, monkeypatch):
    # p1's code names another entity: quoting what was read is not a claim of the answer's own
    monkeypatch.setattr(TT, "PROPS", dict(TT.PROPS) | {"p1": dict(TT.PROPS["p1"]) | {"code": "see c2 for more"}})
    quoted = fin(["set:1"], "Its code says: see c2 for more.")
    env, verdicts, _ = run(CITY_Q, [TO_CITY, [("describe", {"target": "p1"})], quoted])
    assert env.status == "answered" and verdicts[-1]["ok"]
    env2, verdicts2, _ = run(CITY_Q, [TO_CITY, quoted, "stop"])            # never read: refused
    assert verdicts2[0]["rule"] == "V4" and env2.status == "insufficient"


def test_invented_identifier_refused(run):
    # ZX-77 is not an id of this graph, and neither the question nor any tool result showed it
    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:1"], "It is ZX-77."), fin(["set:1"], "It is c1 Oslo.")])
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V4"), (True, "V5")]
    assert "ZX-77" in results[1]["content"]["detail"] and env.status == "answered"
    # the same token, when the question itself wrote it, is not the answer's invention
    env2, verdicts2, _ = run("Which cities does p1 live in, per report ZX-77?", [TO_CITY, fin(["set:1"], "Per ZX-77: c1.")])
    assert env2.status == "answered" and verdicts2[0]["ok"]


def test_stated_value_must_match_a_read(run):
    q = "How old is p1?"
    read = [("describe", {"target": "p1"})]
    resolve = [("expand", {"from": ["c1"], "relation": "livesIn", "direction": "in"})]     # set:1, people of c1
    wrong = fin(["set:1"], "p1 is 40.", values=[{"id": "p1", "property": "age", "value": 40}])
    right = fin(["set:1"], "p1 is 41.", values=[{"id": "p1", "property": "age", "value": "41"}])
    env, verdicts, results = run(q, [resolve, read, wrong, right])
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V4"), (True, "V5")]
    assert "this run read 41" in results[2]["content"]["detail"]
    assert env.status == "answered" and [v.model_dump() for v in env.answer.values] == [
        {"id": "p1", "property": "age", "value": 41}]
    # a value never read is refused too
    env2, verdicts2, results2 = run(q, [resolve, right, "stop"])
    assert verdicts2[0]["rule"] == "V4" and "nothing read" in results2[1]["content"]["detail"]
    # a list value compares as a set
    tags = fin(["set:1"], "Tags.", values=[{"id": "p1", "property": "tags", "value": ["blue", "red"]}])
    assert run(q, [resolve, read, tags])[0].status == "answered"


def test_wrong_kind_refused(run):
    env, verdicts, results = run(CITY_Q, [TO_PEOPLE, fin(["set:1"]), TO_CITY, fin(["set:2"])])
    refusal = results[1]["content"]
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(False, "V5"), (True, "V5")]
    assert "['City']" in refusal["detail"] and "['Person']" in refusal["detail"] and "to_label" in refusal["fix"]
    assert env.status == "answered" and env.answer.sets[0].kind == "City"


def test_no_kind_word_passes(run):
    env, verdicts, _ = run("Who does p1 know?", [TO_PEOPLE, fin(["set:1"])])
    assert env.status == "answered" and verdicts == [
        {"call_id": "c1_0", "ok": True, "rule": "V5", "detail": "", "status": "answered", "stop_rule": "validator"}]
    # the kind the question starts from is not an asked kind
    q = "Which other person does the person Ann know?"
    env2, _, _ = run(q, [[("resolve_entity", {"text": "Ann", "label": "Person"})], TO_CITY, fin(["set:1"])])
    assert env2.status in ("answered", "insufficient")       # no name index in this test: either way, not V5
    v = Validator(catalog_for(TT.CARD))
    from utils.agent.validator import _Facts

    facts = _Facts([])
    facts.own_kinds.add("Person")
    assert v.asked(q, facts) == set() and v.asked(CITY_Q, facts) == {"City"}


def test_narrower_kind_passes(run, monkeypatch):
    # the card has a kind whose name holds the asked kind's words: a "city" answered with "port cities"
    card = dict(TT.CARD)
    card["entities"] = TT.CARD["entities"] + [{"label": "PortCity", "key": "name", "properties": {"name": "str"}}]
    card["relations"] = TT.CARD["relations"] + [{"label": "sailsFrom", "subj_label": "Person", "obj_label": "PortCity",
                                                 "properties": {}}]
    monkeypatch.setattr(TT, "CARD", card)
    monkeypatch.setattr(TT, "NODES", dict(TT.NODES) | {"h1": ("PortCity", "Bergen")})
    monkeypatch.setattr(TT, "EDGES", list(TT.EDGES) + [("p1", "sailsFrom", "h1")])
    steps = [[("expand", {"from": ["p1"], "relation": "sailsFrom", "direction": "out"})], fin(["set:1"])]
    env, verdicts, _ = run("Which cities does p1 sail from?", steps)
    assert env.answer.sets[0].kind == "PortCity" and env.status == "answered" and verdicts[0]["ok"]


def test_value_answer_passes(run):
    # the question writes a kind, but the answer is a value the run read, not a set
    steps = [TO_PEOPLE, [("describe", {"target": "p1"})],
             fin(["set:1"], "No: p1 is a person, aged 41.", values=[{"id": "p1", "property": "age", "value": 41}])]
    env, verdicts, _ = run("Is p1 a city, and how old is it?", steps)
    assert env.status == "answered" and verdicts[0]["ok"]
    # without the value, the same finish is a set answer of the wrong kind
    env2, verdicts2, _ = run("Is p1 a city, and how old is it?", steps[:2] + [fin(["set:1"]), "stop"])
    assert verdicts2[0]["rule"] == "V5" and env2.status == "insufficient"


def test_unknown_kind_passes(run):
    # a union of people and cities holds a city: the asked kind is among what it returns
    steps = [TO_PEOPLE, TO_CITY, [("set_op", {"op": "union", "a": "set:1", "b": "set:2"})], fin(["set:3"])]
    env, verdicts, _ = run(CITY_Q, steps)
    assert env.status == "answered" and verdicts[-1]["ok"]

    # a set whose labels no view showed is no evidence
    def blind(request, args, events, handles):
        if "set:2" not in handles.handles():
            handles.put("mixed", ["p2", "p3"], origin={"tool": "elsewhere"})
        return Validator(catalog_for(TT.CARD), held_ids=_held)(request, args, events, handles)

    blind.stop_rule = "validator"  # type: ignore[attr-defined]
    assert run(CITY_Q, [TO_PEOPLE, fin(["set:2"])], check=blind)[0].status == "answered"


def test_verdict_logged_with_rule(run):
    _, verdicts, _ = run(CITY_Q, [TO_CITY, fin(["set:3"]), fin(["set:1"], "It is c2."), fin(["set:1"])])
    assert [(v["call_id"], v["ok"], v["rule"]) for v in verdicts] == [
        ("c1_0", False, "V2"), ("c2_0", False, "V4"), ("c3_0", True, "V5")]
    assert all(set(v) == {"call_id", "ok", "rule", "detail", "status", "stop_rule"} for v in verdicts)


def test_refusal_names_rule_and_fix(run):
    steps = [TO_PEOPLE, fin(["set:5"]), fin([]), fin(["set:1"], "It is c2."), fin(["set:1"]), "stop"]
    _, verdicts, results = run(CITY_Q, steps)
    refusals = [r["content"] for r in results if r["name"] == "finish"]
    assert [r["rule"] for r in refusals] == ["V2", "V3", "V4", "V5"] == [v["rule"] for v in verdicts]
    assert all(E.is_refusal(r) and r["fix"] and r["code"] == "invalid_request" for r in refusals)


def test_decision_can_only_send_back(run):
    asked = []

    def no(request, args, records):
        asked.append([r.handle for r in records])
        return False

    env, verdicts, results = run(CITY_Q, [TO_CITY, fin(["set:1"]), "stop"], stop_rule="validator+decision", decide=no)
    assert asked == [["set:1"]] and verdicts[0]["rule"] == "V7" and not verdicts[0]["ok"]
    assert results[1]["content"]["rule"] == "V7" and env.status == "insufficient"
    # a "yes" cannot accept what the rules refused: the decision is not even asked
    asked.clear()
    env2, verdicts2, _ = run(CITY_Q, [TO_PEOPLE, fin(["set:1"]), "stop"], stop_rule="validator+decision",
                             decide=lambda *a: asked.append("called") or True)
    assert asked == [] and verdicts2[0]["rule"] == "V5" and env2.status == "insufficient"
    # under the plain validator rule the decision model is never asked
    run(CITY_Q, [TO_CITY, fin(["set:1"])], stop_rule="validator", decide=lambda *a: asked.append("called"))
    assert asked == []


def test_no_decision_model_does_nothing(run):
    env, verdicts, _ = run(CITY_Q, [TO_CITY, fin(["set:1"])], stop_rule="validator+decision")
    assert env.status == "answered" and verdicts[0]["rule"] == "V5" and verdicts[0]["stop_rule"] == "validator+decision"


def test_validator_calls_no_model(run, monkeypatch):
    import socket

    def no_network(*a, **kw):
        raise AssertionError("the validator opened a connection")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    steps = [TO_CITY, [("describe", {"target": "p1"})], fin(["set:9"]), fin([]), fin(["set:1"], "It is c2."),
             fin(["set:1"], "c1.", values=[{"id": "p1", "property": "age", "value": 41}])]
    env, verdicts, _ = run(CITY_Q, steps)
    assert env.status == "answered" and [v["rule"] for v in verdicts] == ["V2", "V3", "V4", "V5"]


# -- V9: an explained emptiness is not answered around ---------------------- #

DI = [("resolve_entity", {"text": "Di", "label": "Person"})]                               # set:1, p4
BO_KNOWS = [("expand", {"from": ["p2"], "relation": "knows", "direction": "out"})]         # set:1, p3
THEY_KNOW = [("expand", {"from": "set:1", "relation": "knows", "direction": "out"})]       # p3 knows nobody
KNOW_THEM = [("expand", {"from": "set:1", "relation": "knows", "direction": "in"})]        # set:2, p2
AROUND = [("expand", {"from": "set:2", "relation": "knows", "direction": "out"})]          # set:3, p3


def test_start_only_after_an_empty_is_insufficient(run):
    nowhere = [("expand", {"from": "set:1", "relation": "livesIn", "direction": "out"})]
    env, verdicts, results = run("Where does Di live?", [DI, nowhere, fin(["set:1"], "None: Di lives nowhere.")])
    assert results[1]["content"]["code"] == "empty"
    assert env.status == "insufficient" and env.answer is None and "None: Di lives nowhere." in env.reason
    assert (verdicts[-1]["ok"], verdicts[-1]["rule"], verdicts[-1]["status"]) == (True, "V9", "insufficient")
    assert [(s.handle, s.ids) for s in env.related] == [("set:1", ["p4"])]


def test_an_explained_emptiness_is_read_before_the_kind(run):
    # the question asks for cities, the store has none, and the finish cites only the person it started from:
    # V5 would refuse the kind and send the run looking for some other city to cite
    nowhere = [("expand", {"from": "set:1", "relation": "livesIn", "direction": "out"})]
    env, verdicts, _ = run("Which cities does Di live in?", [DI, nowhere, fin(["set:1"], "None: Di lives nowhere.")])
    assert env.status == "insufficient" and env.answer is None and [s.ids for s in env.related] == [["p4"]]
    assert [(v["ok"], v["rule"]) for v in verdicts] == [(True, "V9")]
    # with nothing explained as empty, the same finish is still a wrong kind
    env2, verdicts2, _ = run("Which cities does Di live in?", [DI, fin(["set:1"], "Di."), "stop"])
    assert [(v["ok"], v["rule"]) for v in verdicts2] == [(False, "V5")] and env2.status == "insufficient"


def test_start_only_without_an_empty_is_an_answer(run):
    env, verdicts, _ = run("Is there someone called Di?", [DI, fin(["set:1"], "Yes.")])
    assert env.status == "answered" and verdicts[-1]["rule"] == "V5" and env.related == []


def test_same_link_reached_another_way_is_insufficient(run):
    steps = [BO_KNOWS, THEY_KNOW, KNOW_THEM, AROUND, fin(["set:2", "set:3"], "Nobody directly; through p2, p3.")]
    env, verdicts, results = run("Who do the friends of p2 know?", steps)
    assert results[1]["content"]["code"] == "empty"
    assert env.status == "insufficient" and env.answer is None and env.citations == []
    assert verdicts[-1]["rule"] == "V9" and "set:3 was reached through ['set:2']" in verdicts[-1]["detail"]
    assert [s.handle for s in env.related] == ["set:2", "set:3"] and "related" in env.reason


def test_a_step_the_question_names_is_not_a_way_around(run):
    steps = [BO_KNOWS, THEY_KNOW, KNOW_THEM, AROUND, fin(["set:3"], "p3.")]
    env, verdicts, _ = run("Which persons do the persons who know them know?", steps)
    assert env.status == "answered" and verdicts[-1]["rule"] == "V5"


def test_a_second_try_from_the_same_set_is_an_answer(run):
    # the first direction was empty and the other one answers: a correction, not a way around
    env, verdicts, _ = run("Who knows the friends of p2?", [BO_KNOWS, THEY_KNOW, KNOW_THEM, fin(["set:2"], "p2.")])
    assert env.status == "answered" and verdicts[-1]["rule"] == "V5"


def test_stop_rule_model_does_not_apply_v9(run):
    steps = [BO_KNOWS, THEY_KNOW, KNOW_THEM, AROUND, fin(["set:3"], "p3.")]
    env, _, _ = run("Who do the friends of p2 know?", steps, stop_rule="model")
    assert env.status == "answered"


def test_v9_can_be_switched_off_for_a_control(run, monkeypatch):
    monkeypatch.setenv("ARIADNE_AGENT_V9", "off")
    steps = [BO_KNOWS, THEY_KNOW, KNOW_THEM, AROUND, fin(["set:2", "set:3"], "Nobody directly; through p2, p3.")]
    env, _, _ = run("Who do the friends of p2 know?", steps)
    assert env.status == "answered"
