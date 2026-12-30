"""The five ways over the invented graph of ``utils/agent/tests/test_tools.py``, with a scripted model."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from utils.agent import loop as L
from utils.agent import prompt as P
from utils.agent.agent import open_session
from utils.agent.catalog import Catalog, catalog_for
from utils.agent.contracts import AgentRequest, Budget
from utils.agent.handles import HandleStore
from utils.agent.log import RunLog
from utils.agent.tests import test_tools as TT
from utils.agent.tests.scripted import ScriptedModel
from utils.agent.view import SAMPLE
from utils.study import tables as T
from utils.study import ways as W

E = T.ENTRY


class FakeStore:
    """Answers each query text with a table made beforehand, or with an error."""

    def __init__(self, answers: dict[str, Any], language: str = "Cypher") -> None:
        self.answers, self.language, self.ran = answers, language, []

    def run(self, query: str) -> T.Table:
        self.ran.append(query)
        got = self.answers[query]
        if isinstance(got, Exception):
            raise got
        cols, rows, *hints = got
        return T.Table(cols, rows, hints=list(hints))


class Backend(TT.MemoryBackend):
    id_props = ("id",)

    def __init__(self, name: str = "cypher") -> None:
        self.name = name


ANSWERS = {
    "who p1 knows": (["x.id", "x.name"], [["p2", "Bo"], ["p2", "Bo"], ["p3", "Cy"]]),
    "city of p1": (["c"], [[{E: "c1", "label": "City", "name": "Oslo", "props": {"name": "Oslo", "pop": "0.7"}}]]),
    "bad": T.QueryFailed("Neo.ClientError.Statement.SyntaxError: Invalid input 'RETRUN' (line 1, column 9)"),
    "p4 knows": (["x.id"], [], "warn: label does not exist"), "nulls": (["a", "b"], [[None, []]]),
    "count": (["n"], [[2]]), "age of p1": (["a.age"], [[41]]), "many": (["i"], [[f"row {i}"] for i in range(500)]),
    "pairs": (["a.id", "c.id"], [["p1", "c1"], ["p3", "c1"]])}


@pytest.fixture
def run(tmp_path, monkeypatch):
    for k in ("ARIADNE_AGENT_V11", "ARIADNE_AGENT_V9", "ARIADNE_AGENT_CLARIFY", "ARIADNE_UNTRUSTED_WRAP"):
        monkeypatch.delenv(k, raising=False)
    n = [0]

    def go(way: str, steps: list[Any], question: str = "Which persons does p1 know?", judge: Any = None):
        n[0] += 1
        path = tmp_path / f"{n[0]}.sqlite"
        backend = Backend("gremlin" if "gremlin" in way else "cypher")
        store = FakeStore(ANSWERS, "Gremlin" if way == "free-gremlin" else "Cypher")
        with RunLog(path, commit="c") as log:
            rid = L.start(log, AgentRequest(question=question, graph="toy", budget=Budget(steps=8, seconds=60)))
            handles = HandleStore(path, rid)
            s, tables = W.open_way(way, catalog_for(TT.CARD), backend, handles, judge=judge, question=question, name_dataset="",
                                   store=store)
            model = ScriptedModel(steps)
            env = L.drive(log, rid, model, s)
            results = [e.payload["content"] for e in log.events(rid) if e.type == "tool_result"]
            checks = [e.payload for e in log.events(rid) if e.type == "validator"]
            handles.close()
        return env, results, checks, s, tables

    return go


def q(text: str, way: str = "free-cypher") -> list[Any]:
    return [("run_gremlin" if way == "free-gremlin" else "run_cypher", {"query": text})]


def finish(*handles: str, answer: str = "These.", values: Any = None) -> list[Any]:
    return [("finish", {"answer": answer, "handles": list(handles), **({"values": values} if values else {})})]


@pytest.mark.parametrize("way", W.FREE)
def test_a_free_way_answers_with_the_whole_result_of_the_query_it_cites(run, way):
    env, results, _, s, tables = run(way, [q("who p1 knows", way), finish("set:1")])
    assert env.status == "answered" and env.answer.sets[0].ids == ["p2", "p3"]
    assert tables.get("set:1").rows == ANSWERS["who p1 knows"][1]              # duplicates and all: nothing is changed
    assert results[0]["total"] == 3 and results[0]["different_rows"] == 2 and results[0]["facets"] == {"label": {"Person": 2}}
    assert [t["function"]["name"] for t in L.specs_for(s.box, False, finish_spec=s.finish_spec)] == [
        *W.LOOKUPS, "run_gremlin" if way == "free-gremlin" else "run_cypher", "not_expressible", "finish"]


def test_the_view_is_bounded_and_says_so_and_the_kept_result_is_not_cut(run):
    env, results, _, _, tables = run("free-cypher", [q("many"), finish("set:1")])
    assert len(results[0]["sample"]) == SAMPLE == 10 and results[0]["sample_of"] == results[0]["total"] == 500
    assert len(tables.get("set:1").rows) == 500 and env.answer.text.count("\n- ") == 500


def test_an_error_comes_back_whole_and_can_be_repaired(run):
    env, results, *_ = run("free-cypher", [q("bad"), q("who p1 knows"), finish("set:1")])
    assert results[0]["detail"] == str(ANSWERS["bad"]) and results[0]["fix"] and env.status == "answered"


def test_an_empty_result_is_explained_and_may_be_the_answer(run):
    for text in ("p4 knows", "nulls"):
        env, results, *_ = run("free-cypher", [q(text), finish(answer="Nobody.")])
        assert results[0]["code"] == "empty" and env.status == "insufficient"
    env, _, checks, *_ = run("free-cypher", [finish(answer="Nobody."), [("not_expressible", {"part": "x", "needs": "y"})]])
    assert checks[0]["rule"] == "V3" and not checks[0]["ok"] and env.status == "not_expressible"


def test_a_capped_result_is_partial(run, monkeypatch):
    monkeypatch.setitem(ANSWERS, "capped", (["x"], [["p2"]]))
    real = FakeStore.run

    def capped(self, query):
        t = real(self, query)
        t.capped = query == "capped"
        return t

    monkeypatch.setattr(FakeStore, "run", capped)
    env, results, *_ = run("free-cypher", [q("capped"), finish("set:1")])
    assert env.status == "partial" and not results[0]["complete"] and "there are more" in results[0]["note"]


def test_the_checks_a_free_way_has(run):
    _, _, checks, *_ = run("free-cypher", [finish("set:9"), q("who p1 knows"), finish("set:1")])
    assert [c["rule"] for c in checks] == ["V2", "V5"]                                                  # an unknown handle
    _, _, checks, *_ = run("free-cypher", [q("who p1 knows"), finish("set:1", answer="It is T1234."), finish("set:1")])
    assert checks[0]["rule"] == "V4" and not checks[0]["ok"]                                             # an invented identifier
    wrong, right = ([{"id": "p1", "property": "age", "value": v}] for v in (40, 41))
    env, _, checks, *_ = run("free-cypher", [q("age of p1"), finish("set:1", values=wrong), finish("set:1", values=right)])
    assert [c["ok"] for c in checks] == [False, True] and env.answer.values[0].value == 41               # a value nobody read
    env, results, checks, *_ = run("free-cypher", [q("who p1 knows"), finish("set:1"), q("city of p1"), finish("set:2")],
                                   "Which city does p1 live in?")
    assert checks[0]["rule"] == "V5" and "cities" not in results[1]["fix"] and "expand" not in results[1]["fix"]
    assert "return entries of that kind" in results[1]["fix"] and env.answer.sets[0].ids == ["c1"]       # the wrong kind
    env, *_ = run("free-cypher", [q("pairs"), finish("set:1")], "Which city does p1 live in?")
    assert env.status == "answered"                                                     # any column may hold the kind
    env, _, checks, *_ = run("free-cypher", [q("count"), finish("set:1")], "How many cities are there?")
    assert env.status == "answered" and checks[-1]["ok"]                                # a number has no kind to check


def test_citing_only_the_start_after_an_empty_query_is_nothing_found(run, monkeypatch):
    monkeypatch.setitem(ANSWERS, "MATCH p4", (["x"], []))
    monkeypatch.setattr(W.Tools, "_run_resolve_entity", lambda self, c: {"ok": True, "status": "found", "handle": self.handles.put(
        "Person", ["p4"], origin={"tool": "resolve_entity", "text": "Di"}).handle, "kind": "Person", "ids": ["p4"], "total": 1})
    env, _, checks, *_ = run("free-cypher", [[("resolve_entity", {"text": "Di"})], q("MATCH p4"), finish("set:1")], "Whom does Di know?")
    assert env.status == "insufficient" and checks[-1]["rule"] == "V9"


def test_the_prompt_runs_parallel_to_ariadnes_and_names_no_typed_tool():
    from utils.study.guard import check_cypher, check_gremlin

    for lang, check in (("Cypher", check_cypher), ("Gremlin", check_gremlin)):
        notes = W.notes_for(lang, Backend(), catalog_for(TT.CARD))
        examples = [x.strip() for x in notes.splitlines() if x.startswith("  ")]
        assert len(examples) == 4 and "{{" not in notes and "{ids}" not in notes
        for x in examples:
            check(x)                                                    # every example passes our own guard
    for text in (*W.FREE_EXITS.values(), W.FREE_HEAD, W.FREE_HOW, W.ANSWER_QUERY, W.CYPHER_NOTES, W.GREMLIN_NOTES):
        assert not any(w in text for w in ("expand", "set_op", "filter from"))
    assert W.FREE_HOW.split("\n")[1].startswith(P.HOW.split("\n")[1]) and W.FREE_HOW.split("\n")[-1] == P.HOW.split("\n")[-1]


def test_the_free_card_has_the_stored_names_and_the_same_words(tmp_path):
    from utils.agent.catalog import CardModel

    m = catalog_for(TT.CARD).model
    for r in m.relations.values():
        r.store_name = r.name.upper()
    a, b = Catalog(m), W.as_stored(Catalog(m))
    assert isinstance(b.model, CardModel) and b.relations() == ["KNOWS", "LIVESIN"]
    assert b.describe_label("City") == a.describe_label("City").replace("livesIn", "LIVESIN")
    assert "depth" not in b.describe_label("Person") and "depth" in a.describe_label("Person")


def test_no_look_up_points_a_free_way_to_a_tool_it_has_not():
    """Every sentence of the tools that names ``expand`` in a look-up's reply is reworded."""
    said = W._reword({"note": "no exact match; pass a candidate's id to expand or describe, or ask_caller", "max_depth": 3,
                      "options": [{"max_depth": 3, "relation": "expand"}],
                      "fix": "make a set first with resolve_entity or expand, then pass its handle (set:N)"})
    assert "expand" not in said["note"] + said["fix"] and said["options"] == [{"relation": "expand"}] and "max_depth" not in said


