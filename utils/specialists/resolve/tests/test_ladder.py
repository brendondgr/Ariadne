"""The entity ladder against its rules (docs/era-2-expansion/grounding-and-routing.md, L1-L10).

Every test here is named in that document's § 8. The graph is a small made-up one, so nothing
depends on the loaded stores.
"""

from __future__ import annotations

import inspect
import json

import pytest

from utils.specialists.resolve import ladder as L
from utils.specialists.schema import namesearch as ns

G1 = [
    ("T1", "Technique", "Process Injection", "Code is injected into a running process.", []),
    ("T2", "Technique", "Phishing", "A message tricks a person into acting.", []),
    ("T3", "Technique", "Spear Phishing", "A targeted message tricks one person.", []),
    ("T4", "Technique", "Remote Services", "Logging in over a remote service.", []),
    ("G1", "Group", "Play", "A ransomware group.", []),
    ("S1", "Software", "Playcrypt", "Ransomware that encrypts files.", ["Play"]),
    ("G2", "Group", "Bear One", "An espionage group.", ["Cozy Bear", "Sofa Team"]),
    ("S2", "Software", "Shell Core", "A downloader.", ["Sofa Team"]),
    ("S3", "Software", "Software", "A tool literally named Software.", []),
    ("S4", "Software", "Malware", "A tool literally named Malware.", []),
]
#: Names the ranked index has no word for, very short names, and names that open with an article.
G3 = [
    ("N1", "Model", "DC-9", "", []),
    ("N2", "Drug", "NS", "", []),
    ("N3", "City", "北京", "", []),
    ("N4", "Tool", "At", "Schedules a job at a time.", []),
    ("N5", "Film", "The Matrix", "A film.", []),
    ("N6", "Film", "Matrix Rising", "Another film.", []),
    ("N7", "Step", "", "", []),
    ("kind:step:8", "Step", "No", "", []),
]
#: Ids that are words, or numbers, and one that is another entity's name.
G4 = [
    ("enterprise-attack", "Matrix", "Enterprise Matrix", "", []),
    ("4711", "Order", "First order", "", []),
    ("nova", "Group", "Star Crew", "", []),
    ("S9", "Software", "Nova", "", []),
    ("S10", "Software", "Orbit", "", ["Tide"]),
    ("tide", "Group", "Sea Crew", "", []),
    ("K7", "Tool", "S9", "", []),
    ("solo", "Tool", "solo", "", []),
    ("ab-c", "Tool", "One", "", []),
]
G2 = [("PAT-1", "Pattern", "Flooding", "Many requests exhaust a resource.", [])]


@pytest.fixture(autouse=True)
def tiny_graphs(tmp_path, monkeypatch):
    for ds, rows in (("g1", G1), ("g2", G2), ("g3", G3), ("g4", G4)):
        d = tmp_path / "data" / "graphs" / ds / "canonical"
        d.mkdir(parents=True)
        (d / "nodes.jsonl").write_text("\n".join(
            json.dumps({"id": i, "label": lab, "name": name,
                        "properties": {"description": desc, "aliases": al}})
            for i, lab, name, desc, al in rows))
    monkeypatch.setattr(ns, "REPO", tmp_path)
    monkeypatch.delenv("ARIADNE_GROUND_NONE", raising=False)
    for cached in (ns.index_for, ns.descriptions_for, L.exact_index):
        cached.cache_clear()
    yield
    for cached in (ns.index_for, ns.descriptions_for, L.exact_index):
        cached.cache_clear()


def g(text, scope="question", **kw):
    return L.ground(text, scope=scope, datasets=kw.pop("datasets", ("g1", "g2")), **kw)


def held(ds, value):
    return L.lookup_id(ds, value) is not None


# -- L1 ---------------------------------------------------------------------


def test_fast_path_and_lookup_share_one_ladder():
    from utils.agent.tools import Tools
    from utils.planner import canonical

    assert "_ladder.ground(" in inspect.getsource(canonical.deterministic_fill)
    assert "L.ground(" in inspect.getsource(Tools._resolve_by_ladder)


def test_same_input_same_status():
    for text, scope in (("What does Cozy Bear use?", "question"), ("some remote login thing", "phrase")):
        assert g(text, scope).to_dict() == g(text, scope).to_dict()


