"""The audit of the scoring, made after the run: what the readers say about replies scored a miss, and the gates with that taken over. Writes audit.json.

    UV_NO_SYNC=1 uv run python <this file>

A reader saw one reply for each question, way and outcome, without the way and without how it was scored. The verdict is taken over for the
other repeats of that way on that question with the same outcome. Two corrections: "both ways" for replies scored wrong or partly right alike,
and "only wrong", which is one-sided and is not used.
"""
import random
from collections import Counter

from common import ARMS, CROSS, LAYOUTS, MAIN, RUNS, WAYS, by_code, load, questions, write
from measure import PAIRS, table, way

from utils.study.score import LAYOUT_PAIRS


def chosen(scored, exact, open_then):
    """What was read: every miss once for each way, question and outcome, and some exact replies, drawn and mixed with seed 15.

    ``open_then`` are replies still waiting for the blind reader when the packet was made (two-database test only): they aren't in it.
    """
    rng = random.Random(15)
    scored = [s | {"outcome": "open"} if f"{s['way']}/{s['repeat']}/{s['id']}" in open_then else s for s in scored]
    rng.shuffle(scored)
    once = {}
    for s in scored:
        once.setdefault((s["way"], s["id"], s["outcome"]), s)
    miss = [s for s in once.values() if s["outcome"] not in ("exact", "right_refusal", "open")]
    out = miss + [s for s in once.values() if s["outcome"] == "exact"][:exact]
    rng.shuffle(out)
    return {str(n): {k: s[k] for k in ("way", "repeat", "id", "outcome", "dataset")} for n, s in enumerate(out, 1)}


def read(prefix, parts, scored, exact, open_then=()):
    key, out = load(ARMS / f"{prefix}-audit-key.json"), []
    assert key == chosen(scored, exact, open_then)
    for k in range(1, parts + 1):
        for i in load(ARMS / f"{prefix}-audited-part{k}.json")["items"]:
            x = key[str(i["item"])]
            out.append({"way": x["way"], "id": x["id"], "scored": x["outcome"], "verdict": i["verdict"], "none": i["known_answer_count"] == 0,
                        "doubtful": i["known_answer_doubtful"], "cut": i["known_answer_count"] > 80})
    assert len(out) == len(key) == len({(x["way"], x["id"], x["scored"]) for x in out})
    return out


def corrected(scored, items, asked, which):
    said = {(x["way"], x["id"], x["scored"]): x["verdict"] for x in items}
    out = []
    for s in scored:
        if s["outcome"] in which and said.get((s["way"], s["id"], s["outcome"])) == "right":
            s = s | {"outcome": "exact" if asked[s["id"]]["expected_exit"] == "answer" else "right_refusal", "confident_error": False}
        out.append(s)
    return out


def counts(items):
    miss = [x for x in items if x["scored"] != "exact"]
    given = [x for x in miss if not x["none"] and x["scored"] in ("wrong", "partly")]
    called = lambda v: {w: n for w, n in sorted(Counter(x["way"] for x in v if x["verdict"] == "right").items())}  # noqa: E731
    return {"replies read": len(items), "scored exact": len(items) - len(miss), "of these called right": sum(x["verdict"] == "right" for x in items if x["scored"] == "exact"),
            "known answers a reader doubts": sum(x["doubtful"] for x in items), "replies whose known answer was shown in part (over 80)": sum(x["cut"] for x in items),
            "misses read": len(miss), "misses with a known answer, scored wrong or partly right": len(given), "of these called right ": sum(x["verdict"] == "right" for x in given),
            "called right, scored partly right": called([x for x in given if x["scored"] == "partly"]), "called right, scored wrong": called([x for x in given if x["scored"] == "wrong"]),
            "every combination": [{"known answer": "none" if n else "there is one", "scored": s, "reader": v, "replies": c}
                                  for (n, s, v), c in sorted(Counter((x["none"], x["scored"], x["verdict"]) for x in items).items())]}


if __name__ == "__main__":
    BOTH, ONE = ("wrong", "partly"), ("wrong",)
    asked, scored = questions(MAIN), load(RUNS / "main/scores.json")["scored"]
    items = read("main", 3, scored, 50)
    name = {i for i, q in asked.items() if not by_code(q)}
    main = {"reading": counts(items), "runs scored a miss": sum(s["outcome"] not in ("exact", "right_refusal") for s in scored)}
    for label, which in (("both ways", BOTH), ("only wrong, not used", ONE)):
        c = corrected(scored, items, asked, which)
        main[label] = {"all": table(c, WAYS, PAIRS), "by name": table([s for s in c if s["id"] in name], WAYS, PAIRS),
                       "by code": table([s for s in c if s["id"] not in name], WAYS, PAIRS),
                       "questions that ask for a number": {w: way([s for s in c if s["group"] == "count"], w) for w in WAYS}}
    asked, scored = questions(CROSS), load(RUNS / "cross/scores.json")["scored"]
    items, name = read("cross", 1, scored, 20, load(ARMS / "cross-verdicts.json")), {i for i, q in asked.items() if not by_code(q)}
    c = corrected(scored, items, asked, BOTH)
    cross = {"reading": counts(items), "both ways": {"all": table(c, LAYOUTS, LAYOUT_PAIRS, gated=False),
                                                     "by name": table([s for s in c if s["id"] in name], LAYOUTS, LAYOUT_PAIRS, gated=False)}}
    write("audit.json", {"main": main, "cross": cross})