def test_ariadnes_ways_are_ariadne_as_shipped(run, tmp_path):
    steps = [[("expand", {"from": ["p1"], "relation": "knows", "direction": "out"})], finish("set:1")]
    for way in ("ariadne-neo4j", "ariadne-gremlin"):
        env, _, _, s, tables = run(way, steps)
        h = HandleStore(tmp_path / "x.db", way)
        same, _ = open_session(catalog_for(TT.CARD), Backend(), h, question="q", name_dataset="")
        h.close()
        assert env.answer.sets[0].ids == ["p2"] and tables is None and s.system == same.system
        assert L.specs_for(s.box, False) == L.specs_for(same.box, False) and type(s.check) is type(same.check)


def test_way_five_is_ariadne_with_one_more_tool(run):
    env, _, _, s, _ = run("ariadne-cypher", [q("who p1 knows"), [("expand", {"from": "set:1", "relation": "livesIn"})], finish("set:2")],
                          "Which city do the persons p1 knows live in?")
    assert env.answer.sets[0].ids == ["c1", "c2"]                       # a query's result goes on into a typed tool
    _, _, _, plain, _ = run("ariadne-neo4j", [finish()])
    more = [t["function"]["name"] for t in L.specs_for(s.box, False)]
    assert sorted(set(more) - {t["function"]["name"] for t in L.specs_for(plain.box, False)}) == ["run_cypher"]
    assert "You never write a query" not in s.system and P.EXIT_TEXT["finish"] in s.system and P.RULES in s.system
    env, *_ = run("ariadne-cypher", [q("count"), finish("set:1", answer="2.")], "How many persons does p1 know?")
    assert env.status == "answered"                                     # a number is no empty set there either


