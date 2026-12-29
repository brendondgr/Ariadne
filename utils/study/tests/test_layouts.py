"""Phase G's layouts on invented entries: the join as a link, the two cards as one, and the split by links."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from scripts import era2_step15 as R
from utils.agent.agent import open_session
from utils.agent.catalog import catalog_for
from utils.agent.handles import HandleStore
from utils.agent.tests import test_tools as TT
from utils.study import layouts as Y
from utils.study import score as S
from utils.study.tests.test_runner import Model
from utils.study.tests.test_ways import Backend


def node(i: str, label: str, name: str = "", **props: Any) -> dict[str, Any]:
    return {"id": i, "label": label, "labels": [label], "name": name, "properties": props}


ATTACK = [node("t--1", "Technique", "Kneading", attack_id="T1"), node("t--2", "SubTechnique", "Folding", attack_id="T1.001"),
          node("m--1", "Mitigation", "Rest", attack_id="M1"), node("x--9", "Tactic", "Baking", attack_id="T7")]
CAPEC = [node("tax:1", "TaxonomyEntry", "Knead", entry_id="1", taxonomy_name="ATTACK"),
         node("tax:2", "TaxonomyEntry", "Fold", entry_id="1.001", taxonomy_name="ATTACK"),
         node("tax:3", "TaxonomyEntry", "Knead", entry_id="1", taxonomy_name="WASC"),            # another taxonomy: no key
         node("tax:4", "TaxonomyEntry", "Gone", entry_id="99", taxonomy_name="ATTACK"),          # nothing there to join
         node("tax:5", "TaxonomyEntry", "Bake", entry_id="7", taxonomy_name="ATTACK"),           # T7 is no technique
         node("p:1", "AttackPattern", "Overknead")]
LINKS = {"attack": [{"id": "l1", "type": "MITIGATES", "source_id": "m--1", "target_id": "t--1", "properties": {}}],
         "capec": [{"id": "l2", "type": "MAPS_TO", "source_id": "p:1", "target_id": "tax:1", "properties": {}}]}


def test_the_merged_graph_is_both_graphs_and_the_declared_join():
    before = repr((ATTACK, CAPEC, LINKS))
    nodes, links = Y.merged_records({"attack": (ATTACK, LINKS["attack"]), "capec": (CAPEC, LINKS["capec"])})
    assert nodes == ATTACK + CAPEC and links[:2] == LINKS["attack"] + LINKS["capec"] and repr((ATTACK, CAPEC, LINKS)) == before
    assert [(x["type"], x["source_id"], x["target_id"]) for x in links[2:]] == [("SAME_AS", "tax:1", "t--1"), ("SAME_AS", "tax:2", "t--2")]
    assert {frozenset(x) for x in links} == {frozenset(LINKS["attack"][0])}
    with pytest.raises(ValueError, match="both graphs"):
        Y.merged_records({"attack": (ATTACK, []), "capec": (ATTACK, [])})


def test_the_two_cards_as_one_lose_nothing():
    def card(name: str, labels: dict[str, Any], rels: dict[str, Any]) -> Any:
        return catalog_for({"name": name, "entities": [{"label": k, "properties": v} for k, v in labels.items()],
                            "relations": [{"label": r, "subj_label": a, "obj_label": b, "properties": {}} for r, (a, b) in rels.items()]})

    a = card("attack", {"Technique": {"name": "str"}, "SubTechnique": {"name": "str"}, "Mitigation": {"name": "str", "since": "date"}},
             {"MITIGATES": ("Mitigation", "Technique")})
    c = card("capec", {"TaxonomyEntry": {"name": "str"}, "AttackPattern": {"name": "str"}, "Mitigation": {"name": "str", "phase": "str"}},
             {"MAPS_TO": ("AttackPattern", "TaxonomyEntry"), "HAS_MITIGATION": ("AttackPattern", "Mitigation")})
    m = Y.merged_catalog(a, c)
    assert set(m.labels()) == {*a.labels(), *c.labels()} and set(m.relations()) == {"MITIGATES", "MAPS_TO", "HAS_MITIGATION", "SAME_AS"}
    held = m.model.labels["Mitigation"]
    assert {"since", "phase", "name"} <= set(held.properties) and {o.relation for o in held.options} == {"MITIGATES", "HAS_MITIGATION"}
    assert {(o.direction, o.target) for o in m.options("TaxonomyEntry") if o.relation == "SAME_AS"} == {("out", "Technique"), ("out", "SubTechnique")}
    assert not any(o.relation == "SAME_AS" for o in a.options("Technique"))                              # the cards it was made from stay


def test_a_taxonomy_entry_and_its_technique_are_one_answer():
    ix = Y.as_one_entry(S.Entries(ATTACK + CAPEC), [("tax:1", "t--1"), ("tax:2", "t--2")])
    assert ix.meant("tax:1") == ix.meant("T1") == ix.meant("t--1") and ix.meant("tax:4") != ix.meant("T1") and len(ix.meant("tax:3")) == 1


def test_seconds_are_split_by_links():
    rows = [{"links": n, "way": w, "id": f"q{n}", "outcome": "exact", "strict": n != 3, "status": "answered", "seconds": n + (w == "two-engines"), "model_seconds": 1.0, "tool_seconds": 0.5}
            for n in (3, 10, 11, 40, 41) for w in ("two-engines", "one-database")]
    got = S.by_links(rows)
    assert [(x["links"], x["runs"], x["seconds"]["mean"]) for x in got if x["way"] == "one-database"] == [("0 to 10", 2, 6.5), ("11 to 40", 2, 25.5), ("more than 40", 1, 41)]
    assert (got[0]["exact"], got[0]["exact_strict"]) == (1, 0.5)
    assert S.seconds_between(rows, "two-engines", "one-database", "seconds")["difference"] == 1


class Toy:
    """Stands for :class:`Cross`: one invented graph, opened as a layout is."""

    name = "toy"

    def asked(self, way: str) -> str:
        return "toy"

    def open(self, way: str, log_file: Path, rid: str, *, judge: Any, question: str) -> Any:
        h = HandleStore(log_file, rid)
        return open_session(catalog_for(TT.CARD), Backend(), h, judge=judge, question=question, name_dataset="")[0], None, h.close


def test_a_layout_runs_through_the_same_runner(tmp_path, monkeypatch):
    monkeypatch.setenv("ARIADNE_AGENT_CLARIFY", "off")
    rows = R.execute([R.Job(w, 1, "q", R.CROSS, "Which persons does p1 know?") for w in Y.LAYOUTS], {R.CROSS: Toy()}, Model(), tmp_path, workers=2,
                     steps=6, seconds=60, commit="c")
    assert [r["status"] for r in rows] == ["answered"] * 3 and all(r["answer"]["results"][0]["ids"] and r["question_sent"] for r in rows)


def test_a_set_without_the_number_of_links_is_refused(tmp_path):
    p = tmp_path / "q.json"
    p.write_text('{"questions": [{"id": "a", "dataset": "x", "degree": 4}]}')
    with pytest.raises(SystemExit, match="degree"):
        R.read_questions([str(p)], cross=True)
    assert R.read_questions([str(p)], cross=True, links_field="degree")[0]["links"] == 4
