#!/usr/bin/env python3
"""Scoring for Era 2 Step 15: one rule for every way of answering, and the gates G1 to G5.

**How a result becomes an answer.** An answer is the results it cites, read as *lists*: a set of Ariadne is one
list of entries, and each column of a query's result is one list. Order and duplicates do not count. An entry is
recognised by any identifier, by its name, by another text of its own, or by its labels together, where that fits one
entry only. A looked-up starting entry does not count beside another result, and
the entries the question itself names may be left in or out.

* entries: exact when some of the lists together are exactly the known answer. So an extra column, or a set on the
  way that was cited too, does no harm. ``strict`` is the same without that kindness between *results*: each cited
  result gives its best list, and all of them together must be the known answer.
* number: exact when the number stands in a one-row result or among the stated values. Without one it is the number
  of different entries (or rows) of a cited result.
* value: exact when a list holds exactly the known values, or a one-row result or the stated values hold them all.
  Failing that, when the sentence says them (``by_sentence`` counts these).

**Outcomes.** ``exact``, ``partly`` (it shares something with the known answer) and ``wrong`` for answers;
``right_refusal`` and ``wrong_refusal`` for "nothing found" and "not in the graph"; ``no_answer`` when a run
stopped without either; ``lost`` when the model or the harness failed; ``needs_reading`` when what was returned fits
several entries, the known one among them, or when a run cites results where nothing was to be found, which may be evidence for "there
is none": a person decides, and until then the run is in no share. "None directly, but nearby there is this" is a ``right_refusal`` when the
reply says clearly that there is none. The report also gives the gates with all such runs at their worst and at their best, and every gate under
both rules: ``main`` holds the lenient one, which **decides the gates**; ``strict`` the strict one, which decides nothing and by which
an answer that is exact only with the kindness counts as partly right. *Confidently wrong* is an answer given as whole that is not
exact, also when there was nothing to find.
"""

from __future__ import annotations

import json
import math
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from pathlib import Path
from statistics import median
from typing import Any

from utils.study.tables import ENTRY, LINK, MAP

REFUSED = ("nothing_found", "not_in_graph")
ANSWERED = ("exact", "partly", "wrong")
OPEN = ("lost", "needs_reading")            # runs that are in no share
SEED, DRAWS = 20261229, 10_000


def norm(v: Any) -> str:
    """One spelling of a text or an identifier: capitals and punctuation do not count (as Step 11's scorer)."""
    from scripts.era2_step11 import norm as step11

    if isinstance(v, bool):
        return str(v).upper()
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return step11(v).strip(" .")


class Entries:
    """Which entry a returned text means: by an identifier, else by its name, else by any other text it carries.

    Some entries have no name, and a few no text of their own, only labels such as a list of scopes. So every text
    of an entry, every member of a list it carries and its kind point to it, and to everything else that shares them."""

    def __init__(self, nodes: Iterable[dict[str, Any]]) -> None:
        self.by_id: dict[str, str] = {}
        self.by_name: dict[str, set[str]] = defaultdict(set)
        self.by_text: dict[str, set[str]] = defaultdict(set)
        self.name_of: dict[str, str] = {}
        other: dict[str, set[str]] = defaultdict(set)
        for n in nodes:
            own = str(n["id"])
            self.by_id[norm(own)] = own
            if n.get("name"):
                self.by_name[norm(n["name"])].add(own)
                self.name_of[own] = norm(n["name"])
            if n.get("label"):
                self.by_text[norm(n["label"])].add(own)
            for k, v in (n.get("properties") or {}).items():
                if isinstance(v, str) and v:
                    self.by_text[norm(v)].add(own)
                    if k.lower().endswith("id"):
                        other[norm(v)].add(own)
                elif isinstance(v, list) and all(isinstance(x, str) for x in v):
                    self.by_text[_whole(v)].add(own)
                    for x in v:
                        self.by_text[norm(x)].add(own)
        for k, owners in other.items():                     # attack_id, stix_id ...: only when it names one entry
            if len(owners) == 1:
                self.by_id.setdefault(k, next(iter(owners)))

    @classmethod
    def read(cls, path: str | Path) -> "Entries":
        with Path(path).open(encoding="utf-8") as fh:
            return cls(json.loads(line) for line in fh if line.strip())

    def meant(self, v: Any) -> frozenset[str]:
        """The entries a cell can mean. One: it is sure. Several: they share what was returned. The text itself, when
        it means none. A bare number means no entry."""
        if isinstance(v, dict) and ENTRY in v:
            return self.meant(str(v[ENTRY])) if v[ENTRY] is not None else frozenset()
        k = _whole(v) if isinstance(v, list) else norm(v)
        if not isinstance(v, list):
            if k in self.by_id:
                return frozenset({self.by_id[k]})
            if k in self.by_name:
                return frozenset(self.by_name[k])
            if _number(v) is not None:
                return frozenset({f"?{k}"})
        return frozenset(self.by_text[k]) if k in self.by_text else frozenset({f"?{k}"})


def _whole(v: list[Any]) -> str:
    return "[" + "|".join(sorted(norm(x) for x in v)) + "]"


# --------------------------------------------------------------------------- #
# Reading an answer
# --------------------------------------------------------------------------- #