def test_without_a_query_way_five_is_checked_as_ariadne_is(run):
    for steps, question in (([finish("set:3"), finish()], "x"),
                            ([[("expand", {"from": ["p1"], "relation": "knows", "direction": "out"})], finish("set:1")], "Which city is it?"),
                            ([[("expand", {"from": ["p4"], "relation": "livesIn", "direction": "out"})], finish(answer="None.")], "Which city?")):
        got = [run(w, steps, question) for w in ("ariadne-neo4j", "ariadne-cypher")]
        assert [(c["ok"], c["rule"], c["detail"]) for c in got[0][2]] == [(c["ok"], c["rule"], c["detail"]) for c in got[1][2]]
        assert got[0][0].status == got[1][0].status


def test_a_free_way_is_told_how_an_entry_is_found_in_a_query(monkeypatch):
    """Ariadne's tools take any spelling of an identifier; someone who writes the query is told the stored one."""
    class Stored(Backend):
        id_props = ("code", "id")

        def property_values(self, ids, props):
            return {"p1": {"code": "7", "id": "p1"}, "7": {"code": "7"}}

    assert W.in_a_query(Stored(), ["p1", "7"]) == {"p1": "id = 'p1'", "7": "code = '7'"}
    tool = W.QueryTool(FakeStore({"MATCH (n {id: 'P-1'})": (["x"], [])}), Stored(), None, None, spelt=lambda x: ["p1"] if x == "P-1" else [x])
    assert tool(query="MATCH (n {id: 'P-1'})")["warnings"] == ["the graph writes 'P-1' as id = 'p1'"]


