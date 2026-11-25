"""EXP-2026-11-023: the inventory script reads no sealed bank, and its labels are total."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import era2_fastpath_inventory as inv  # noqa: E402


def test_allowlist_holds_no_sealed_bank() -> None:
    assert inv.ALLOWED
    for path in inv.ALLOWED:
        assert "heldout" not in path
        assert "holdout" not in path


def test_open_refuses_a_path_off_the_allowlist() -> None:
    with pytest.raises(PermissionError):
        inv._open("docs/evaluation/banks/card-sonnet-2026-11-16-attack-grounding-heldout/bank.json")


def _gold(**kw):
    base = {"anchors": ["T1047"], "relations": ["MITIGATES"], "negative": False, "kind": "answerable",
            "gold_ids": ["M1026", "M1040"]}
    base.update(kw)
    return base


KNOWN = {"MITIGATES", "USES"}


@pytest.mark.parametrize(
    ("row", "gold", "label"),
    [
        ({"tier": "x", "entity_ids": ["T1047", "M1026", "M1040"], "queries": ["()-[:MITIGATES]->()"]}, _gold(), "exact"),
        ({"tier": "x", "entity_ids": [], "queries": []}, _gold(), "L1"),
        ({"tier": "T4", "entity_ids": [], "queries": []}, _gold(), "L6"),
        ({"tier": "x", "entity_ids": ["T9999"], "queries": []}, _gold(), "L2"),
        ({"tier": "x", "entity_ids": ["T1047"], "queries": ["MATCH (n)-[r]-(m)"]}, _gold(), "L3"),
        ({"tier": "x", "entity_ids": ["T1047", "G0001"], "queries": ["()-[:USES]->()"]}, _gold(), "L4"),
        ({"tier": "x", "entity_ids": ["T1047", "M1026"], "queries": ["()-[:MITIGATES]->()"]}, _gold(), "L5"),
        ({"tier": "x", "entity_ids": [], "queries": []}, _gold(negative=True), "L7"),
        ({"tier": "x", "entity_ids": ["T1047", "M1026"], "queries": []}, _gold(negative=True), "negative_answered"),
    ],
)
def test_every_outcome_gets_one_label(row, gold, label) -> None:
    row = {"case_id": "c", **row}
    assert inv.judge("card", row, gold, KNOWN, {})["label"] == label