def _open(cell: Any, at: str = "") -> Iterable[tuple[str, Any]]:
    """The leaves of a cell with their place in it: a map's keys are places, a list's members are one place."""
    if isinstance(cell, list):
        for x in cell:
            yield from _open(x, at)
    elif isinstance(cell, dict) and MAP in cell:
        for k, x in cell[MAP]:
            yield from _open(x, f"{at}.{k if isinstance(k, str) else 'key'}")
            if not isinstance(k, str):
                yield f"{at}.keys", k
    elif cell is not None and not (isinstance(cell, dict) and LINK in cell):
        yield at, cell


def columns(result: dict[str, Any]) -> list[list[Any]]:
    """The lists of one cited result."""
    t = result.get("table")
    if t is None:
        return [list(result["ids"])]
    out: dict[tuple[int, str], list[Any]] = {}
    for row in t["rows"]:
        for n, cell in enumerate(row):
            for at, x in _open(cell):
                out.setdefault((n, at), []).append(x)
    return list(out.values())


def cited(answer: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The cited results. A look-up only says where the question starts, so it counts only when it stands alone."""
    rs = (answer or {}).get("results") or []
    return [r for r in rs if r.get("origin") != "resolve_entity"] or rs


def _known(m: frozenset[str]) -> bool:
    return not any(i.startswith("?") for i in m)


def entry_lists(answer: dict[str, Any], entries: Entries, named: frozenset[str] = frozenset()) -> list[tuple[list[list[frozenset[str]]], bool]]:
    """For each cited result: its lists of entries, and whether it is *vague*.

    A list has, for each cell, the entries the cell can mean. A result is vague when nothing in it says for sure which
    entry a row is about (the entries the question names do not count). Then what a row says is also taken together: the entries
    that fit all of its texts and labels at once."""
    out = []
    for r in cited(answer):
        lists = [[m for x in col if (m := entries.meant(x))] for col in columns(r)]
        sure = any(len(m) == 1 and _known(m) and not m <= named for one in lists for m in one)
        t = r.get("table")
        if t is not None and not sure:
            rows = []
            for row in t["rows"]:
                fits = [m for c in row for m in _row_means(c, entries) if _known(m) and not m <= named]
                if fits:
                    rows.append(frozenset.intersection(*fits) or min(fits, key=len))
            if rows and len(rows) == len(t["rows"]):
                lists.append(rows)
                sure = all(len(m) == 1 for m in rows)
        out.append((lists + _by_shared_name(lists, t, entries), not sure))
    return out


def _by_shared_name(lists: list[list[frozenset[str]]], t: dict[str, Any] | None, entries: Entries) -> list[list[frozenset[str]]]:
    """A table that answers for several entries of one name, with a column that says which: one list for each of them.
    Ariadne gives one set for each such entry (rule A6), and an answer in one table says the same."""
    if t is None or not t["rows"]:
        return []
    cells = [[entries.meant(c) if not isinstance(c, (list, type(None))) and not (isinstance(c, dict) and ENTRY not in c) else frozenset()
              for c in row] for row in t["rows"]]
    out = []
    for k in range(len(t["columns"])):
        heads = {next(iter(row[k])) if len(row[k]) == 1 and _known(row[k]) else None for row in cells}
        if len(heads) < 2 or None in heads or len({entries.name_of.get(h) for h in heads if h}) != 1 or None in {entries.name_of.get(h) for h in heads if h}:
            continue
        out += [[row[n] for row in cells if row[k] == {h} and row[n]] for h in sorted(x for x in heads if x)
                for n in range(len(t["columns"])) if n != k]
    return [x for x in out if x]


def _row_means(cell: Any, entries: Entries) -> list[frozenset[str]]:
    """What each text or label of one cell can mean; a list that an entry carries as a whole counts as a whole."""
    if isinstance(cell, dict) and MAP in cell:
        return [m for _, x in cell[MAP] for m in _row_means(x, entries)]
    if isinstance(cell, list):
        whole = entries.meant(cell) if all(isinstance(x, str) for x in cell) and cell else frozenset({"?"})
        return [whole] if _known(whole) else [m for x in cell for m in _row_means(x, entries)]
    if cell is None or (isinstance(cell, dict) and ENTRY not in cell):
        return []
    return [m] if (m := entries.meant(cell)) else []


def values_of(answer: dict[str, Any]) -> tuple[list[set[str]], list[set[str]]]:
    """``(lists, wholes)``: each column's values, and what stands together (a one-row result, the stated values)."""
    def flat(xs: Iterable[Any]) -> set[str]:
        out: set[str] = set()
        for x in xs:
            out |= flat(x["props"].values()) if isinstance(x, dict) and ENTRY in x else \
                flat(x) if isinstance(x, (list, tuple)) else {norm(x)}
        return out - {""}

    lists, wholes = [], []
    for r in cited(answer):
        if r.get("table") is None:
            continue
        cols = columns(r)
        lists += [flat(c) for c in cols]
        if len(r["table"]["rows"]) == 1:
            wholes.append(flat(x for c in cols for x in c))
    stated = answer.get("values") or []
    if stated:
        wholes.append(flat(v["value"] for v in stated))
        lists += [flat(v["value"] for v in stated if v["property"] == p) for p in {v["property"] for v in stated}]
    return [x for x in lists if x], [x for x in wholes if x]


def _number(v: Any) -> float | None:
    if isinstance(v, bool) or v is None or isinstance(v, (dict, list)):
        return None
    try:
        x = float(str(v).replace(",", ""))
        return x if math.isfinite(x) else None
    except ValueError:
        return None


def numbers_of(answer: dict[str, Any], entries: Entries) -> set[float]:
    said = {x for v in answer.get("values") or [] if (x := _number(v["value"])) is not None}
    sizes: set[float] = set()
    for r in cited(answer):
        t, cols = r.get("table"), columns(r)
        if t is not None and len(t["rows"]) == 1:
            # a one-row result: its numbers, or the length of a list it holds
            got = {x for c in cols for v in c if len(c) == 1 and (x := _number(v)) is not None}
            said |= got
            if got:
                continue
        sizes |= {float(len({_one(x, entries) for x in c})) for c in cols if c}
    return said or sizes


def _one(x: Any, entries: Entries) -> Any:
    """What makes two cells the same when they are counted: the entry, where that is sure, else the text."""
    m = entries.meant(x)
    return next(iter(m)) if len(m) == 1 else norm(x)


def same_number(a: float, b: float) -> bool:
    return a == b if float(a).is_integer() and float(b).is_integer() else math.isclose(a, b, rel_tol=1e-3)


# --------------------------------------------------------------------------- #
# One run
# --------------------------------------------------------------------------- #


def exit_of(row: dict[str, Any]) -> str:
    """``answer``, ``nothing_found``, ``not_in_graph``, ``stopped`` (budget, or no exit) or ``lost``."""
    s = row["status"]
    if s in ("error", "harness_error"):
        return "lost"
    if s == "not_expressible":
        return "not_in_graph"
    if s in ("answered", "partial"):
        return "answer"
    # a run that said itself, in its last calls, that it has no full answer stopped without one, in every way
    return "nothing_found" if row.get("accepted_exit") and not row.get("said_no_full_answer") else "stopped"


def _empty_answer(row: dict[str, Any], q: dict[str, Any], entries: Entries) -> bool:
    """An answer that says there is none: a cited result that holds nothing but the number 0, or no entry."""
    rs = cited(row.get("answer"))
    return bool(rs) and numbers_of(row["answer"], entries) == {0.0} and all(_number(v["value"]) == 0 for v in row["answer"].get("values") or [])


def score_ids(answer: dict[str, Any], gold: set[str], named: set[str], entries: Entries) -> dict[str, Any]:
    """The score with every doubt held against the answer. ``doubt`` is the grade it would have if an entry that
    shares its text with others were taken for the known one, where that is another grade: a person has to read that run."""
    results = entry_lists(answer, entries, frozenset(named))
    low, high = (_score_ids(results, gold, named, kind) for kind in (False, True))
    return {**low, "doubt": _grade(high) if _grade(low) != _grade(high) else ""}


def _grade(s: dict[str, Any]) -> str:
    return "exact" if s["exact"] else "partly" if s["f1"] > 0 else "wrong"


def _score_ids(results: list[tuple[list[list[frozenset[str]]], bool]], gold: set[str], named: set[str], kind: bool) -> dict[str, Any]:
    def share(one: list[frozenset[str]], vague: bool) -> tuple[set[str], int]:
        """The known entries a list holds, and how many other things it holds."""
        hit: set[str] = set()
        bad = set()
        for m in one:
            if m & gold and (m <= gold or (kind and vague)):
                hit |= m & gold
            elif not m & named:
                bad.add(m)
        return hit, len(bad)

    shares = [[share(one, vague) for one in lists] for lists, vague in results]
    clean = set().union(*(hit for cols in shares for hit, bad in cols if not bad), set())

    def f1(hit: set[str], bad: int) -> float:
        return 2 * len(hit) / (len(hit) + bad + len(gold)) if hit else 0.0

    best = [max(cols, key=lambda s: f1(*s)) for cols in shares if cols]
    together = set().union(*(h for h, _ in best), set()), sum(b for _, b in best)
    top = max([*(f1(*s) for s in best), f1(*together)], default=0.0)
    exact = bool(gold) and clean == gold
    return {"exact": exact, "strict": bool(gold) and together == (gold, 0), "f1": 1.0 if exact else round(top, 4)}


def score_value(answer: dict[str, Any], gold: list[Any]) -> dict[str, Any]:
    want = {norm(v) for v in gold}
    dates = {g: m[0] for g in want if (m := re.match(r"^\d{4} \d{2} \d{2}\b", g))}
    lists, wholes = values_of(answer)

    def held(got: set[str]) -> set[str]:
        """Known values that stand in ``got``. Of a date, the day counts and a time of day beside it does not."""
        return {w for w in want if w in got or (w in dates and any(x.startswith(dates[w]) for x in got))}

    def only(got: set[str]) -> bool:
        return held(got) == want and all(x in want or any(x.startswith(d) for d in dates.values()) for x in got)

    exact = any(only(x) for x in lists) or any(held(x) == want for x in wholes)
    text = f" {norm(answer.get('text') or '')} "
    by_sentence = not exact and all(re.search(rf"(?<![\w.]){re.escape(w)}(?![\w]|\.\w)", text) for w in want)
    some = max((len(held(x)) / len(want) for x in [*lists, *wholes]), default=0.0)
    return {"exact": exact or by_sentence, "strict": exact, "by_sentence": by_sentence, "f1": 1.0 if exact or by_sentence else some}


def score_row(row: dict[str, Any], q: dict[str, Any], entries: Entries) -> dict[str, Any]:
    """The outcome of one run against its question. ``q`` in the form of :func:`question`."""
    got, want = exit_of(row), q["expected_exit"]
    out: dict[str, Any] = {"exit": got, "strict": False, "f1": 0.0, "by_sentence": False}
    if got == "lost":
        return {**out, "outcome": "lost"}
    if got == "answer" and _empty_answer(row, q, entries) and not (q["answer_type"] == "number" and want == "answer"):
        got = out["exit"] = "nothing_found"
    zero = q["answer_type"] == "number" and q["answer"] == 0
    if got in REFUSED:
        right = want in REFUSED or (zero and got == "nothing_found")
        return {**out, "outcome": "right_refusal" if right else "wrong_refusal", "same_exit": got == want}
    if got == "stopped":
        return {**out, "outcome": "no_answer"}
    a = row["answer"]
    if want in REFUSED and not zero:
        # The run answered with results. Its sentence may well say that there is nothing and cite what is nearby. No rule
        # reads sentences: a person does, for every way alike, whichever tool told the run that there is nothing.
        return {**out, "outcome": "needs_reading", "at_least": "wrong", "at_most": "right_refusal"}
    if q["answer_type"] == "ids":
        means = [entries.meant(i) for i in q["answer"]]
        if any(len(m) != 1 or not _known(m) for m in means):
            raise ValueError(f"{q['id']}: a known answer is no entry of this graph")
        gold = {i for m in means for i in m}
        named = {i for n in q["named"] for i in entries.meant(n)} - gold
        s = score_ids(a, gold, named, entries)
    elif q["answer_type"] == "number":
        hit = any(same_number(x, float(q["answer"])) for x in numbers_of(a, entries))
        s = {"exact": hit, "strict": hit, "f1": float(hit)}
    else:
        s = score_value(a, q["answer"] if isinstance(q["answer"], list) else [q["answer"]])
    out |= s
    out["outcome"] = _grade(s)
    out.pop("exact")
    if doubt := out.pop("doubt", ""):
        return {**out, "outcome": "needs_reading", "at_least": _grade(s), "at_most": doubt, "strict": False}
    # an answer that says itself that it is not whole is not a confident one
    out["confident_error"] = out["outcome"] != "exact" and row["status"] == "answered"
    return out


#: A code of an entry in a question's wording. Fixed on 2026-12-30, before the main run.
CODE = re.compile(r"\b(TA\d{4}|T\d{4}(?:\.\d{3})?|[GSMC]\d{4}|DS\d{4}|DET\d+|AN\d+|CAPEC-\d+|CWE-\d+)\b", re.I)


def asked_by(q: dict[str, Any]) -> str:
    """``code`` when the wording holds a code of the listed forms or the identifier of an entry it names, else ``name``."""
    text = str(q.get("question") or "")
    own = (e.get("id") for e in q.get("named_entries") or [] if isinstance(e, dict))
    return "code" if CODE.search(text) or any(i and str(i).lower() in text.lower() for i in own) else "name"


def fact_of(q: dict[str, Any]) -> str | None:
    """The fact a question was made from, as one text; ``None`` when its file names none. It says where the known answer comes from, so
    only the intervals and the report's counts use it."""
    return json.dumps(q["fact"], sort_keys=True, ensure_ascii=False) if q.get("fact") else None


def draw_group(q: dict[str, Any]) -> tuple[str, ...]:
    """What the intervals draw: a fact within its dataset, with all its questions, or a question that names no fact."""
    return ("fact", str(q.get("dataset")), q["fact"]) if q.get("fact") else ("question", q["id"])


def question(q: dict[str, Any]) -> dict[str, Any]:
    """What the scorer reads of a question of the study's files (docs/era-2-expansion/step-15-ways.md)."""
    want = q["expected_exit"]
    if want not in ("answer", *REFUSED) or q["answer_type"] not in ("ids", "number", "value"):
        raise ValueError(f"{q.get('id')}: unknown expected_exit or answer_type")
    if want == "answer" and q.get("answer") in (None, [], ""):
        raise ValueError(f"{q.get('id')}: an answer is expected and none is given")
    named = [n.get("graph_id") or n.get("id") for n in q.get("named_entries") or [] if isinstance(n, dict)]
    ids = [e.get("graph_id") or e["id"] for e in q.get("answer_entries") or []]
    use = ids if q["answer_type"] == "ids" and ids else q.get("answer")
    return {"id": q["id"], "dataset": q["dataset"], "group": q.get("group"), "expected_exit": want,
            "answer_type": q["answer_type"], "answer": use, "named": [n for n in named if n], "links": q.get("links"), "fact": fact_of(q), "asked_by": asked_by(q)}


# --------------------------------------------------------------------------- #
# "Answer only if all repeats agree"
# --------------------------------------------------------------------------- #


def content(row: dict[str, Any], q: dict[str, Any], entries: Entries) -> set[Any]:
    """What an answer says, without looking at the known answer: every list it could be read as."""
    kind = exit_of(row)
    if kind != "answer":
        return {("exit", "none" if kind in REFUSED else kind)}
    a = row["answer"]
    if q["answer_type"] == "number":
        return {("number", x) for x in numbers_of(a, entries)}
    if q["answer_type"] == "value":
        lists, wholes = values_of(a)
        return {("value", frozenset(x)) for x in [*lists, *wholes]} or {("text", norm(a.get("text") or ""))}
    named = frozenset(i for n in q["named"] for i in entries.meant(n))
    # a column of other texts (a status, a date) that happens to repeat is no agreement on entries
    lists = [frozenset(one) for cols, _ in entry_lists(a, entries, named) for one in cols if any(map(_known, one))]
    return {("ids", frozenset(m for m in one if not m <= named) or one) for one in lists} or {("text", norm(a.get("text") or ""))}


def if_all_agree(rows: list[dict[str, Any]], scores: list[dict[str, Any]], q: dict[str, Any], entries: Entries) -> dict[str, Any]:
    """The variant's one answer for a question: the repeats' own when some list stands in every one of them, else none.
    Agreement never looks at the known answer. If the repeats agree and still score differently, the worst score counts."""
    for out in ("lost", "needs_reading"):
        if any(s["outcome"] == out for s in scores):
            return {"outcome": out}
    shared = set.intersection(*(content(r, q, entries) for r in rows))
    if not shared:
        return {"outcome": "no_answer", "abstained": True}
    order = ["exact", "right_refusal", "partly", "no_answer", "wrong_refusal", "wrong"]
    return max(scores, key=lambda s: order.index(s["outcome"]))


# --------------------------------------------------------------------------- #
# Many runs
# --------------------------------------------------------------------------- #


def interval(diffs: list[float], groups: list[Any] | None = None, *, draws: int = DRAWS, seed: int = SEED) -> tuple[float, float]:
    """95% interval of a mean over questions. ``groups`` names the group of each question: whole groups are drawn, as many as there are, and
    a draw's value is the mean over the questions drawn. Without it every question is a group of its own."""
    held: dict[Any, list[float]] = defaultdict(list)
    for g, d in zip(groups or range(len(diffs)), diffs, strict=True):
        held[g].append(d)
    rnd, whole = random.Random(seed), [(sum(v), len(v)) for v in held.values()]
    drawn = (rnd.choices(whole, k=len(whole)) for _ in range(draws))
    means = sorted(sum(x for x, _ in one) / sum(n for _, n in one) for one in drawn)
    return means[int(0.025 * draws)], means[min(draws - 1, int(0.975 * draws))]


MEASURES: dict[str, Callable[[dict[str, Any]], bool]] = {
    "exact": lambda s: s["outcome"] == "exact",
    "right in all": lambda s: s["outcome"] in ("exact", "right_refusal"),
    "confidently_wrong": lambda s: bool(s.get("confident_error")),
    "answered": lambda s: s["outcome"] in ANSWERED,
    "wrong_refusal": lambda s: s["outcome"] == "wrong_refusal",
    "right_refusal": lambda s: s["outcome"] == "right_refusal",
}


def by_question(scored: list[dict[str, Any]], way: str, measure: str) -> dict[str, float]:
    """Each question's share over its repeats that were not lost."""
    got: dict[str, list[bool]] = defaultdict(list)
    for s in scored:
        if s["way"] == way and s["outcome"] not in OPEN:
            got[s["id"]].append(MEASURES[measure](s))
    return {q: sum(v) / len(v) for q, v in got.items()}


def difference(scored: list[dict[str, Any]], a: str, b: str, measure: str) -> dict[str, Any] | None:
    """Way ``a`` minus way ``b``, paired by question."""
    x, y = by_question(scored, a, measure), by_question(scored, b, measure)
    both = sorted(x.keys() & y.keys())
    if not both:
        return None
    d, of = [x[q] - y[q] for q in both], {s["id"]: draw_group(s) for s in scored}
    lo, hi = interval(d, [of[q] for q in both])
    return {"a": a, "b": b, "measure": measure, "questions": len(both), "drawn": len({of[q] for q in both}), "difference": round(sum(d) / len(d), 6),
            "low": round(lo, 6), "high": round(hi, 6), "left_out": len(x.keys() ^ y.keys())}


def agreement(scored: list[dict[str, Any]], a: str, b: str) -> dict[str, Any] | None:
    """Runs of the same question and repeat on two databases, neither with a lost call: do they score the same?"""
    at = {(s["way"], s["id"], s["repeat"]): s for s in scored if not s.get("lost_calls") and s["outcome"] not in OPEN}
    pairs = [(s, at[b, i, r]) for (w, i, r), s in at.items() if w == a and (b, i, r) in at]
    if not pairs:
        return None
    same = sum(x["outcome"] == y["outcome"] for x, y in pairs)
    return {"a": a, "b": b, "pairs": len(pairs), "same": same, "share": same / len(pairs),
            "differ": sorted({x["id"] for x, y in pairs if x["outcome"] != y["outcome"]})}


def summary(scored: list[dict[str, Any]], way: str) -> dict[str, Any]:
    rows = [s for s in scored if s["way"] == way]
    kept = [s for s in rows if s["outcome"] not in OPEN]
    n, given = max(1, len(kept)), [s for s in kept if s["outcome"] in ANSWERED]
    there = [s for s in kept if s["expected_exit"] == "answer"]
    absent = [s for s in kept if s["expected_exit"] != "answer"]

    def mean(k: str) -> float | None:
        got = [s[k] for s in kept if s.get(k) is not None]
        return round(sum(got) / len(got), 2) if got else None

    return {"runs": len(rows), "lost": sum(s["outcome"] == "lost" for s in rows),
            "needs_reading": sum(s["outcome"] == "needs_reading" for s in rows), "outcomes": dict(Counter(s["outcome"] for s in rows).most_common()),
            "exact": sum(s["outcome"] == "exact" for s in kept) / n,
            "right": sum(map(MEASURES["right in all"], kept)) / n,
            "exact_strict": sum(bool(s.get("strict")) for s in kept) / n,
            "exact_by_sentence": sum(bool(s.get("by_sentence")) for s in kept),
            "confidently_wrong": sum(bool(s.get("confident_error")) for s in kept) / n,
            "confidently_wrong_no_overlap": sum(bool(s.get("confident_error")) and s["outcome"] == "wrong" for s in kept) / n,
            "answered": len(given) / n,
            "exact_of_answered": sum(s["outcome"] == "exact" for s in given) / len(given) if given else None,
            "wrong_not_in_graph": sum(s["outcome"] == "wrong_refusal" for s in there) / len(there) if there else None,
            "right_not_in_graph": sum(s["outcome"] == "right_refusal" for s in absent) / len(absent) if absent else None,
            "right_and_same_exit": sum(bool(s.get("same_exit")) for s in absent) / len(absent) if absent else None,
            "lost_calls": sum(s.get("lost_calls") or 0 for s in rows), "steps": mean("steps"), "tokens": mean("tokens"),
            "seconds": mean("seconds"), "model_seconds": mean("model_seconds")}


#: Bins for the number of links of the starting entry (Phase G): up to 10, 11 to 40, more than 40.
LINKS = ((0, 10), (11, 40), (41, None))


def by_links(scored: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Seconds and exact answers of each layout, split by how many links the starting entry has."""
    out = []
    for low, high in LINKS:
        mine = [s for s in scored if s["links"] is not None and s["links"] >= low and (high is None or s["links"] <= high)]
        for w in dict.fromkeys(s["way"] for s in mine):
            rows = [s for s in mine if s["way"] == w and s["outcome"] != "lost"]
            if not rows:
                continue
            kept = [s for s in rows if s["outcome"] not in OPEN]
            row: dict[str, Any] = {"links": f"{low} to {high}" if high else f"more than {low - 1}", "way": w, "questions": len({s["id"] for s in rows}), "runs": len(rows),
                                   "exact": sum(s["outcome"] == "exact" for s in kept) / len(kept) if kept else None,
                                   "exact_strict": sum(strictly(s)["outcome"] == "exact" for s in kept) / len(kept) if kept else None}
            for k in ("seconds", "model_seconds", "tool_seconds"):
                got = [s[k] for s in rows if s.get(k) is not None]
                row[k] = {"mean": round(sum(got) / len(got), 3), "median": round(median(got), 3)} if got else None
            out.append(row)
    return out


def seconds_between(scored: list[dict[str, Any]], a: str, b: str, key: str) -> dict[str, Any] | None:
    """Seconds of ``a`` minus those of ``b``: each question's mean over its repeats, paired, with a 95% interval."""
    got: dict[str, dict[str, list[float]]] = {a: defaultdict(list), b: defaultdict(list)}
    for s in scored:
        if s["way"] in got and s["outcome"] != "lost" and s.get(key) is not None:
            got[s["way"]][s["id"]].append(s[key])
    both = sorted(got[a].keys() & got[b].keys())
    if not both:
        return None
    d = [sum(got[a][q]) / len(got[a][q]) - sum(got[b][q]) / len(got[b][q]) for q in both]
    of = {s["id"]: draw_group(s) for s in scored}
    lo, hi = interval(d, [of[q] for q in both])
    return {"a": a, "b": b, "measure": key, "questions": len(both), "drawn": len({of[q] for q in both}), "difference": round(sum(d) / len(d), 3), "low": round(lo, 3), "high": round(hi, 3)}


def gates(scored: list[dict[str, Any]], *, three: tuple[str, str, str, str] = ("free-cypher", "free-gremlin", "ariadne-neo4j",
                                                                             "ariadne-gremlin")) -> dict[str, Any]:
    """G1 to G5 as the plan words them (section 6). ``None`` where the runs needed are not there."""
    one, two, neo, gre = three
    wrong, exact = difference(scored, neo, one, "confidently_wrong"), difference(scored, neo, one, "exact")
    gremlin, both = difference(scored, gre, two, "exact"), agreement(scored, neo, gre)
    eps = 1e-6                                              # the differences are rounded to six places
    out: dict[str, Any] = {
        "G1": wrong and {**wrong, "passed": wrong["difference"] < 0 and wrong["high"] < 0},
        "G2": exact and {**exact, "passed": exact["difference"] >= -0.05 - eps},
        "G3": gremlin and {**gremlin, "passed": gremlin["difference"] >= 0.10 - eps},
        "G4": both and {**both, "passed": both["share"] >= 0.99}}
    shares = {w: summary(scored, w)["exact_of_answered"] for w in (neo, gre)}
    out["G5"] = None if None in shares.values() else {"shares": shares, "passed": all(v >= 0.90 for v in shares.values())}
    return out


#: What Phase G compares: apart against together, and the two that are apart.
LAYOUT_PAIRS = (("two-engines", "one-database"), ("two-databases", "one-database"), ("two-engines", "two-databases"))
#: Ariadne against the model that writes its own queries, apart and together, and that model apart against together.
CROSS_PAIRS = (("two-engines", "free-two-engines"), ("one-database", "free-one-database"), ("free-two-engines", "free-one-database"))
SETTLED = (*ANSWERED, "right_refusal")


def needed(scored: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The mark of the added two-database test: over two databases Ariadne is right in more runs than the model that writes its own
    queries, with the whole interval above 0. ``None`` where one of the two didn't run."""
    d = difference(scored, *CROSS_PAIRS[0], "right in all")
    return d and {**d, "holds": d["low"] > 0}


def _settled(s: dict[str, Any], outcome: str, status: str) -> dict[str, Any]:
    return {"outcome": outcome, "confident_error": outcome in ("partly", "wrong") and status == "answered"}


def strictly(s: dict[str, Any]) -> dict[str, Any]:
    """The same run under the strict rule: an answer that is exact only by the lenient one is partly right. A person's verdict
    and every other outcome are the same under both."""
    if s["outcome"] != "exact" or s.get("strict") or s.get("by_a_person"):
        return s
    return {**s, **_settled(s, "partly", s["status"])}


def without_v11(r: dict[str, Any]) -> dict[str, Any]:
    """The run with the answer it would have given without check V11, which is the default."""
    return {**r, **r["without_v11"]} if r.get("without_v11") else r


def read_key(r: dict[str, Any], v11: bool = False) -> str:
    """The name a person's verdict has. Where V11 changed a run, its two answers are read apart."""
    return f"{r['way']}/{r['repeat']}/{r['id']}" + ("+v11" if v11 and r.get("without_v11") else "")


def missed(s: dict[str, Any]) -> bool:
    """A run the rule itself called wrong or partly right: what the second reading reads. A run that a person has read is not read twice."""
    return s["outcome"] in ("wrong", "partly") and not s.get("by_a_person")


#: Exact replies of each way that go to the second reader too, not marked.
CONTROLS = 10


def controls(scored: list[dict[str, Any]], seed: Any, each: int = CONTROLS) -> set[str]:
    """The names of the exact replies the second reader gets among the others: ``each`` of every way, drawn with the run's seed."""
    rnd, out = random.Random(f"{seed}/controls"), set()
    for w in sorted({s["way"] for s in scored}):
        exact = sorted(read_key(s) for s in scored if s["way"] == w and _exact(s))
        out |= set(rnd.sample(exact, min(each, len(exact))))
    return out


def _exact(s: dict[str, Any]) -> bool:
    """Exact by the rule, not by a person."""
    return s["outcome"] == "exact" and not s.get("by_a_person")


def report(rows: list[dict[str, Any]], questions: dict[str, dict[str, Any]], entries: dict[str, Entries],
           read: dict[str, str] | None = None, second: dict[str, str] | None = None) -> dict[str, Any]:
    """Everything the study reads from its runs. ``rows`` hold one try for each way, question and repeat. ``read`` gives what a
    person decided, ``{"<way>/<repeat>/<id>": outcome}``, and is used only for runs that need reading. ``second`` holds verdicts on the runs
    the rule called wrong or partly right (:func:`missed`): they go into a second set of tables and change nothing in the first. Its
    verdicts on exact runs (:func:`controls`) are only counted."""
    def scored_as(v11: bool) -> list[dict[str, Any]]:
        out = []
        for r in rows:
            q, x = questions[r["id"]], r if v11 else without_v11(r)
            s = {**score_row(x, q, entries[q["dataset"]]), "status": x["status"]}
            said = (read or {}).get(read_key(r, v11))
            if s["outcome"] == "needs_reading" and said in SETTLED:
                s |= {"by_a_person": True, **_settled(s, said, x["status"])}
            out.append({"id": r["id"], "way": r["way"], "repeat": r["repeat"], "group": q["group"], "dataset": q["dataset"],
                        "expected_exit": q["expected_exit"], "links": q.get("links"), "fact": q.get("fact"), "answer_type": q["answer_type"], "asked_by": q.get("asked_by"),
                        **{k: r.get(k) for k in ("steps", "tokens", "seconds", "model_seconds", "tool_seconds", "lost_calls")}, **s})
        return out

    def tables(scored: list[dict[str, Any]]) -> dict[str, Any]:
        ways = [w for w in dict.fromkeys(s["way"] for s in scored)]
        pairs = [("ariadne-neo4j", "free-cypher"), ("ariadne-gremlin", "free-gremlin"), ("ariadne-cypher", "ariadne-neo4j"),
                 ("ariadne-cypher", "free-cypher"), *LAYOUT_PAIRS, *CROSS_PAIRS]
        return {"ways": {w: summary(scored, w) for w in ways},
                "differences": [d for a, b in pairs for m in MEASURES if (d := difference(scored, a, b, m))],
                "agreement": [x for x in (agreement(scored, a, b) for a, b in (
                    ("ariadne-neo4j", "ariadne-gremlin"), ("free-cypher", "free-gremlin"), *LAYOUT_PAIRS)) if x],
                "gates": gates(scored), "needed": needed(scored)}

    # the table uses the answer without V11, which is the default; the same runs also give the answer with it
    main = scored_as(False)
    hard = [strictly(s) for s in main]
    out: dict[str, Any] = {"main": tables(main), "strict": tables(hard), "scored": main,
                           "needs_reading": [read_key(s) for s in main if s["outcome"] == "needs_reading"]}
    out["final"] = not out["needs_reading"]
    if not out["final"]:
        # what the gates would say if every open run were settled at its worst, and at its best
        out["gates_if_open_runs_are"] = {rule: {k: gates([s | _settled(s, s[k], s["status"]) if s["outcome"] == "needs_reading" else s
                                                          for s in scored]) for k in ("at_least", "at_most")}
                                         for rule, scored in (("lenient", main), ("strict", hard))}
    if any(r.get("v11") for r in rows):
        on = scored_as(True)
        out["with_v11"], out["with_v11_strict"] = tables(on), tables([strictly(s) for s in on])
        out["needs_reading"] += [read_key(r, True) for s, r in zip(on, rows, strict=True)
                                 if s["outcome"] == "needs_reading" and r.get("without_v11")]
        out["final"] = not out["needs_reading"]
        out["v11_changed"] = [{"id": a["id"], "way": a["way"], "repeat": a["repeat"], "without": a["outcome"], "with": b["outcome"]}
                              for a, b, r in zip(main, on, rows, strict=True) if r.get("without_v11")]
    if second is not None:
        due = {read_key(s): n for n, s in enumerate(main) if missed(s)}
        exact = {read_key(s): s["way"] for s in main if _exact(s)}
        checked = {k: v for k, v in second.items() if k in exact}
        if stray := sorted(second.keys() - due.keys() - exact.keys()):
            raise ValueError(f"{len(stray)} verdicts of the second reading are on runs the rule did not call wrong, partly right or exact: {stray[:5]}")
        second = {k: v for k, v in second.items() if k in due}
        again = list(main)
        for k, said in second.items():
            s = main[due[k]]
            again[due[k]] = {**s, "by_a_person": True, **_settled(s, said, s["status"])}
        out["after_second_reading"] = {
            **tables(again), "strict": tables([strictly(s) for s in again]), "unread": sorted(due.keys() - second.keys()),
            "controls": {w: {"read": sum(exact[k] == w for k in checked), "doubted": sum(exact[k] == w and v != "exact" for k, v in checked.items())}
                         for w in dict.fromkeys(s["way"] for s in main)},
            "verdicts": {w: dict(Counter(f"{main[due[k]]['outcome']} -> {v}" for k, v in second.items() if main[due[k]]["way"] == w))
                         for w in dict.fromkeys(s["way"] for s in main)}}
    for part in ("dataset", "group", "answer_type"):
        for name, scored in ((f"by_{part}", main), (f"by_{part}_strict", hard)):
            out[name] = {str(v): {w: summary([s for s in scored if s[part] == v], w) for w in dict.fromkeys(s["way"] for s in main)}
                         for v in sorted({s[part] for s in main}, key=str)}
    if any(s["way"] in {w for p in CROSS_PAIRS for w in p} for s in main):
        sets = {"by_the_rule": main, **({"after_second_reading": again} if second is not None else {})}
        out["asked_by"] = {kind: {"questions": len({s["id"] for s in main if s["asked_by"] == kind}),
                                  **{name: {"lenient": tables(mine := [s for s in held if s["asked_by"] == kind]), "strict": tables([strictly(s) for s in mine])}
                                     for name, held in sets.items()}}
                           for kind in ("name", "code") if any(s["asked_by"] == kind for s in main)}
    if any(s["links"] is not None for s in main):
        out["by_links"] = by_links(main)
        out["seconds_between"] = [d for a, b in (*LAYOUT_PAIRS, *CROSS_PAIRS) for k in ("seconds", "tool_seconds", "tokens") if (d := seconds_between(main, a, b, k))]
    groups: dict[tuple[str, str], list[int]] = defaultdict(list)
    for n, s in enumerate(main):
        groups[s["way"], s["id"]].append(n)
    repeats = {len(v) for v in groups.values()}
    if max(repeats, default=0) > 1:
        def agreed(scored: list[dict[str, Any]]) -> list[dict[str, Any]]:
            got = []
            for (way, i), at in groups.items():
                q = questions[i]
                if len(at) == max(repeats):
                    s = if_all_agree([without_v11(rows[n]) for n in at], [scored[n] for n in at], q, entries[q["dataset"]])
                    got.append({"id": i, "way": way, "repeat": 1, "dataset": q["dataset"], "fact": q.get("fact"), "expected_exit": q["expected_exit"], **s,
                                **{k: sum(scored[n].get(k) or 0 for n in at) for k in ("steps", "tokens", "seconds", "model_seconds")}})
            return got

        out["only_if_all_agree"] = {"repeats": max(repeats), **tables(agreed(main)), "strict": tables(agreed(hard))}
    return out


__all__ = ["CONTROLS", "MEASURES", "Entries", "agreement", "asked_by", "content", "controls", "difference", "draw_group", "exit_of", "fact_of", "gates", "if_all_agree", "interval", "missed", "needed", "norm",
           "question", "read_key", "report", "score_row", "strictly", "summary", "without_v11"]