def test_a_finish_that_reports_nothing_is_not_sent_looking_for_the_asked_kind(run):
    steps = [q("p4 knows"), q("who p1 knows"), finish("set:1"), finish(answer="None.")]
    env, results, checks, *_ = run("free-cypher", steps, "Which city does p1 live in?")
    assert checks[0]["rule"] == "V5" and "finish with no handles" in results[2]["fix"] and env.status == "insufficient"


def test_a_way_without_the_question_is_refused(tmp_path):
    h = HandleStore(tmp_path / "x.db", "r")
    with pytest.raises(ValueError, match="told the question"):
        W.open_way("free-cypher", catalog_for(TT.CARD), Backend(), h, judge=None, question="")
    h.close()


# -- results as tables --------------------------------------------------------------------------- #


def m(**kv: Any) -> dict[str, Any]:
    return {T.MAP: [[k, v] for k, v in kv.items()]}


def test_gremlin_results_become_columns_and_rows():
    assert T.shape([m(id="b1", n=2), m(id="b2")], "project('id', 'n')", set()) == (["id", "n"], [["b1", 2], ["b2", None]])
    assert T.shape([m(Rye=2, Oat=1)], "groupCount().by('name')", {"name"}) == (["key", "value"], [["Rye", 2], ["Oat", 1]])
    assert T.shape([["a", "b"]], "fold()", set()) == (["result"], [["a"], ["b"]])
    assert T.shape([["a", "b"], ["a", "c"]], "g.V().out().path()", set())[0] == ["step1", "step2"]
    assert T.shape([], "g.V()", set()) == (["result"], [])


def test_gremlin_warns_of_names_the_graph_does_not_have():
    s = T.GremlinStore(Backend("gremlin"), ["Bread"], ["SELLS"], ["name"])
    assert s.unknown("g.V().hasLabel('Bred').out('SELLS').has('Bread', 'nam', 'x').values('name')") == [
        "the graph has no label 'Bred'", "the graph has no property 'nam'"]


def test_entries_are_found_in_any_column_and_long_texts_are_not_looked_up():
    asked = []

    def describe(ids):
        asked.append(list(ids))
        return T.entries_named(Backend(), ids)

    t = T.Table(["d", "ids", "e"], [["x" * 300, ["p1", "p2"], {E: "c1", "label": "City", "name": "Oslo", "props": {}}]])
    T.find_entries(t, describe)
    assert t.entries == {"ids": ["p1", "p2"], "e": ["c1"]} and t.kinds["c1"] == "City" and all(len(x) < 201 for a in asked for x in a)


