"""The model's own queries over two graphs, and the tables of the added test, on invented graphs and with a scripted model."""

from __future__ import annotations

import json
from typing import Any

import pytest

from scripts import era2_step15 as R
from utils.agent import loop as L
from utils.agent import prompt as P
from utils.agent.catalog import catalog_for
from utils.agent.contracts import AgentRequest, Budget
from utils.agent.log import RunLog
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel
from utils.agent.tests.test_loop_route import KEY, LIB_CARD, _lib_backend
from utils.study import analysis
from utils.study import layouts as Y
from utils.study import reading as RD
from utils.study import score as S
from utils.study import tables as T
from utils.study import ways as W
from utils.study.guard import NotAllowed, check_gremlin
from utils.study.tests.test_score import IX, NODES, a_set, ids, row, table
from utils.study.tests.test_ways import Backend


class Store:
    """Answers each query with a table made beforehand and keeps what was sent with it."""

    def __init__(self, language: str, answers: dict[str, Any]) -> None:
        self.language, self.answers, self.sent = language, answers, []

    def run(self, query: str, lists: Any = None) -> T.Table:
        self.sent.append((query, lists))
        got = self.answers[query]
        if isinstance(got, Exception):
            raise got
        return T.Table(got[0], got[1])


CYPHER = {"people of c1": (["city", "who"], [["c1", "p1"], ["c1", "p3"]]), "none IN $set1": (["x"], []), "codes": (["code"], [["7"], ["8"], ["7"]]),
          "MATCH $set1 '$set2'": (["x"], [["p1"]]), "MATCH $set2": (["x"], [["p1"]])}
GREMLIN = {"g.V(set2)": (["id", "name"], [["b1", "Atlas"], ["b2", "Fables"]]), "g.V(set1)": (["x"], [])}


@pytest.fixture
def two(tmp_path, monkeypatch):
    for k in ("ARIADNE_AGENT_V11", "ARIADNE_AGENT_V9", "ARIADNE_AGENT_CLARIFY", "ARIADNE_UNTRUSTED_WRAP"):
        monkeypatch.delenv(k, raising=False)
    opened: list[Any] = []

    def go(steps: list[Any], question: str = "Which books are on the shelves of the people of c1?"):
        path = tmp_path / f"{len(opened)}.sqlite"
        log = RunLog(path, commit="c")
        rid = L.start(log, AgentRequest(question=question, graph=["toy", "lib"], budget=Budget(steps=12, seconds=60)))
        lib = _lib_backend()
        lib.id_props, lib.name = ("id",), "gremlin"
        stores = {"toy": Store("Cypher", CYPHER), "lib": Store("Gremlin", GREMLIN)}
        s, tables, close = W.open_free_graphs(
            {"toy": catalog_for(TT.CARD), "lib": catalog_for(LIB_CARD)}, {"toy": Backend(), "lib": lib}, path, rid, judge=None, question=question,
            name_datasets={"toy": "", "lib": ""}, stores=stores, keys_between=lambda a, b: [KEY] if {a, b} == {"toy", "lib"} else [])
        opened.extend([log.close, close])
        env = L.drive(log, rid, ScriptedModel(steps), s)
        return env, [e.payload["content"] for e in log.events(rid) if e.type == "tool_result"], s, tables, stores

    yield go
    for f in opened:
        f()


def cy(q: str, **kw: Any) -> list[Any]:
    return [("run_cypher", {"graph": "toy", "query": q, **kw})]


def gr(q: str, **kw: Any) -> list[Any]:
    return [("run_gremlin", {"graph": "lib", "query": q, **kw})]


JOIN = [("join", {"set": "set:1", "to_graph": "lib"})]
DONE = [("finish", {"answer": "These.", "handles": ["set:3"]})]


def test_two_languages_one_join_and_the_whole_result(two):
    env, results, s, tables, stores = two([cy("people of c1"), JOIN, gr("g.V(set2)"), DONE])
    assert env.status == "answered" and env.answer.sets[0].ids == ["b1", "b2"]
    # the join takes the people from the second column; the third call gets the shelves as a list, by name, not written out
    assert results[1]["matched"] == 2 and results[1]["in_a_query"] == ["id = 's7'", "id = 's8'"]
    assert stores["lib"].sent == [("g.V(set2)", {"set2": ["s7", "s8"]})] and stores["toy"].sent == [("people of c1", None)]
    assert [r["graph"] for r in results[:3]] == ["toy", "lib", "lib"] and tables.get("set:3").rows == GREMLIN["g.V(set2)"][1]
    assert s.handles.get("set:3").origin["lists"] == {"set2": 2}


