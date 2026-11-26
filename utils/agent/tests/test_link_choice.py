"""The relation choice against its rules (docs/era-2-expansion/grounding-and-routing.md, K1-K11).

Every test here is named in that document's § 8. The card is a small made-up one.
"""

from __future__ import annotations

import inspect

import pytest

from utils.agent import link_choice as K
from utils.agent.catalog import CardModel, Catalog, LabelModel, RelationModel, RelationOption


def opt(label, relation, direction, target, reading):
    return RelationOption(label, relation, direction, target, reading, "card", False)


@pytest.fixture()
def cat():
    labels = {
        "Technique": LabelModel("Technique", "a way of attacking", options=[
            opt("Technique", "MITIGATES", "in", "Mitigation", "the mitigations that reduce risk from this technique"),
            opt("Technique", "USES", "in", "Group", "the groups that use this technique"),
            opt("Technique", "USES", "in", "Software", "the software that uses this technique"),
            opt("Technique", "CHILD_OF", "out", "Technique", "the parent techniques this one is a variant of"),
            opt("Technique", "CHILD_OF", "in", "Technique", "the more specific techniques that are children of this one"),
        ]),
        "Group": LabelModel("Group", "a threat actor", options=[
            opt("Group", "USES", "out", "Technique", "the techniques this group uses"),
            opt("Group", "USES", "out", "Software", "the software this group uses"),
        ]),
        "Mitigation": LabelModel("Mitigation", "a defence"),
        "Software": LabelModel("Software", "a tool or malware"),
    }
    relations = {
        "MITIGATES": RelationModel("MITIGATES", "A Mitigation reduces risk for a Technique.",
                                   ("countermeasure", "protect against", "tool")),
        "USES": RelationModel("USES", "A Group or Software uses a Technique.", ("tool", "rely on", "capability")),
        "CHILD_OF": RelationModel("CHILD_OF", "A Technique is a more specific variant of another.", ("variants",)),
    }
    K._INDEX.clear()
    yield Catalog(CardModel("tiny", "test", "cypher", labels, relations, 3, "card"))
    K._INDEX.clear()


def _sub(cat):
    cat.model.labels["SubTechnique"] = LabelModel("SubTechnique", "a narrower technique")
    return cat


def pick(q, cat, kinds=("Technique",), mentions=("T1",), **kw):
    return K.choose(q, mentions=mentions, kinds=kinds, catalog=cat, **kw)


def key(o):
    return (o.relation, o.direction, o.target)


# -- K1 ---------------------------------------------------------------------


def test_shape_choice_unchanged():
    # the chooser takes no shape and returns none: the shape is decided where it is today
    assert "shape" not in inspect.signature(K.choose).parameters and "mode" not in inspect.signature(K.choose).parameters
    assert not hasattr(K.LinkChoice("accepted", "K3"), "mode")


# -- K2 ---------------------------------------------------------------------


def test_only_card_options_chosen(cat):
    ch = pick("Which mitigations address T1?", cat, kinds=("Group",), mentions=("G1",))
    # a group has no option that reaches a mitigation: nothing outside its options can be chosen
    assert all(o.label == "Group" for o in ch.accepted) and all(s.option.label == "Group" for s in ch.options)
    assert pick("Which mitigations address T1?", cat, kinds=("Nope",)).status == K.NO_MATCH


def test_direction_from_option(cat):
    ch = pick("Which groups use T1?", cat)
    assert ch.status == K.ACCEPTED and key(ch.accepted[0]) == ("USES", "in", "Group")
    back = pick("Which techniques does G1 use?", cat, kinds=("Group",), mentions=("G1",))
    assert key(back.accepted[0]) == ("USES", "out", "Technique")


# -- K3 ---------------------------------------------------------------------


def test_card_word_accepted_without_margin(cat):
    ch = pick("Which mitigations are there for T1?", cat, values=None)  # no fitted value at all
    assert ch.status == K.ACCEPTED and ch.rule == "K3.kind" and key(ch.accepted[0]) == ("MITIGATES", "in", "Mitigation")
    named = pick("What mitigates T1?", cat, values=None)
    assert named.status == K.ACCEPTED and named.rule == "K3.relation"


def test_card_word_refused_when_another_relations_verb_is_written(cat):
    # a mitigation has one option that reaches a technique; the question's verb is another relation's
    cat.model.labels["Mitigation"].options.append(
        opt("Mitigation", "MITIGATES", "out", "Technique", "the techniques this mitigation reduces risk from"))
    ok = pick("Which techniques does M1 mitigate?", cat, kinds=("Mitigation",), mentions=("M1",))
    assert ok.status == K.ACCEPTED
    clash = pick("Which techniques does M1 use?", cat, kinds=("Mitigation",), mentions=("M1",))
    assert clash.status == K.REFUSED and clash.rule == "K3.conflict"
    assert K.vstem("uses") == K.vstem("used") == K.vstem("using") == K.vstem("use")


def test_foreign_kind_refuses(cat):
    other = Catalog(CardModel("other", "test", "cypher", {"Pattern": LabelModel("Pattern", "x")}, {}, 3, "card"))
    ch = K.choose("Which patterns map to T1, and which mitigations apply?", mentions=("T1",), kinds=("Technique",),
                  catalog=cat, other_catalogs=[other])
    assert ch.status == K.REFUSED and ch.rule == "K4.foreign"