@pytest.mark.parametrize("name", ["cypher", "gremlin"])
def test_either_identifier_of_an_entry_is_known_and_can_be_described(name):
    """As an ATT&CK entry: Ariadne's reads know it by ``code``, a query may also return ``id``."""
    class Two(Backend):
        id_props = ("code", "id")
        long = {"person--1": "p1", "person--2": "p2"}

        def _id(self, var="n"):
            return "code"

        def _rows(self, q, params):
            return [{"i": x, "id": self.long[x]} for x in params["xs"] if x in self.long and "code IN" not in q]

        def _submit(self, q, params):
            return [{"i": x, "id": self.long[x]} for x in params["xs"] if x in self.long and "has('id'" in q]

    t = T.Table(["id"], [["person--1"], ["person--2"], ["no such--9"]])
    T.find_entries(t, lambda xs: T.entries_named(Two(name), xs))
    assert t.entries == {"id": ["p1", "p2"]} and t.kinds == {"p1": "Person", "p2": "Person"}
    asked = []
    look = W._lookup(lambda **kw: asked.append(kw["target"]) or {"ok": True}, SimpleNamespace(get=lambda h: None), SimpleNamespace(backend=Two(name)))
    look(target="person--1")
    look(target="p2")
    look(target="Person")
    assert asked == ["p1", "p2", "Person"]


def test_tables_survive_being_stored(tmp_path):
    HandleStore(tmp_path / "t.db", "r").close()
    s = T.TableStore(tmp_path / "t.db", "r")
    t = T.Table(["a"], [[1], [None], [{E: "p1", "label": "Person", "name": "Ann", "props": {}}]], True, ["w"])
    s.put("set:1", t)
    assert json.dumps(s.get("set:1").as_dict()) == json.dumps(t.as_dict()) and s.get("set:2") is None and list(s.all()) == ["set:1"]


@pytest.mark.parametrize("columns,rows", [
    (["n"], [["x" * 900_000]]), ([f"c{i}" for i in range(400)], [["y" * 400] * 400] * 30), (["a" * 50_000], [[1]]),
    (["deep"], [[[[["z" * 90] * 30] * 30] * 30]] * 12),
    (["e"], [[{"~entry": "p1", "label": "Person", "name": "P", "props": {f"k{i}": "v" * 500 for i in range(800)}}]] * 12)])
def test_a_view_is_bounded_and_says_so_and_the_result_stays_whole(columns, rows):
    from utils.agent.tools import ENTITY_CHARS
    from utils.study import tables as T

    t = T.Table(columns, rows)
    before = json.dumps(t.as_dict())
    got = T.view("set:1", t)
    assert len(json.dumps(got, ensure_ascii=False)) <= ENTITY_CHARS or columns == ["n"]
    assert got["total"] == len(rows) and json.dumps(t.as_dict()) == before
    assert columns == ["n"] or ("whole result" in got["shortened"] and "20,000" in got["shortened"])


def test_a_small_view_and_a_short_error_are_not_touched():
    from utils.study import tables as T

    got = T.view("set:1", T.Table(["a"], [["x" * 400]] * 12))
    assert "shortened" not in got and got["sample"][0]["a"].endswith("(+100 characters)") and len(got["sample"]) == 10
    assert T.bounded("no such label") == "no such label"
    long = T.bounded("e" * 90_000)
    assert len(long) <= 20_000 and "of 90,000 characters" in long


def test_entries_found_by_text_come_as_a_query_needs_them():
    """L13 and T8: what the look-ups add names no typed tool, and says how a query finds each entry."""
    from utils.agent import tools as AT

    tools = SimpleNamespace(backend=Backend(), store_ids_for=lambda x: [x])
    for out in ({"ok": True, "status": "candidates", "candidates": [{"id": "p1"}], "in_texts": [{"id": "p2", "found_in": {"text": "x"}}], "in_texts_note": AT.IN_TEXTS_NOTE},
                {"ok": False, "code": "not_in_card", "fix": AT.ENTRIES_HINT, "entries": [{"id": "p1"}, {"id": "p2"}]},
                {"ok": False, "code": "empty", "fix": AT.NO_ENTRIES_HINT, "in_texts": [{"id": "p3"}]}):
        got = W._lookup(lambda out=out, **kw: out, SimpleNamespace(get=lambda h: None), tools)(text="x")
        assert "expand" not in json.dumps(got)
        assert all(c["in_a_query"] == f"id = '{c['id']}'" for k in ("candidates", "in_texts", "entries") for c in got.get(k, []))


def test_every_way_finishes_with_the_argument_answer():
    for spec in (L.FINISH_SPEC, W.FREE_FINISH):
        assert "answer" in spec["function"]["parameters"]["properties"] and "answer" in spec["function"]["parameters"]["required"]