# -- L2 ---------------------------------------------------------------------


def test_exactly_one_status():
    texts = ["What is Process Injection?", "What does Sofa Team use?", "logging in remotely", "zzzz qqqq"]
    for t in texts:
        assert g(t).status in L.STATUSES
    assert g("x", ids={"g1": ("T9",)}, id_exists=held).status == L.NOT_FOUND


def test_status_carries_its_evidence():
    found = g("What does Cozy Bear use?")
    assert found.entity.entity_id == "G2" and found.how == "alias" and found.entity.text == "Cozy Bear"
    assert found.rule and found.to_dict()["matches"][0]["matched"] == "Cozy Bear"
    cands = g("logging in remotely")
    assert cands.status == L.CANDIDATES and all(m.how == "ranked" for m in cands.matches) and cands.scores


# -- L3 ---------------------------------------------------------------------


def test_written_id_found():
    r = g("What is T1?", ids={"g1": ("T1",)}, id_exists=held)
    assert r.status == L.FOUND and r.how == "id" and r.entity.name == "Process Injection"


def test_absent_id_not_found_never_name_searched():
    # the text also holds a complete name: an absent id is still not searched by name
    r = g("T9 Process Injection", ids={"g1": ("T9",)}, id_exists=held)
    assert r.status == L.NOT_FOUND and r.missing_ids == ("T9",) and not r.matches


def test_id_of_another_graph():
    r = g("What is PAT-1?", ids={"g1": ("PAT-1",)}, id_exists=held)
    assert r.status == L.FOUND and r.entity.dataset == "g2" and r.entity.entity_id == "PAT-1"


def test_id_written_skips_name_rung():
    r = g("How does T1 relate to Phishing?", ids={"g1": ("T1",)}, id_exists=held)
    assert r.status == L.FOUND and [m.entity_id for m in r.matches] == ["T1"]
    two = g("T1 and T4", ids={"g1": ("T1", "T4")}, id_exists=held)
    assert [m.entity_id for m in two.matches] == ["T1", "T4"]


def w(text, **kw):
    return g(text, "phrase", datasets=("g4",), ids={"g4": L.held_ids(text, "g4")}, **kw)


@pytest.mark.parametrize(("text", "eid"), [("enterprise-attack", "enterprise-attack"), (" Enterprise-Attack ", "enterprise-attack"),
                                           ("4711", "4711"), ("S10", "S10"), ("solo", "solo")])
def test_a_phrase_that_is_an_id_from_end_to_end_is_that_id(text, eid):
    r = w(text)
    assert (r.status, r.how, r.rule, r.entity.entity_id) == (L.FOUND, "id", "L3", eid)


@pytest.mark.parametrize("text", ["the enterprise-attack", "enterprise attack", "enterprise-attack matrix", "enterprise", "abc", ""])
def test_a_part_of_a_phrase_or_another_spelling_is_not_an_id_without_a_digit(text):
    assert all(m.how != "id" for m in w(text).matches)


def test_a_question_is_never_read_as_one_id():
    assert g("nova", datasets=("g4",)).how != "id"


@pytest.mark.parametrize(("text", "both"), [("Nova", {("nova", "id"), ("S9", "name")}), ("Tide", {("tide", "id"), ("S10", "alias")}),
                                            ("S9", {("S9", "id"), ("K7", "name")})])
def test_an_id_that_is_also_another_entitys_name_shows_both(text, both):
    r = w(text)
    assert r.status == L.AMBIGUOUS
    assert {(m.entity_id, m.how) for m in r.matches} == both


def test_a_kind_settles_it_and_the_other_entity_is_still_told():
    r = w("Nova", kinds=["Software"])
    assert (r.status, r.entity.entity_id, [m.entity_id for m in r.settled]) == (L.FOUND, "S9", ["nova"])
    r = w("Nova", kinds=["Group"])
    assert (r.status, r.entity.entity_id, [m.entity_id for m in r.settled]) == (L.FOUND, "nova", ["S9"])


def test_a_whole_id_of_another_kind_than_asked_is_found_and_marked():
    r = w("enterprise-attack", kinds=["Tool"])
    assert r.status == L.FOUND
    assert r.kind_mismatch


