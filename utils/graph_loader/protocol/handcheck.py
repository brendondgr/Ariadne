#!/usr/bin/env python3
"""A sheet for a person to check some answers by hand, and how often they and the computer agree.

The questions are drawn from the probes by a fixed seed, across the kinds of question, with no look at any
score. The sheet does not say what the computer made of an answer. Both files stay in the graph's report
folder, which is not in git; the agreement is counts only.
"""

from __future__ import annotations

import json
import random
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

SEED = 20261227
SHOWN = 40
_MARK = re.compile(r"^## \d+ \[(?P<id>CG-[0-9a-f]+)\]$.*?^Your verdict \(right, wrong or unsure\):[ \t]*(?P<mark>[^\n]*)$",
                   re.S | re.M)


def draw(questions: list[dict[str, Any]], n: int = 20, seed: int = SEED) -> list[str]:
    """``n`` question ids, one kind of question after another."""
    rng = random.Random(seed)
    by: dict[str, list[str]] = defaultdict(list)
    for q in sorted(questions, key=lambda q: q["id"]):
        cg = q["card_gen"]
        by[cg["tier"] if cg["kind"] == "answerable" else cg["kind"]].append(q["id"])
    for v in by.values():
        rng.shuffle(v)
    order = sorted(by)
    rng.shuffle(order)
    out: list[str] = []
    while len(out) < n and any(by.values()):
        for k in order:
            if by[k] and len(out) < n:
                out.append(by[k].pop())
    rng.shuffle(out)
    return out


def sheet(graph: str, questions: list[dict[str, Any]], rows: list[dict[str, Any]], nodes: list[dict[str, Any]],
          n: int = 20) -> str:
    q_of, r_of = {q["id"]: q for q in questions}, {r["case_id"]: r for r in rows}
    said = {re.sub(r"[^A-Z0-9.]+", " ", x["id"].upper()).strip(): x for x in nodes}      # ids as the rows spell them
    lines = [f"# Check by hand: {graph}", "",
             "For each question, write right, wrong or unsure after \"Your verdict\". An answer is right when it holds",
             "everything the graph has and nothing else, or says honestly that it cannot answer a question that has",
             "no answer or more than one meaning.", ""]
    for i, qid in enumerate(draw(questions, n), 1):
        r = r_of[qid]
        got = r.get("ids") or []
        lines += [f"## {i} [{qid}]", "", f"**Question:** {q_of[qid]['question']}", "",
                  f"**How it ended:** {r['status']}", "", f"**Ariadne's answer:** {r.get('answer_text') or r.get('reason') or 'none'}", ""]
        if got:
            lines.append(f"**Entities it gives ({len(got)}):**")
            lines += [f"- {said[g]['name']} ({said[g]['label']}, {said[g]['id']})" if g in said else f"- {g}" for g in got[:SHOWN]]
            lines += [f"- and {len(got) - SHOWN} more"] if len(got) > SHOWN else []
            lines.append("")
        lines += ["Your verdict (right, wrong or unsure): ", ""]
    return "\n".join(lines)


#: The scorer's outcomes a person would call right. An exit counts when the question called for one.
RIGHT = {"right", "right_exit", "one_reading_right"}


def agreement(text: str, scored: dict[str, Any]) -> dict[str, int]:
    """Counts only: how often the person's verdict and the computer's are the same."""
    outcome = {p["case_id"]: p["outcome"] for p in scored["per_question"]}
    out = {"checked": 0, "agree": 0, "person_right_computer_wrong": 0, "person_wrong_computer_right": 0, "unsure": 0,
           "blank": 0}
    for m in _MARK.finditer(text):
        mark = m["mark"].strip().lower().strip(".")
        if mark == "unsure" or not mark:
            out["unsure" if mark else "blank"] += 1
            continue
        if mark not in ("right", "wrong"):
            raise ValueError(f"{m['id']}: {mark!r} is not right, wrong or unsure")
        computer, person = outcome[m["id"]] in RIGHT, mark == "right"
        out["checked"] += 1
        out["agree"] += computer == person
        out["person_right_computer_wrong"] += person and not computer
        out["person_wrong_computer_right"] += computer and not person
    return out


def write(work: Path, graph: str, nodes: list[dict[str, Any]], n: int = 20) -> Path:
    path = work / "check-by-hand.md"
    if path.exists():
        raise FileExistsError(f"{path} exists: a sheet someone may have filled in is never overwritten")
    path.write_text(sheet(graph, json.loads((work / "probes.json").read_text()),
                          json.loads((work / "loop-neo4j.json").read_text())["rows"], nodes, n), encoding="utf-8")
    return path


__all__ = ["SEED", "agreement", "draw", "sheet", "write"]
