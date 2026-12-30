"""``scripts/era2_step15.py`` on the invented graph, with scripted models: no store, no model server."""

from __future__ import annotations

import json
import threading
from collections import Counter
from types import SimpleNamespace
from typing import Any

import pytest

from scripts import era2_step15 as R
from utils.agent.catalog import catalog_for
from utils.agent.tests import test_tools as TT
from utils.agent.validator import V11_SWITCH, WAY_SYSTEM
from utils.llm.client import RawCompletion
from utils.llm.toolcalls import finalize
from utils.study.tests.test_ways import ANSWERS, Backend, FakeStore
from utils.study.ways import WAYS

SECRET = "do-not-show-this"
QS = [{"id": f"q{n}", "dataset": "toy", "group": SECRET, "question": f"Which persons does p1 know? ({n})", "means": SECRET, "fact": [SECRET, [["knows", "out", SECRET]], None, False],
       "named_entries": [{"id": SECRET, "graph_id": "p1"}], "expected_exit": "answer", "answer_type": "ids", "answer": [SECRET]} for n in range(3)]


class Graph:
    name = "toy"

    def __init__(self) -> None:
        self.catalogs = {b: catalog_for(TT.CARD) for b in ("neo4j", "gremlin")}

    def backend(self, b: str) -> Any:
        return Backend("gremlin" if b == "gremlin" else "cypher")


