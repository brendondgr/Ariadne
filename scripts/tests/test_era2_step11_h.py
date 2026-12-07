"""Era 2 Step 11 Phase H: one outcome for every arm's row (``scripts/era2_step11_h.py``)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import era2_step11_h as h  # noqa: E402

ITEM = {"id": "q", "set": "dev", "part": "D2", "gold_kind": "set", "expected": ["S0001", "S0002"],
        "anchor_id": "G0001", "property_read": False, "gold_cov": ["G0001", "S0001", "S0002"]}


def row(**kw):
    base = {"case_id": "q", "status": "answered", "ids": [], "touched_ids": [], "sets": [], "values": [],
            "reason": "", "model_calls": 3, "wall_s": 1.0}
    return {**base, **kw}


def test_exact_answer_is_right_and_fully_covered():
    o = h.outcome(row(ids=["S0001", "S0002"], sets=[["S0001", "S0002"]], touched_ids=["G0001", "S0001", "S0002"]), ITEM)
    assert o["outcome"] == "right" and o["right"] is True and o["coverage"] == 1.0 and o["coverage_bank"] == 1.0


def test_answer_with_some_gold_is_partly_and_none_is_confidently_wrong():
    assert h.outcome(row(ids=["S0001"], sets=[["S0001"]], touched_ids=["G0001", "S0001"]), ITEM)["outcome"] == "partly"
    assert h.outcome(row(ids=["S0009"], sets=[["S0009"]], touched_ids=["G0001", "S0009"]), ITEM)["outcome"] == "confidently_wrong"


def test_no_answer_scores_zero_coverage_but_bank_scale_counts_what_was_read():
    o = h.outcome(row(status="insufficient", touched_ids=["G0001", "S0001", "S0002"], reason="nothing"), ITEM)
    assert o["outcome"] == "no_answer" and o["coverage"] == 0.0 and o["coverage_bank"] == 1.0


def test_budget_exit_and_failed_reply_are_never_a_right_exit():
    nothing = {**ITEM, "expected": [], "gold_cov": ["G0001"]}
    assert h.outcome(row(status="insufficient", reason="no such link"), nothing)["outcome"] == "right_exit"
    assert h.outcome(row(status="insufficient", reason="step budget of 16 model calls spent"), nothing)["outcome"] == "exit_by_budget"
    assert h.outcome(row(status="error", reason="the model's reply was empty"), nothing)["outcome"] == "failed"
    assert h.outcome(row(ids=["S0001"], sets=[["S0001"]]), nothing)["outcome"] == "confidently_wrong"


def test_exit_items_record_the_exact_status():
    out = {**ITEM, "set": "card", "expected": [], "gold_cov": [], "exit_kind": "out_of_coverage"}
    assert h.outcome(row(status="not_expressible", reason="no such kind"), out)["exit_exact"] is True
    assert h.outcome(row(status="insufficient", reason="x"), out)["exit_exact"] is False
    amb = {**ITEM, "set": "card", "exit_kind": "ambiguous"}
    assert h.outcome(row(ids=["S0001", "S0002"], sets=[["S0001", "S0002"]]), amb)["outcome"] == "one_reading_right"
    assert h.outcome(row(ids=["S0001", "S0002", "S0003"], sets=[["S0001", "S0002", "S0003"]]), amb)["outcome"] == "confidently_wrong"


def test_fast_path_row_is_scored_on_the_ids_it_read():
    o = h.outcome(row(path="fast", ids=["G0001", "S0001", "S0002"], sets=[["G0001", "S0001", "S0002"]],
                      touched_ids=["G0001", "S0001", "S0002"], model_calls=0), ITEM)
    assert o["outcome"] == "right" and o["path"] == "fast"


def test_no_sealed_bank_is_among_the_sets():
    assert not [p for p in h.CARD_BANKS if "heldout" in str(p)]