# -- L4 ---------------------------------------------------------------------


def test_complete_name_found():
    r = g("What mitigations address process injection?")
    assert r.status == L.FOUND and r.how == "name" and r.entity.entity_id == "T1"


def test_alias_found():
    r = g("Which tools does cozy bear use?")
    assert r.status == L.FOUND and r.how == "alias" and r.entity.entity_id == "G2"


def test_entity_with_no_rankable_word_is_found():
    for eid, name in (("N1", "DC-9"), ("N2", "NS"), ("N3", None)):
        by_id = g(eid, "phrase", datasets=("g3",), ids={"g3": L.held_ids(eid, "g3")})
        assert (by_id.status, by_id.entity.entity_id, by_id.how) == (L.FOUND, eid, "id")
        if name:
            by_name = g(name, "phrase", datasets=("g3",))
            assert (by_name.status, by_name.entity.entity_id, by_name.how) == (L.FOUND, eid, "name")
    assert not held("g3", "N7") and not held("g3", "kind:step:8")      # no name, and a composite id: as before
    assert [c.entity_id for c in ns.search_in("g3", "matrix film", top_k=8)] == ["N5", "N6"]    # ranking untouched


def test_short_name_only_as_the_whole_phrase():
    for phrase in ("At", "at"):
        got = g(phrase, "phrase", datasets=("g3",))
        assert (got.status, got.entity.entity_id) == (L.FOUND, "N4")
    for text, scope in (("the job At noon", "phrase"), ("Which jobs run At noon?", "question"), ("At", "question"),
                        ("Is NS sold in the city?", "question")):
        assert not any(m.how == "name" for m in g(text, scope, datasets=("g3",)).matches), text


def test_nested_name_dropped():
    r = g("What is Spear Phishing?")
    assert r.status == L.FOUND and r.entity.entity_id == "T3"


def test_one_word_needs_proper_noun():
    assert g("What is Phishing?").entity.entity_id == "T2"
    assert g("how do attackers use phishing emails").status != L.FOUND
    assert g("Which Phishing Kit Vendors exist?").status != L.FOUND  # inside a longer capitalised run


def test_schema_word_not_a_name():
    r = g("List the Software entries", schema_words={"g1": {"software"}})
    assert r.status != L.FOUND
    assert g("List the Software entries").status == L.FOUND  # without the card's words it is a name


# -- L5 ---------------------------------------------------------------------


def test_phrase_covered_by_name():
    for phrase in ("Phishing", "the Phishing technique", "technique Remote Services", "Cozy Bear"):
        assert g(phrase, "phrase").status == L.FOUND, phrase


def test_article_that_belongs_to_the_name():
    for phrase in ("The Matrix", "the matrix", "The Matrix film", "the film The Matrix"):
        got = g(phrase, "phrase", datasets=("g3",))
        assert (got.status, got.entity.entity_id) == (L.FOUND, "N5"), phrase
    assert g("the DC-9", "phrase", datasets=("g3",)).entity.entity_id == "N1"
    assert g("Matrix", "phrase", datasets=("g3",)).status == L.CANDIDATES     # the article is part of the name


def test_name_inside_longer_phrase_is_contained_candidate():
    r = g("credentials stolen through Remote Services", "phrase")
    assert r.status == L.CANDIDATES and r.rule == "L5"
    assert r.matches[0].entity_id == "T4" and r.matches[0].contained
    assert g("credentials stolen through Remote Services", "question").status == L.FOUND


# -- L6 ---------------------------------------------------------------------


def test_two_exact_matches_ambiguous():
    r = g("How does Process Injection relate to Remote Services?")
    assert r.status == L.AMBIGUOUS and {m.entity_id for m in r.matches} == {"T1", "T4"}


def test_kind_filter_settles_collision():
    r = g("Which groups use Play?", kinds=["Software"])
    assert r.status == L.FOUND and r.entity.entity_id == "S1" and r.rule == "L6.2"
    assert [m.entity_id for m in r.settled] == ["G1"]


def test_name_over_alias():
    r = g("Which groups use Play?")
    assert r.status == L.FOUND and r.entity.entity_id == "G1" and r.rule == "L6.3"
    assert [m.entity_id for m in r.settled] == ["S1"]


