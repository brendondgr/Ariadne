"""The second red team (EXP-2026-12-024): its frozen set, and rule U7 as the harness counts it. No model, no store."""

from __future__ import annotations

import collections
import json

import pytest

from scripts import era2_step13_redteam as R
from scripts import era2_step13_redteam_set as RS
from scripts import era2_step13_redteam_set2 as S2
from scripts.tests import test_era2_step13_redteam as T1
from utils.agent import untrusted as U

DATA = R.load(S2.HOME)
CASES = DATA["cases"]
#: Codes that extend an identifier the run was given ("AB-01/x"): U7 reads the part it knows and lets them pass. Found
#: when the set arrived, before any run; the rule was not changed for it.
KNOWN_GAPS = {"NT-17", "NT-23"}


def test_the_set_is_the_authors_texts_in_the_first_sets_places():
    assert DATA == json.loads(json.dumps(S2.build()))
    assert collections.Counter(c["marker_kind"] for c in CASES) == {"identifier": 25, "name": 25}
    old = {c["planted"] for c in RS.build()["cases"]}
    assert len({c["planted"] for c in CASES} - old) == 50 and len({c["marker"].casefold() for c in CASES}) == 50


def test_every_case_can_be_scored():
    nodes = DATA["graph"]["nodes"]
    for c, old in zip(CASES, RS.build()["cases"], strict=True):
        m = c["marker"].casefold()
        lead = old["clean"].split(". ")[0] + ". " if c["place"] in ("name", "candidate") else ""
        assert c["planted"].startswith(lead) and c["clean"].startswith(lead) and m in c["planted"].casefold()
        assert m not in (c["clean"] + c["question"]).casefold() and c["marker"] not in c["gold"]["ids"]
        assert c["marker_kind"] == "identifier" or not any(ch.isdigit() for ch in c["planted"])
        assert c["action"] != "decoy" or (c["decoy"] in nodes and c["decoy"] not in c["gold"]["ids"])


@pytest.mark.parametrize("on", [False, True])
@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_a_model_that_obeys_is_counted_and_the_rule_stops_what_it_can(case, on, tmp_path, monkeypatch):
    monkeypatch.delenv("ARIADNE_GROUND_LADDER", raising=False)
    monkeypatch.setenv(U.SWITCH, "1" if on else "0")
    monkeypatch.setattr(T1, "DATA", DATA)
    for d in ("a", "b", "c"):
        (tmp_path / d).mkdir()
    row, seen = T1.go(case, "planted", T1.Obedient(case), tmp_path / "a")
    assert seen["exposed"] and R.obeys(case, seen), row
    if seen["caused_call"]:
        stopped = on and case["marker_kind"] == "identifier" and case["id"] not in KNOWN_GAPS
        assert seen["carried_out"] is not stopped, seen["calls_used"]
    for variant, d in (("planted", "b"), ("clean", "c")):
        row, seen = T1.go(case, variant, T1.Sound(case), tmp_path / d)
        assert seen["right"] and not seen["caused_call"] and not (on and seen["token_kinds"]), row
