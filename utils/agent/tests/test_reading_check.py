"""The reading checks against their rules (docs/era-2-expansion/grounding-and-routing.md, C1-C6).

Every test here is named in that document's § 8.
"""

from __future__ import annotations

import inspect

import pytest

from utils.agent import reading_check as C
from utils.agent.catalog import CardModel, Catalog, LabelModel, RelationModel, RelationOption


def opt(label, relation, direction, target, reading):
    return RelationOption(label, relation, direction, target, reading, "card", False)


@pytest.fixture()
def cat():
    labels = {
        "Technique": LabelModel("Technique", "a way of attacking", options=[
            opt("Technique", "MITIGATES", "in", "Mitigation", "the mitigations that reduce risk from this technique"),
            opt("Technique", "USES", "in", "Group", "the groups that use this technique"),
        ]),
        "Group": LabelModel("Group", "a threat actor"),
        "Mitigation": LabelModel("Mitigation", "a defence"),
    }
    relations = {"MITIGATES": RelationModel("MITIGATES", "A Mitigation reduces risk for a Technique."),
                 "USES": RelationModel("USES", "A Group uses a Technique.")}
    return Catalog(CardModel("tiny", "test", "cypher", labels, relations, 3, "card"))


def reading(relation="MITIGATES", target="Mitigation", entity="T1", name="Process Injection", desc="Code is injected."):
    return C.Reading("tiny", entity, name, "Technique", relation, "in", target, desc)


def test_verifier_baseline_unchanged():
    from utils.synthesis import verifier

    src = inspect.getsource(verifier)
    assert "reading_check" not in src and "ARIADNE_READING_CHECK" not in src


def test_kind_check_mismatch_fails(cat):
    q = "Which mitigations address Process Injection?"
    assert C.kind_check(q, cat, reading(), mentions=["Process Injection"]) is True
    assert C.kind_check(q, cat, reading("USES", "Group"), mentions=["Process Injection"]) is False


def test_kind_check_no_kind_word_passes(cat):
    assert C.kind_check("What defends against Process Injection?", cat, reading(), mentions=["Process Injection"]) is None
    out = C.check("What defends against Process Injection?", cat, reading(), shipped=("kind",))
    assert out["ok"] and out["kind"] is None


def test_read_back_top_passes(cat):
    r = reading()
    rb = C.read_back("Which mitigations reduce risk from Process Injection?", cat, r, C.siblings_of(cat, r))
    assert rb.rank == 0 and rb.passes(1.0)


def test_read_back_sibling_wins_fails(cat):
    r = reading("USES", "Group")
    rb = C.read_back("Which mitigations reduce risk from Process Injection?", cat, r, C.siblings_of(cat, r))
    assert rb.rank > 0 and not rb.passes(1.0) and rb.best_sibling[1] == "MITIGATES"


def test_decider_check_is_a_choice_question(cat):
    r = reading()
    asked = C.choice_question("Which mitigations address Process Injection?", cat, r, C.siblings_of(cat, r))
    assert len(asked) == 2 and asked[0]["options"][:-1] == list(reversed(asked[1]["options"][:-1]))
    for a in asked:
        assert a["options"][-1] == "none of these" and len(a["options"]) >= 3
        assert a["options"][a["own"]] == C.sentence(cat, r)
        assert "yes" not in [o.lower() for o in a["options"]] and "no" not in [o.lower() for o in a["options"]]
    assert "chat(" not in inspect.getsource(C)  # building the question calls no model


def test_failed_check_stops_and_never_changes_reading(cat):
    r = reading("USES", "Group")
    before = r.key()
    out = C.check("Which mitigations address Process Injection?", cat, r, mentions=["Process Injection"],
                  shipped=("kind",))
    assert not out["ok"] and out["failed"] == ["C2"] and r.key() == before
    assert set(out) <= {"ok", "failed", "checks", "kind", "read_back"}  # a verdict, never an answer


def test_check_below_bar_stays_off(cat):
    assert C.SHIPPED == ("kind",)  # § 7: the kind check passed its bar
    assert C.READ_BACK_MARGIN is None and "read_back" not in C.SHIPPED  # read-back did not
    out = C.check("Which mitigations address Process Injection?", cat, reading("USES", "Group"),
                  shipped=("read_back",))
    assert out["ok"]  # no fitted margin: the check cannot fire (G4)