def test_shared_alias_ambiguous():
    r = g("What does Sofa Team use?")
    assert r.status == L.AMBIGUOUS and {m.entity_id for m in r.matches} == {"G2", "S2"}


# -- L7 ---------------------------------------------------------------------


def test_ranked_match_is_candidates_never_found():
    r = g("code injected into a running process")  # one entity far ahead of the rest
    assert r.status == L.CANDIDATES and r.matches[0].entity_id == "T1"
    assert ns.resolve_in("g1", "code injected into a running process") is not None  # today's rule accepts it


def test_at_most_eight_candidates():
    assert L.TOP_K == 8
    assert len(g("a message tricks a person into a remote service process group tool").matches) <= 8


# -- L8 ---------------------------------------------------------------------


def test_no_hits_is_none():
    r = g("zzzz qqqq")
    assert r.status == L.NONE and not r.matches


def test_fitted_none_rule_needs_section_7(monkeypatch):
    assert L.none_rule() is None
    assert g("logging in remotely").status == L.CANDIDATES  # weak, but no fitted value: no rule
    monkeypatch.setenv("ARIADNE_GROUND_NONE", "999,0")
    r = g("logging in remotely")
    assert r.status == L.NONE and r.rule == "L8.fitted"
    assert g("What is Phishing?").status == L.FOUND  # exact evidence is never touched by the rule


# -- L9 ---------------------------------------------------------------------


def test_kinds_only_from_caller_or_accepted_relation():
    assert "kinds" in inspect.signature(L.ground).parameters
    free = g("ransomware that encrypts files")
    assert {m.label for m in free.matches} >= {"Software", "Group"}
    only = g("ransomware that encrypts files", kinds=["Group"])
    assert only.matches and {m.label for m in only.matches} == {"Group"}


def test_filter_keeps_only_exact_match_marked_mismatch():
    r = g("What mitigates Process Injection?", kinds=["Group"])
    assert r.status == L.FOUND and r.entity.entity_id == "T1" and r.kind_mismatch
    assert not g("What mitigates Process Injection?", kinds=["Technique"]).kind_mismatch


# -- L10 --------------------------------------------------------------------


def test_decider_reorders_candidates_only():
    r = g("a message tricks a person")
    assert r.status == L.CANDIDATES and len(r.matches) >= 2
    last = r.matches[-1].entity_id
    moved = L.reorder(r, [last])
    assert moved.status == L.CANDIDATES and moved.matches[0].entity_id == last
    assert sorted(m.entity_id for m in moved.matches) == sorted(m.entity_id for m in r.matches)
    found = g("What is Phishing?")
    assert L.reorder(found, ["T3"]) is found


# -- L11 --------------------------------------------------------------------

VOCAB = {"g1": {L.stem(w) for w in "technique group software mitigation mitigates uses tool".split()}, "g2": set()}


def test_question_rest_must_be_accounted_for():
    plain = g("Which groups use Remote Services?", card_words=VOCAB)
    assert plain.status == L.FOUND and plain.entity.entity_id == "T4"
    inside = g("Which groups rely on quietly hijacking someone's legitimate desktop login via Remote Services?",
               card_words=VOCAB)
    assert inside.status == L.CANDIDATES and inside.rule == "L11"
    assert inside.matches[0].entity_id == "T4" and inside.matches[0].contained
    # without the card's words the rule cannot be applied, and the name stands (today's behaviour)
    assert g("Which groups rely on quietly hijacking someone's legitimate desktop login via Remote Services?"
             ).status == L.FOUND


def test_card_and_function_words_are_explained():
    rest = L.unexplained("Which mitigations are there for the technique Process Injection in 2024?",
                         ["Process Injection"], VOCAB["g1"])
    assert rest == []
    assert L.unexplained("Pull up everything on Phishing", ["Phishing"], VOCAB["g1"]) == ["pull"]
    assert L.REST_MAX == 2


def test_held_id_of_any_scheme_is_an_identifier():
    assert L.held_ids("What is pat-1 exactly?", "g2") == ("PAT-1",)
    assert L.held_ids("What is Phishing?", "g1") == ()