class Model:
    """Every way gets the answer with its own tool; everything the model is shown is kept."""

    served_model = "scripted/0"

    def __init__(self, broken: int = 0, script: Any = None) -> None:
        self.seen: list[str] = []
        self.broken, self.script, self.lock = broken, script, threading.Lock()

    def __call__(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        with self.lock:
            self.seen.append(json.dumps([messages, tools]))
            if self.broken:
                self.broken -= 1
                raise ConnectionError("the server went away")
        names = [t["function"]["name"] for t in tools]
        if messages[0]["content"] == WAY_SYSTEM:
            text = messages[1]["content"]                       # both orders: the way the store found empty
            a = text.split("\nA: ")[1].startswith("the entities")
            return finalize(RawCompletion(content="A" if a else "B", finish_reason="stop", usage={"prompt_tokens": 5, "completion_tokens": 1}),
                            "scripted", set())
        turn = sum(m["role"] == "assistant" for m in messages)
        query = next((n for n in names if n.startswith("run_")), None)
        steps = self.script or [[(query, {"query": "who p1 knows"})] if query else
                                [("expand", {"from": ["p1"], "relation": "knows", "direction": "out"})],
                                [("finish", {"answer": "These.", "handles": ["set:1"]})]]
        calls = [{"id": f"c{turn}_{i}", "name": n, "arguments": json.dumps(a)} for i, (n, a) in enumerate(steps[turn])]
        raw = RawCompletion(finish_reason="tool_calls", tool_calls=calls, usage={"prompt_tokens": 10, "completion_tokens": 2})
        return finalize(raw, "scripted", set(names))


def go(tmp_path, model, jobs=None, **kw):
    stores = {w: FakeStore(ANSWERS, "Gremlin" if w == "free-gremlin" else "Cypher") for w in ("free-cypher", "free-gremlin", "ariadne-cypher")}
    return R.execute(jobs or R.plan(QS, list(WAYS), 2, 7), {"toy": Graph()}, model, tmp_path, workers=4, steps=6, seconds=60, commit="abc",
                     stores=stores, **kw)


def test_the_ways_take_turns_and_the_order_follows_the_seed():
    ways = list(WAYS)
    jobs = R.plan(QS, ways, 3, 7)
    assert len(jobs) == len({j.key for j in jobs}) == 3 * 3 * 5 and jobs == R.plan(QS, ways, 3, 7)
    for n in range(0, len(jobs), 5):                            # five in a row: one question, every way
        assert {j.way for j in jobs[n:n + 5]} == set(ways) and len({(j.id, j.repeat) for j in jobs[n:n + 5]}) == 1
    assert max(Counter(j.way for j in jobs[::5]).values()) - min(Counter(j.way for j in jobs[::5]).values()) <= 2
    assert [j.id for j in R.plan(QS * 1, ways, 3, 8)] != [j.id for j in jobs]


def test_every_way_runs_and_a_row_holds_the_whole_record(tmp_path):
    rows = go(tmp_path, Model())
    assert len(rows) == 30 and {r["status"] for r in rows} == {"answered"}
    for r in rows:
        assert {"way", "repeat", "id", "commit", "served_model", "prompt_sha256", "steps", "tokens", "seconds", "lost_calls", "queries",
                "accepted_exit", "try"} <= r.keys()
        assert r["steps"] == 2 and r["tokens"] == 24 and r["lost_calls"] == 0 and r["queries"][0]["query"]
    free = next(r for r in rows if r["way"] == "free-cypher")
    assert free["answer"]["results"][0]["table"]["rows"] == ANSWERS["who p1 knows"][1] and free["queries"][0]["query"] == "who p1 knows"
    typed = next(r for r in rows if r["way"] == "ariadne-gremlin")
    assert typed["answer"]["results"][0] | {"handle": ""} == {"handle": "", "origin": "expand", "kind": "Person", "complete": True, "ids": ["p2"],
                                                               "table": None}


def test_nothing_but_the_question_reaches_the_model(tmp_path):
    m = Model()
    rows = go(tmp_path, m)
    assert SECRET not in json.dumps(rows) and SECRET not in (tmp_path / "rows.jsonl").read_text()
    assert not any(SECRET.encode() in p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())       # nor in a run's log
    assert m.seen and not any(SECRET in x for x in m.seen) and all("Which persons does p1 know?" in x for x in m.seen)
    assert {f for f in R.Job.__dataclass_fields__} == {"way", "repeat", "id", "dataset", "question"}


def test_a_stopped_run_goes_on_and_repeats_nothing(tmp_path):
    jobs = R.plan(QS, list(WAYS), 1, 7)
    go(tmp_path, Model(), jobs[:6])
    with (tmp_path / "rows.jsonl").open("a") as fh:
        fh.write('{"way": "free-cypher", "cut')               # a crash in the middle of a line
    m = Model()
    rows = go(tmp_path, m, jobs)
    assert len(rows) == 15 and len({(r["way"], r["id"]) for r in rows}) == 15 and len(m.seen) == 9 * 2
    assert all(json.loads(x) for x in (tmp_path / "rows.jsonl").read_text().splitlines())


def test_a_lost_run_is_counted_and_tried_once_more_only_when_asked(tmp_path):
    jobs = R.plan(QS[:1], ["free-cypher", "ariadne-neo4j"], 1, 7)
    rows = go(tmp_path, Model(broken=2), jobs)
    assert [r["status"] for r in rows] == ["error"] * 2 and all(r["lost_calls"] == 1 for r in rows)
    assert len(go(tmp_path, Model(), jobs)) == 2
    rows = go(tmp_path, Model(broken=1), jobs, again_lost=True)
    assert [r["try"] for r in rows] == [1, 1, 2, 2] and Counter(r["status"] for r in R.last_tries(rows)) == {"error": 1, "answered": 1}
    assert len(go(tmp_path, Model(), jobs, again_lost=True)) == 4   # never a third


def test_a_fault_of_ours_is_a_row(tmp_path):
    rows = R.execute([R.Job("free-cypher", 1, "q0", "toy", "Which?")], {"toy": SimpleNamespace(catalogs={})}, Model(), tmp_path, workers=1,
                     steps=6, seconds=60, commit="abc")
    assert rows[0]["status"] == "harness_error" and "KeyError" in rows[0]["reason"]


def test_a_changed_tree_is_refused(monkeypatch):
    monkeypatch.setattr(R, "_git", lambda *a: " M utils/x.py" if a[0] == "status" else "abc")
    with pytest.raises(SystemExit, match="tree is changed"):
        R.clean_commit()
    monkeypatch.setattr(R, "_git", lambda *a: "" if a[0] == "status" else "abc")
    assert R.clean_commit() == "abc"


def test_a_directory_goes_on_only_with_its_own_settings(tmp_path):
    R.check_meta(tmp_path / "a", {"commit": "abc", "seed": 1})
    R.check_meta(tmp_path / "a", {"commit": "abc", "seed": 1})
    with pytest.raises(SystemExit, match="commit"):
        R.check_meta(tmp_path / "a", {"commit": "abd", "seed": 1})


def test_v11_gives_the_answer_with_and_without_it(tmp_path, monkeypatch):
    """p3 knows nobody; p2 knows p3. The run turns the link round, V11 asks, and the run ends with nothing."""
    monkeypatch.setenv(V11_SWITCH, "on")
    script = [[("expand", {"from": ["p3"], "relation": "knows", "direction": "out"})], [("expand", {"from": ["p3"], "relation": "knows", "direction": "in"})],
              [("finish", {"answer": "Bo.", "handles": ["set:1"]})], [("finish", {"answer": "Nobody.", "handles": []})]]

    class Turned(Model):
        def __call__(self, messages, tools):
            if messages[0]["content"] == WAY_SYSTEM:                    # the question means p3 -> others, which was empty
                first = messages[1]["content"].split("\nA: ")[1].splitlines()[0]
                said = "A" if first.startswith("P3") or first.startswith("p3") else "B"
                return finalize(RawCompletion(content=said, finish_reason="stop", usage={"prompt_tokens": 5, "completion_tokens": 1}), "s", set())
            return super().__call__(messages, tools)

    jobs = [R.Job(w, 1, "q0", "toy", "Whom does p3 know?") for w in ("ariadne-neo4j", "ariadne-cypher")]
    for r in go(tmp_path, Turned(script=script), jobs):
        assert r["status"] == "insufficient" and r["accepted_exit"] and r["v11"]["calls"] == 2 and r["v11"]["tokens"] == 12
        w = r["without_v11"]
        assert w["status"] == "answered" and w["answer"]["results"][0]["ids"] == ["p2"] and w["steps"] == 3
        assert r["steps"] == 4 and r["tokens"] == 48                    # V11's own calls are counted apart


def test_the_try_set_comes_from_the_opened_banks_only(tmp_path, capsys):
    import inspect

    assert "heldout" not in inspect.getsource(R) and "study-2026" not in inspect.getsource(R)
    files: list[str] = []
    seen: set[str] = set()
    for n in (0, 1):
        to = str(tmp_path / f"s{n}.json")
        R.main(["tryset", "--out", to, *(["--without", *files] if files else [])])
        got = {q["id"] for q in R.read_questions([to])}
        assert len(got) == 20 and not got & seen
        seen |= got
        files.append(to)


def test_every_row_can_be_checked_against_the_run_and_the_report_is_written(tmp_path, monkeypatch):
    from utils.study import analysis, score

    monkeypatch.delenv(V11_SWITCH, raising=False)
    rows = go(tmp_path, Model())
    asked = {q["id"]: q for q in QS}
    meta = {"commit": rows[0]["commit"], "seed": 7, "repeats": max(r["repeat"] for r in rows), "ways": list(WAYS), "in_force": R.in_force(),
            "budget": {k: rows[0]["settings"][k] for k in ("steps", "seconds")},
            "model": {"name": "scripted", "served": rows[0]["served_model"], "thinking": "none", "max_tokens": 10},
            "prompts": {f"toy.{r['way']}": {"prompt_sha256": r["prompt_sha256"]} for r in rows}}
    held = analysis.audit(meta, rows, asked, rows)
    assert not any(held.values()), held
    bad = [{**rows[0], "question_sent": "another", "commit": "x", "settings": {}}, *rows[1:]]
    assert sum(map(bool, analysis.audit(meta, bad, asked, bad).values())) == 3
    qs = {q["id"]: {"id": q["id"], "dataset": "toy", "group": "g", "expected_exit": "answer", "answer_type": "ids", "answer": ["p2"], "named": ["p1"]}
          for q in QS}
    got = score.report(rows, qs, {"toy": score.Entries([{"id": f"p{n}", "label": "Person", "name": f"N{n}"} for n in range(1, 5)])})
    got["runs"] = {"made": len(rows)}
    for purpose, said in (("proof", True), ("study", False)):
        text = analysis.write(meta, got, rows, held, [{"seconds": 36, "workers": 4}], purpose=purpose, asked=asked)
        assert ("This is no result" in text) is said and "| G5 |" in text and "lenient (decides) | strict (for comparison)" in text and "The lenient rule decides the gates" in text
        assert "| toy | 3 | 1 | 3 |" in text and "draws facts" in text and SECRET not in text.split("## By group")[0]


@pytest.mark.parametrize("sentence", ["I did not find a full answer.", "I found no answer."])
@pytest.mark.parametrize("as_text", [False, True])
def test_a_run_that_says_it_has_no_full_answer_has_none_in_every_way(tmp_path, sentence, as_text):
    """X11 and X12: the last calls offer only the exits, and what the model writes there reaches no row, score or reader."""
    from utils.study import score
    from utils.study.reading import Shown, for_a_reader

    private = "Found: ZEBRA-7."

    class Last(Model):
        def __call__(self, messages, tools):
            if as_text and sum(m["role"] == "assistant" for m in messages) == 5:
                self.seen.append(json.dumps([messages, tools]))
                return finalize(RawCompletion(content=f"{sentence} {private}", finish_reason="stop", usage={"prompt_tokens": 1, "completion_tokens": 1}),
                                "scripted", set())
            return super().__call__(messages, tools)

    look = [[("resolve_entity", {"text": f"p{n}"})] for n in range(1, 5)] + [[("describe", {"target": "Person"})]]
    m = Last(script=[*look, [("finish", {"answer": f"{sentence} {private}", "handles": ["set:1"]})]])
    rows = go(tmp_path, m, R.plan(QS[:1], list(WAYS), 1, 7))
    assert {r["way"] for r in rows} == set(WAYS) and all(r["steps"] == 6 for r in rows), [(r["status"], r["reason"]) for r in rows]
    lasts = [{t["function"]["name"] for t in json.loads(x)[1]} for x in m.seen if "Your steps are almost used up" in x]
    assert len(lasts) == 5 and all(x == {"finish", "not_expressible"} for x in lasts)
    ix = score.Entries([{"id": f"p{n}", "label": "Person", "name": f"N{n}"} for n in range(1, 5)])
    q = {"dataset": "toy", "group": "g", "named": [], "answer_type": "ids"}
    for r in rows:
        assert r["status"] == "insufficient" and r["said_no_full_answer"] and not r["accepted_exit"] and r["answer"] is None
        assert "ZEBRA" not in json.dumps(r) and r["reason"].startswith("I did not find a full answer.")
        for known in ({"expected_exit": "answer", "answer": ["p2"]}, {"expected_exit": "nothing_found", "answer": []}, {"expected_exit": "not_in_graph", "answer": None}):
            got = score.score_row(r, q | known, ix)
            # and were the text beside the row, or an earlier check accepted, it would change nothing
            assert got == score.score_row(r | {"unchecked_text": "N2 p2", "accepted_exit": True}, q | known, ix) and got["outcome"] == "no_answer"
    nodes = [{"id": "p2", "label": "Person", "name": "N2"}]
    kept = {"id": "q", "answer": {"text": "None.", "results": [], "values": []}, "unchecked_text": private}
    items, _ = for_a_reader([("w/1/q", kept)], {"q": {"question": "?", "dataset": "toy", "expected_exit": "nothing_found", "answer_type": "ids", "answer": []}},
                            {"toy": Shown(nodes, [])})
    assert "ZEBRA" not in json.dumps(items)
    assert R.in_force()["final_calls"] == 2 and len(R.in_force()["commit"]) == 40