def test_search_never_overrules_card_word(cat):
    # every other word points at USES; the kind word still decides
    ch = pick("Which mitigations cover T1, widely relied upon by many?", cat, values=(0.0, 1.0))
    assert ch.status == K.ACCEPTED and ch.rule.startswith("K3")


# -- K4 ---------------------------------------------------------------------


def test_asked_kind_drops_other_targets(cat):
    assert K.asked_kinds("Which software uses the technique T1?", cat, mentions=("T1",), own=("Technique",)) == ("Software",)
    ch = pick("Which software relies on T1?", cat, values=(0.0, 1.0))
    assert key(ch.accepted[0]) == ("USES", "in", "Software")
    # a longer kind word uses up its words; a separate shorter one still counts
    assert set(K.asked_kinds("Which technique has this sub technique?", _sub(cat))) == {"Technique", "SubTechnique"}
    assert K.asked_kinds("Which sub techniques exist?", _sub(cat)) == ("SubTechnique",)
    # no kind word: nothing is dropped, every option of the kind is scored
    free = pick("What relies on T1?", cat, values=(0.0, 1.0))
    assert not free.asked_kinds


# -- K5 ---------------------------------------------------------------------


def test_query_drops_entity_mention(cat):
    ch = pick("How is Remote Software Use reduced in risk?", cat, mentions=("Remote Software Use",), values=(0.0, 1.0))
    assert "Remote Software Use" not in ch.query and "software" not in ch.query.lower()
    assert not ch.asked_kinds  # "Software" inside the name is not an asked kind


def test_one_index_with_find_schema(cat):
    index, options = K.option_index(cat, "all")
    docs = [d for d in cat.search_documents() if d["kind"] == "relation"]
    assert len(options) == len(docs)
    assert {(o.label, o.relation, o.direction, o.target) for o in options} == \
        {(d["label"], d["name"], d["direction"], d["target"]) for d in docs}


# -- K6 ---------------------------------------------------------------------


def test_top_option_needs_floor_and_margin(cat):
    q = "What reduces the risk from T1?"
    assert pick(q, cat, values=None).status == K.REFUSED and pick(q, cat, values=None).rule == "G4"
    clear = pick(q, cat, values=(0.1, 1.05))
    assert clear.status == K.ACCEPTED and clear.rule == "K6" and key(clear.accepted[0]) == ("MITIGATES", "in", "Mitigation")
    assert pick(q, cat, values=(999.0, 1.05)).rule == "K6.floor"


# -- K7 ---------------------------------------------------------------------


def _tie(cat):
    ch = pick("What uses or mitigates T1?", cat, values=(0.0, 50.0))  # a huge margin: three options tie
    return ch


def test_near_tie_runs_both_equal_answers(cat):
    ch = pick("Which technique is a variant of T1?", cat, values=(0.1, 50.0))
    assert ch.status == K.TIE and len(ch.accepted) == 2
    ran = []
    done = K.settle(ch, lambda o: ran.append(key(o)) or {"T9"})
    assert len(ran) == 2 and done.status == K.ACCEPTED and done.rule == "K7.equal"


def test_near_tie_different_no_fast_answer(cat):
    ch = pick("Which technique is a variant of T1?", cat, values=(0.1, 50.0))
    done = K.settle(ch, lambda o: {"T2"} if o.direction == "in" else {"T3"})
    assert done.status == K.REFUSED and done.rule == "K7.differ" and not done.accepted


def test_three_way_tie_no_fast_answer(cat):
    ch = _tie(cat)
    assert ch.status == K.REFUSED and ch.rule == "K7.many"


# -- K8 ---------------------------------------------------------------------


def test_noun_entry_never_binds_relation(cat):
    assert K.verb_phrase("protect against") and K.verb_phrase("rely on")
    assert not K.verb_phrase("tool") and not K.verb_phrase("countermeasure") and not K.verb_phrase("defensive measure")
    # "tool" is an alias of two relations; under the verbs-only list it matches nothing
    assert pick("What tool is there for T1?", cat, aliases="verbs", values=(0.0, 1.0)).status == K.NO_MATCH
    assert pick("What tool is there for T1?", cat, aliases="all", values=(0.0, 1.0)).status != K.NO_MATCH


# -- K9 ---------------------------------------------------------------------


def test_option_fills_answer_kind(cat):
    ch = pick("What can protect against T1?", cat, values=(0.1, 1.05))
    assert ch.status == K.ACCEPTED and ch.accepted[0].target == "Mitigation" and ch.accepted[0].direction == "in"


# -- K10 --------------------------------------------------------------------


def test_no_entity_no_relation(cat):
    assert pick("Which mitigations are there?", cat, kinds=(), mentions=()).status == K.NO_MATCH


# -- K11 --------------------------------------------------------------------


def test_decider_orders_options_only(cat):
    ch = pick("What uses or mitigates T1?", cat, values=(0.0, 50.0))
    last = key(ch.options[-1].option)
    moved = K.reorder(ch, [last])
    assert key(moved.options[0].option) == last
    assert moved.status == ch.status and moved.accepted == ch.accepted and moved.rule == ch.rule