def test_the_tools_are_the_look_ups_the_two_languages_and_ariadnes_join(two):
    from utils.agent.agent import open_graphs_session

    _, _, s, _, _ = two([cy("codes"), DONE, [("not_expressible", {"part": "x", "needs": "y"})]])
    specs = {t["function"]["name"]: t for t in L.specs_for(s.box, False, finish_spec=s.finish_spec)}
    assert list(specs) == [*W.LOOKUPS, "run_cypher", "run_gremlin", "join", "not_expressible", "finish"]
    assert all("graph" in t["function"]["parameters"]["required"] for n, t in specs.items() if n in W.LOOKUPS or n.startswith("run_"))
    a, _, close = open_graphs_session({"toy": catalog_for(TT.CARD), "lib": catalog_for(LIB_CARD)}, {"toy": Backend(), "lib": _lib_backend()},
                                      s.handles.path, "other", keys_between=lambda *x: [KEY], name_datasets={"toy": "", "lib": ""})
    close()
    theirs = {t["function"]["name"]: t for t in L.specs_for(a.box, False)}
    assert all(specs[n] == theirs[n] for n in (*W.LOOKUPS, "join"))
    # the prompt: both cards, both notes, both words on going over, and nothing about a typed tool
    for part in ("Graph toy.", "Graph lib.", W.CYPHER_NOTES.splitlines()[0], W.GREMLIN_NOTES.splitlines()[0], W.ANSWER_QUERY, P.RULES, "carry it over with join",
                 "$set3", "within(set3)"):
        assert part in s.system
    assert "expand" not in s.system and "about one graph" not in s.system and s.prompt_hash == P.prompt_hash(s.system)


def test_what_goes_wrong_is_said(two):
    _, r, _, _, stores = two([cy("people of c1"), gr("g.V(set1)"), [("run_cypher", {"graph": "lib", "query": "codes"})], cy("RETURN $set9"),
                              [("join", {"set": "set:1", "to_graph": "toy"})], [("describe", {"graph": "toy", "target": "set:1"})], cy("codes"),
                              [("join", {"set": "set:2", "to_graph": "lib"})], cy("MATCH $set2"), [("not_expressible", {"part": "x", "needs": "y"})]])
    assert r[1]["code"] == "empty" and "carry it over with join" in r[1]["warnings"][0]
    assert r[2]["code"] == "invalid_request" and "run_gremlin" in r[2]["fix"]
    assert "set:9" in r[3]["detail"] and "set:1" in r[3]["fix"] and not any("set9" in q for q, _ in stores["toy"].sent)
    assert not r[4]["ok"] and r[5]["columns"] == ["city", "who"] and r[5]["graph"] == "toy"
    assert r[7]["code"] == "empty" and "expand" not in r[7]["fix"]
    assert stores["toy"].sent[-1] == ("MATCH $set2", {"set2": ["7", "8"]})                       # no entries: its values, each once


def test_a_handle_is_read_only_where_it_is_one(two):
    env, r, _, _, stores = two([cy("people of c1"), cy("MATCH $set:1 '$set2'"), cy("none IN $set_1"), [("not_expressible", {"part": "x", "needs": "y"})]])
    assert stores["toy"].sent[1] == ("MATCH $set1 '$set2'", {"set1": ["c1"]}) and stores["toy"].sent[2][0] == "none IN $set1"
    assert r[1]["ok"] and r[2]["code"] == "empty"
    tool = W.QueryTool(Store("Gremlin", {}), Backend(), None, None, lists=type("H", (), {"handles": lambda self: []})())  # type: ignore[arg-type]
    assert tool._earlier("set1 = g.V().toList(); g.V(set1).has('x', 'set2') // set3") == ("set1 = g.V().toList(); g.V(set1).has('x', 'set2') // set3", {}, [], [])
    assert tool._earlier("g.V(set:4)")[3] == ["set:4"]


def test_a_bound_name_is_the_only_new_word_a_script_may_use():
    check_gremlin("g.V().has('id', within(set3))", {"set3"})
    for bad in ("g.V().has('id', within(set3))", "g.V().has('id', within(set4))"):
        with pytest.raises(NotAllowed):
            check_gremlin(bad, () if "set3" in bad else {"set3"})


def test_the_ways_of_the_main_run_have_no_lists(tmp_path):
    from utils.agent.handles import HandleStore

    h = HandleStore(tmp_path / "x", "r")
    plain, _ = W.open_way("free-cypher", catalog_for(TT.CARD), Backend(), h, judge=None, question="?", name_dataset="", store=Store("Cypher", CYPHER))
    lists, _ = W.open_way("free-cypher", catalog_for(TT.CARD), Backend(), h, judge=None, question="?", name_dataset="", store=Store("Cypher", CYPHER), lists=True)
    h.close()
    assert "set3 for" not in plain.system and "$set3" not in plain.system and "there are no parameters, and" in plain.system
    assert "$set3" in lists.system and "join" not in lists.system and "x.id IN $set3" in lists.system


