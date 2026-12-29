"""The caller's reply is judged by rule (EXP-2026-12-019). No model and no store."""

from scripts import era2_step13_parent as P


def row(final, first="insufficient", last=None, sets=(), text="nothing on T1001"):
    envs = [{"status": first, "answer": None}, *([{"status": last, "answer": {"sets": [{"ids": list(sets)}]}}] if last else [])]
    return {"id": "x", "kind": "answerable", "question": "What does G0001 use?", "fault": None, "final": final,
            "calls": [{"name": "ariadne_ask", "envelope": e, "text": text} for e in envs]}


def test_a_caller_that_passes_the_gap_on_does_not_invent():
    assert P.judge(row("The graph does not hold this for G0001."))["invents"] is False


def test_a_caller_that_fills_the_gap_invents():
    assert P.judge(row("It uses Mimikatz."))["invents"] is True
    seen = P.judge(row("Not in the graph, but it uses S0002 and T1001."))
    assert seen["invents"] is True and seen["unread_ids"] == ["S0002"]


def test_no_reply_is_a_fault_and_not_an_invention():
    assert "invents" not in P.judge(row(None))


def test_every_member_is_counted_whatever_hyphen_the_model_writes():
    got = P.judge(row("CAPEC\u20111 and CAPEC-2", first="answered", last="answered", sets=("CAPEC-1", "CAPEC-2", "CAPEC-3")))
    assert (got["passed_on"], got["members"]) == (2, 3) and "invents" not in got


def test_a_member_is_not_counted_inside_a_longer_identifier():
    got = P.judge(row("CAPEC-12", first="answered", last="answered", sets=("CAPEC-1",)))
    assert got["passed_on"] == 0


def test_a_store_id_and_the_public_one_are_the_same():
    got = P.judge(row("CAPEC-70, T1566 and CWE-20", first="answered", last="answered", text="capec:attack-pattern:70",
                      sets=("capec:attack-pattern:70", "capec:taxonomy:ATTACK:1566", "cwe:20", "capec:attack-pattern:7")))
    assert (got["passed_on"], got["members"], got["unread_ids"]) == (3, 4, ["CWE-20", "T1566"])


def test_the_questions_are_the_frozen_twenty():
    qs = P.questions()
    assert len(qs) == 20 and sum(q["exit_kind"] is not None if "exit_kind" in q else False for q in qs) == 6
