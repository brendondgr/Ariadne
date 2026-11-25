"""Era 2 Step 10 Phase B: the fresh rewording set keeps its seal and its split."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import era2_fresh_set as fs  # noqa: E402

BANKS = REPO / "docs" / "evaluation" / "banks"
MEASURED = BANKS / f"{fs.BANK_NAME}-measured"
TUNING = BANKS / f"{fs.BANK_NAME}-tuning"


def test_measured_half_matches_its_seal() -> None:
    # The file is hashed, never parsed: the measured half stays unread until Phase H.
    seal = (MEASURED / "SEAL.md").read_text()
    want = re.search(r"sha256: `([0-9a-f]{64})`", seal).group(1)
    assert hashlib.sha256((MEASURED / "bank.json").read_bytes()).hexdigest() == want


def test_tuning_half_is_complete_and_balanced() -> None:
    qs = json.loads((TUNING / "bank.json").read_text())["questions"]
    assert len(qs) == 390
    by_base: dict[str, set[str]] = {}
    for q in qs:
        by_base.setdefault(q["base_id"], set()).add(q["tier"])
    answerable = [t for t in by_base.values() if not any(x.startswith("negative") for x in t)]
    assert len(answerable) == 60
    assert all(t == set(fs.WORDINGS) for t in answerable)


def test_used_banks_list_holds_no_sealed_bank() -> None:
    for rel in fs.USED:
        assert "heldout" not in rel and "holdout" not in rel and "measured" not in rel


def test_wrong_readings_come_from_the_tuning_half_only() -> None:
    tuning_ids = {q["id"] for q in json.loads((TUNING / "bank.json").read_text())["questions"]}
    wrong = json.loads((TUNING / "wrong_readings.json").read_text())
    assert wrong and all(w["id"] in tuning_ids for w in wrong)
    assert all(w["readings"][0]["kind"] == "right" for w in wrong)