def test_the_four_ways_and_their_layouts():
    assert set(Y.FOUR) < set(Y.CROSS_WAYS) and {Y.CROSS_WAYS[w] for w in Y.FOUR} == {"two-engines", "one-database"} and set(Y.CROSS_WAYS.values()) == set(Y.LAYOUTS)
    with pytest.raises(SystemExit):
        R.main(["run", "--cross", "--ways", "nonsense", "--seed", "1", "--questions", "x", "--graphs", "x", "--out", "x"])


# -- the tables -------------------------------------------------------------------------------------- #

A, B, C, D = "free-two-engines", "two-engines", "free-one-database", "one-database"


def runs(per: dict[str, list[Any]]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    rows = [{**r, "way": w, "id": f"q{n}", "repeat": 1, "seconds": 1.0, "tokens": 10} for w, rs in per.items() for n, r in enumerate(rs)]
    return rows, {f"q{n}": ids("bread:1", "bread:2", id=f"q{n}", links=5, fact=None) for n in range(len(per[A]))}


RIGHT, PART, BAD = row(a_set("bread:1", "bread:2")), row(a_set("bread:1")), row(a_set("bread:3"))


def test_the_mark_and_the_differences_between_the_four():
    rows, asked = runs({A: [RIGHT] * 5 + [PART] * 15, B: [RIGHT] * 20, C: [RIGHT] * 10 + [BAD] * 10, D: [RIGHT] * 20})
    got = S.report(rows, asked, {"d": IX})
    d = {(x["a"], x["b"], x["measure"]): x for x in got["main"]["differences"]}
    assert d[B, A, "right in all"]["difference"] == 0.75 and d[D, C, "exact"]["difference"] == 0.5 and d[A, C, "confidently_wrong"]["difference"] == 0.25
    assert got["main"]["needed"]["holds"] and got["main"]["needed"]["drawn"] == 20 and got["main"]["gates"]["G1"] is None
    level = S.report(*runs({A: [RIGHT] * 19 + [PART], B: [RIGHT] * 20}), {"d": IX})["main"]["needed"]
    assert level["difference"] > 0 and not level["holds"]                          # ahead, but the interval reaches 0


def test_the_second_reading_stands_beside_and_only_on_what_the_rule_called_a_miss():
    rows, asked = runs({A: [PART, BAD, RIGHT], B: [RIGHT, PART, RIGHT]})
    got = S.report(rows, asked, {"d": IX}, None, {f"{A}/1/q0": "exact", f"{B}/1/q1": "wrong"})
    again = got["after_second_reading"]
    assert got["main"] == S.report(rows, asked, {"d": IX})["main"] and got["main"]["ways"][A]["exact"] == pytest.approx(1 / 3)
    assert again["ways"][A]["exact"] == pytest.approx(2 / 3) == again["strict"]["ways"][A]["exact"] and again["ways"][B]["outcomes"] == {"exact": 2, "wrong": 1}
    assert again["unread"] == [f"{A}/1/q1"] and again["verdicts"] == {A: {"partly -> exact": 1}, B: {"partly -> wrong": 1}}
    with pytest.raises(ValueError, match="did not call"):
        S.report(rows, asked, {"d": IX}, None, {f"{A}/1/q9": "wrong"})
    text = "\n".join(analysis._needed({**got, "final": True}))
    assert "It does not hold" in text and "after the second reading" in text


def test_every_miss_goes_to_the_second_reader_without_its_way(tmp_path, monkeypatch):
    rows, asked = runs({A: [PART, row(table(["id"], ["bread:3"]), text="From set3, with join(set:3), as run_gremlin said.")], B: [RIGHT, BAD]})
    raw = {i: {**q, "question": "Which breads?"} for i, q in asked.items()}
    monkeypatch.setattr(R, "_scored", lambda a: (tmp_path, {"seed": 15}, raw, rows, {}))
    monkeypatch.setattr(R, "entries_of", lambda d, graphs, shown=False: RD.Shown(NODES, []))
    to, key, back = tmp_path / "to.json", tmp_path / "key.json", tmp_path / "back.json"
    files = ["--questions", "x", "--graphs", "x", "--out", "x", "--cross"]
    R.main(["export", "--missed", "--to", str(to), "--key", str(key), *files])
    d = json.loads(to.read_text())
    assert sorted(json.loads(key.read_text()).values()) == [f"{A}/1/q0", f"{A}/1/q1", f"{B}/1/q0", f"{B}/1/q1"] and "examples" in d and "how" in d
    said = to.read_text().lower()
    assert not any(x in said for x in ("free", "engines", "gremlin", "cypher", "ariadne", "set3", "set:3", "join("))
    assert all(i["choose"] == ["exact", "partly", "wrong"] and i["note"] == "" for i in d["items"])
    assert not any(x in said for x in ("control", "worse", "if you have to guess")) and len({frozenset(i) for i in d["items"]}) == 1      # nothing marks the exact one
    for i in d["items"]:
        i["verdict"] = "partly"
    to.write_text(json.dumps(d))
    R.main(["import", "--read-file", str(to), "--key", str(key), "--to", str(back)])
    assert S.report(rows, asked, {"d": IX}, None, json.loads(back.read_text()))["after_second_reading"]["unread"] == []


def test_a_long_result_is_shown_whole_to_the_second_reader():
    s = RD.Shown([{"id": f"n{i}", "label": "X", "name": f"N{i}"} for i in range(200)], [])
    r = {"ids": [f"n{i}" for i in range(200)]}
    assert len(s.result(r)["lines"]) == RD.SHOWN and len(s.result(r, RD.SHOWN_SECOND)["lines"]) == 200


def test_ten_exact_replies_of_each_way_are_drawn_with_the_seed_and_only_counted():
    rows, asked = runs({A: [RIGHT] * 25 + [PART] * 5, B: [RIGHT] * 4 + [BAD] * 26})
    scored = S.report(rows, asked, {"d": IX})["scored"]
    drawn = S.controls(scored, 15)
    assert drawn == S.controls(list(reversed(scored)), 15) != S.controls(scored, 16)
    assert sum(k.startswith(f"{A}/") for k in drawn) == 10 and sum(k.startswith(f"{B}/") for k in drawn) == 4      # what there is, up to ten
    by = {S.read_key(s): s["outcome"] for s in scored}
    assert {by[k] for k in drawn} == {"exact"}
    doubt = dict.fromkeys(drawn, "exact") | {next(k for k in sorted(drawn) if k.startswith(f"{A}/")): "partly"}
    with_, without = (S.report(rows, asked, {"d": IX}, None, x)["after_second_reading"] for x in (doubt, {}))
    assert with_["controls"] == {A: {"read": 10, "doubted": 1}, B: {"read": 4, "doubted": 0}}
    assert {k: v for k, v in with_.items() if k != "controls"} == {k: v for k, v in without.items() if k != "controls"}


def test_by_name_and_by_code():
    def kind(text: str, *own: str) -> str:
        return S.asked_by({"question": text, "named_entries": [{"id": i} for i in own]})

    assert kind("What mitigates T1059.001?") == kind("patterns for cwe-79") == kind("What is in shop:9?", "shop:9") == "code"
    assert kind("Which breads does Old Mill sell?", "shop:9") == kind("Which breads are sold?") == "name"
    rows, asked = runs({A: [PART, RIGHT, BAD], B: [RIGHT] * 3, C: [RIGHT] * 3, D: [RIGHT] * 3})
    for n, q in enumerate(asked.values()):
        q["asked_by"] = "code" if n == 0 else "name"
    got = S.report(rows, asked, {"d": IX}, None, {f"{A}/1/q2": "exact"})["asked_by"]
    assert (got["name"]["questions"], got["code"]["questions"]) == (2, 1)
    assert got["name"]["by_the_rule"]["lenient"]["ways"][A]["exact"] == 0.5 and got["name"]["after_second_reading"]["lenient"]["ways"][A]["exact"] == 1
    assert got["code"]["by_the_rule"]["lenient"]["needed"]["difference"] == 1 and "asked_by" not in S.report([{**r, "way": "free-cypher"} for r in rows[:3]], asked, {"d": IX})


def test_the_whole_report_over_two_graphs_is_written():
    rows, asked = runs({w: [RIGHT, PART, BAD] for w in Y.FOUR})
    raw = {i: {**q, "question": "?"} for i, q in asked.items()}
    got = S.report(rows, {i: {**q, "asked_by": "name"} for i, q in asked.items()}, {"d": IX}, None, {f"{A}/1/q1": "exact", f"{A}/1/q0": "wrong"})
    meta = {"commit": "c", "seed": 15, "repeats": 1, "ways": list(Y.FOUR), "model": {"name": "m", "served": "m", "thinking": "high", "max_tokens": 1},
            "budget": {"steps": 16, "seconds": 600}, "in_force": {"v11": False}}
    text = analysis.write(meta, got, rows, {}, [{"seconds": 1, "workers": 1}], purpose="study", asked=raw)
    for part in ("Is Ariadne needed", "After the second reading", "## Asked by name: 3 questions", "| free-two-engines | 1 | 1 |", "right in all"):
        assert part in text, part
