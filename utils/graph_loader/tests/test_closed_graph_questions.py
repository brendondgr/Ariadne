"""Era 2 Step 15: the questions for the closed graphs, on the made-up graph of the protocol's tests (offline)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts import era2_step15_closed as Z
from utils.graph_loader.protocol import absent as A
from utils.graph_loader.protocol import harder as H
from utils.graph_loader.protocol import registration as R
from utils.graph_loader.tests.test_new_graph_protocol import judge, run, writer  # noqa: F401 - run is a fixture

CODE = {"commit": "c", "code": "x", "dirty": False}


def wording(system: str, user: str) -> str:
    if asked := re.search(r"Ask for exactly this and nothing else: (.+) \('it'", user):
        ref = re.search(r"Refer to the known entity exactly as: (.+)", user).group(1)
        return f"For {ref}, what is {asked.group(1)}?"
    return writer(system, user)


@pytest.fixture
def made(run):  # noqa: F811
    run.writer, run.judge = wording, judge
    return run, Z.assemble(run, wording, CODE, {"model": "scripted"})


def pieces(run, made, tmp_path):  # noqa: F811
    work = tmp_path / "closed"
    work.mkdir()
    (work / "made.json").write_text(json.dumps(made))
    return work, tmp_path / "bank", run.canonical, run.card_path


def verdicts(path: Path, rows, **other) -> None:
    path.write_text("".join(json.dumps({"id": r["id"], "verdict": "ok", **other.get(r["id"], {})}) + "\n" for r in rows))


def test_the_frozen_files_and_prompts_are_the_ones_in_use():
    assert Z.frozen_problems() == []


def test_each_line_has_its_number_and_every_answer_holds_in_files_and_stores(made):
    _, m = made
    assert m["made"]["answerable"] == 40 and m["made"]["empty"] <= 8 and m["made"]["not_in_graph"] == 6
    assert 0 < m["made"]["harder"] <= 12 and m["answers_that_differ"] == {} and Z.format_problems(m["questions"]) == []
    assert not {r["group"] for r in m["questions"]} & {"out_of_coverage", "ambiguous", "described"}


def test_the_format_is_the_runners(made):
    score = pytest.importorskip("utils.study.score", reason="the runner is on another branch")
    for r in made[1]["questions"]:
        assert score.question(r)["expected_exit"] == r["expected_exit"]


def test_a_store_that_differs_is_seen_also_in_a_question_of_two_steps(made):
    run, m = made  # noqa: F811
    nodes, links = run._records()
    facts = H.Facts(nodes, links)
    held = json.loads((run.work / "questions-made.json").read_text())
    q = next(q for q in held["harder"] if q["card_gen"]["tier"] == "two_steps")
    stores = {b: run.stores.exact(b, None) for b in ("neo4j", "gremlin")}
    assert Z.disagreements(q, facts, stores) == []
    gone = stores["gremlin"]
    gone._links = [e for e in gone._links if q["card_gen"]["anchor"] not in (e["source_id"], e["target_id"])]
    assert Z.disagreements(q, facts, stores) == ["gremlin"]
    q["card_gen"]["gold_ids"] = q["card_gen"]["gold_ids"][1:]
    assert "files" in Z.disagreements(q, facts, stores)


def test_verdicts_are_applied_and_only_a_wording_is_repaired(made, tmp_path):
    run, m = made  # noqa: F811
    work, folder, *files = pieces(run, m, tmp_path)
    assert "The checker reads" in Z.go_on(work, folder, *files, True)
    rows = m["questions"]
    a, b, c, d = (r["id"] for r in rows[:4])
    better = {r["id"]: f"Please tell me: {r['question']}" for r in rows}
    verdicts(work / "verdicts.jsonl", rows, **{a: {"verdict": "reword", "reason": "two_readings", "wording": better[a]},
             b: {"verdict": "reword", "reason": "other_direction", "wording": "A question without its entity?"},
             c: {"verdict": "drop", "reason": "answer_wrong"}, d: {"verdict": "reword", "reason": "unnatural", "wording": better[d]}})
    assert "2 reworded" in Z.go_on(work, folder, *files, True) and not folder.exists()
    again = json.loads((work / "again" / "pack.json").read_text())["questions"]
    assert {r["id"] for r in again} == {a, d}
    verdicts(work / "again" / "verdicts.jsonl", again, **{d: {"verdict": "reword", "reason": "unnatural", "wording": "Another one?"}})
    assert "sealed" in Z.go_on(work, folder, *files, True)
    bank = json.loads((folder / "bank.json").read_text())
    got = {q["id"]: q for q in bank["questions"]}
    assert got[a]["question"] == better[a] and not {b, c, d} & set(got) and len(got) == len(rows) - 3
    assert {x["id"] for x in bank["meta"]["dropped_by_check"]} == {b, c, d} and bank["meta"]["reworded_by_checker"] == 1
    before = (folder / "bank.json").read_bytes()
    assert "sealed already" in Z.go_on(work, folder, *files, True) and (folder / "bank.json").read_bytes() == before


def test_many_wrong_answers_or_a_missing_verdict_seal_nothing(made, tmp_path):
    run, m = made  # noqa: F811
    work, folder, *files = pieces(run, m, tmp_path)
    verdicts(work / "verdicts.jsonl", m["questions"][1:])
    with pytest.raises(SystemExit, match="no verdict"):
        Z.go_on(work, folder, *files, True)
    wrong = {r["id"]: {"verdict": "drop", "reason": "answer_wrong"} for r in m["questions"][:5]}
    verdicts(work / "verdicts.jsonl", m["questions"], **wrong)
    with pytest.raises(SystemExit, match="ask the owner"):
        Z.go_on(work, folder, *files, True)
    assert not folder.exists()


# -- the rule for what is not in the graph ---------------------------------- #

CARD = {"dataset": "toy", "node_labels": ["Boat"], "relationship_types": ["DOCKS_AT"], "node_properties": {"Boat": {"length": {}}}}


def boats(n=60, **more):
    return [{"id": f"b{i}", "label": "Boat", "name": f"Vessel {i}", "properties": {"length": i, **more}} for i in range(n)]


def asked(nodes, links=(), card=CARD):
    plans, passed = A.draw(card, nodes, list(links))
    return {p["asked"] for p in plans}, passed, plans


def test_a_topic_named_anywhere_in_the_schema_is_not_used():
    everything = {t[0] for t in A.TOPICS}
    for place in ({"node_labels": ["Boat", "InsurancePolicy"]}, {"relationship_types": ["INSURED_BY"]},
                  {"node_properties": {"Boat": {"yearlyInsuranceCost": {}}}}, {"entity_descriptions": {"nodes": {"Boat": "A boat and its insurer"}}}):
        got, passed, _ = asked(boats(), card={**CARD, **place})
        assert "the company that insures it" not in got
        assert passed.get("the company that insures it", "a word for it is in the schema") == "a word for it is in the schema"
    got, _, _ = asked(boats(insurer="x"))                      # in the records though not on the card
    assert "the company that insures it" not in got and got <= everything


def test_a_category_value_and_a_neighbours_text_rule_a_topic_out():
    got, passed, _ = asked(boats(kind="insurance"))
    assert "the company that insures it" not in got
    near = [{"id": f"n{i}", "label": "Boat", "name": None, "properties": {"text": f"note {i}: " + " ".join(w for t in A.TOPICS for w in t[2])}} for i in range(60)]
    links = [{"source_id": f"b{i}", "target_id": f"n{i}", "type": "DOCKS_AT", "properties": {}} for i in range(60)]
    assert asked(boats() + near, links)[0] == set()


def test_the_words_match_other_spellings_and_not_parts_of_words():
    words = ("carbon", "barcode")
    assert all(A.names(words, x) for x in ("carbonFootprint", "TOTAL_CARBON", "bar code", "BarCode", "carbons"))
    assert not A.names(words, "hydrocarbon bar")


def test_one_question_per_topic_from_the_tuning_half_named_in_two_ways():
    from utils.specialists.evalset import card_generator as CG

    got, _, plans = asked(boats())
    assert len(plans) == 2 * A.WANTED == len(got) == len({p["start"] for p in plans})
    assert all(CG.split_of("toy", p["start"]) == "tuning" for p in plans)
    assert {p["ref"] == p["start"] for p in plans} == {True, False} and plans == asked(boats())[2]


def test_a_wording_that_hints_or_leaves_something_out_is_refused():
    p = {"start": "b1", "ref": "Vessel 1", "kind": "Boat", "asked": "its warranty end date", "words": ["warrant", "guarantee"]}
    assert A.problems(p, "When does the warranty of Vessel 1 end?") == []
    assert A.problems(p, "When does the warranty of Vessel 1 end, if known?") and A.problems(p, "When was Vessel 1 built?") and A.problems(p, "When does the warranty end?")


# -- the closed graphs stay closed ------------------------------------------ #


def test_a_held_out_graph_is_refused_before_any_model_or_store(tmp_path, monkeypatch):
    monkeypatch.delenv(R.HELD_OUT_SWITCH, raising=False)
    file = tmp_path / "shut-away.yaml"
    file.write_text("name: shut-away\ngroup: unseen\nsource: {format: simplekg, location: nowhere}\n"
                    "stores: {neo4j: 'bolt://localhost:1', gremlin: 'ws://localhost:2/gremlin'}\nlicence: ours\npublish: true\nheld_out: true\n")
    monkeypatch.setattr(Z.N, "registration_file", lambda graph: file)
    with pytest.raises(R.RegistrationError, match="stays closed"):
        Z.make_graph("shut-away", tmp_path, tmp_path / "work")


def test_a_try_is_never_written_to_the_banks():
    with pytest.raises(SystemExit, match="never written"):
        Z.main(["northwind", "--try", "--out", str(Z.BANKS / "x")])
    with pytest.raises(SystemExit, match="go together"):
        Z.main(["northwind", "--try"])