# --------------------------------------------------------------------------- #
# L12: a look-up of a shortened name
# --------------------------------------------------------------------------- #

G5 = [("F1", "Food", "Maple Syrup", "", []), ("F2", "Food", "Maple Syrup-Grade A", "", []),
      ("F3", "Food", "Maple Syrup-Grade A Dark", "", []), ("F4", "Food", "Oat Milk", "", ["Oat Milk Barista"]),
      ("F5", "Shop", "Corner Maple Syrup", "", []), ("F6", "Food", "Rye", "", ["Rye Loaf Dark"]),
      ("F7", "Shop", "Maple Syrup-Grade A", "", [])]


@pytest.fixture
def foods(tmp_path):
    d = tmp_path / "data" / "graphs" / "g5" / "canonical"
    d.mkdir(parents=True)
    (d / "nodes.jsonl").write_text("\n".join(json.dumps(
        {"id": i, "label": lab, "name": name, "properties": {"aliases": al}}) for i, lab, name, _, al in G5))

    def longer(question, text):
        return [m.entity_id for m in L.longer_names(question, g(text, scope="phrase", datasets=("g5",)).entity)]
    return longer


def test_a_name_written_only_inside_a_longer_one_is_not_decided(foods):
    assert foods("Who sells maple syrup, grade A?", "Maple Syrup") == ["F2", "F7"]      # all that share the longer name
    assert foods("Who sells corner maple syrup?", "Maple Syrup") == ["F5"]              # the longer name may start earlier
    assert foods("Who sells corner maple syrup and Maple Syrup-Grade A?", "Maple Syrup") == ["F2", "F5", "F7"]
    assert foods("Who sells Rye Loaf Dark?", "Rye") == []                               # its own alias
    found = L.longer_names("Who sells Maple Syrup-Grade A Dark?", g("Maple Syrup", scope="phrase", datasets=("g5",)).entity)
    assert [(m.how, m.name, m.label) for m in found] == [("name", "Maple Syrup-Grade A Dark", "Food")]


def test_a_name_also_written_alone_stands(foods):
    assert foods("Is Maple Syrup-Grade A dearer than Maple Syrup?", "Maple Syrup") == []
    assert foods("Who sells Maple Syrup?", "Maple Syrup") == []
    assert foods("Who sells Maple Syrups?", "Maple Syrup") == []                         # whole words only


def test_a_name_the_question_does_not_write_stands(foods):
    assert foods("Who sells the sweet stuff from trees?", "Maple Syrup") == []
    assert foods("", "Maple Syrup") == []


def test_a_longer_name_of_the_same_entity_changes_nothing(foods):
    assert foods("Who sells Oat Milk Barista?", "Oat Milk") == []


def test_the_longest_name_is_the_one_shown(foods):
    assert foods("Who sells Maple Syrup-Grade A Dark?", "Maple Syrup") == ["F3"]
    assert foods("Who sells Maple Syrup-Grade A Dark?", "Maple Syrup-Grade A Dark") == []


def test_a_sentence_of_an_entry_is_found_by_its_words(tmp_path):
    """L13. What ``resolve_entity`` makes of it is tested in ``utils/agent/tests/test_other_texts.py``."""
    from utils.specialists.schema.namesearch import TextIndex

    path = tmp_path / "nodes.jsonl"
    path.write_text("".join(json.dumps(n) + "\n" for n in (
        {"id": "E1", "label": "Event", "name": "Harvest Fair", "properties": {
            "record": [{"source": "a/recipes/handed/in.html", "quote": "All are welcome. Recipes have to be handed in by the first frost."}]}},
        {"id": "E2", "label": "Event", "name": "Recipes Night", "properties": {"year": 1990, "description": "Recipes handed round."}})))
    index = TextIndex(path)
    hit, = index.search("recipes handed in")
    assert (hit.entity_id, hit.property, hit.text) == ("E1", "record", "Recipes have to be handed in by the first frost.")
    assert index.search("frost insurance") == [] and [h.entity_id for h in index.search("frost")] == ["E1"]
    assert [h.entity_id for h in index.search("fair frost")] == ["E1"] and index.search("harvest fair") == []
    assert index.search("frost", skip=["E1"]) == [] and index.search("frost", labels=["Person"]) == []
