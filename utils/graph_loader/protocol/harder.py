#!/usr/bin/env python3
"""Up to 12 harder questions per graph: two steps, one condition, counts. A line of its own.

All 40 main questions follow one link. These ask for a little more, and are never added to the 40, to the
gate or to the alarm. Four of each form (the operator's decision of 2026-12-27, amendment 6 of the plan):

* ``two_steps``  Which orders contain a product supplied by Exotic Liquids?
* ``condition``  Which products supplied by Exotic Liquids cost at least 18?
* ``count``      How many orders contain Chai? Two over one step, two over two steps.

**Known answer:** :meth:`Facts.answer` follows the plan through the canonical files. This module uses none of
Ariadne's tools, no database and no model for it. A model only words the question. Before Ariadne answers,
the model is asked, twice each, which kind the question wants and which of up to 6 plans it means.

**Score:** a set is right when one cited set is the known answer and every other cited set is the start or,
for two steps, the set in between. The right set beside any other set, such as the set before the condition was
applied, is ``right_among_others``. A count is a value for which Ariadne's answer has no field, so the model
reads the number from the text twice, without being told the truth; two different readings leave it ``open``,
and the right set without a stated number is ``set_only``.

A form that falls short is reported short: it is not filled from another one and no limit is relaxed.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from typing import Any

from utils.graph_loader.protocol.probes import SEED, KindOf, wrong_kind
from utils.specialists.evalset import card_generator as CG

LINE = "harder"
#: form -> (questions, links followed, has a condition, is a count)
FORMS = {"two_steps": (4, 2, False, False), "condition": (4, 1, True, False),
         "count_one_step": (2, 1, False, True), "count_two_steps": (2, 2, False, True)}
PER_ROUTE = 2
MIDDLE, SET, COUNT, BEFORE_CONDITION = (2, 20), (1, 50), (2, 200), (2, 200)
HAVE_VALUE, MOST_DISTINCT, LONGEST_TEXT = 0.8, 0.9, 40
PLANS, TRIES = 6, 3
NOBODY, LOST = "none", "lost"
#: Bookkeeping, not something a person asks about.
KEYS = ("id", "source_id")
Reader = Callable[[list[dict[str, Any]], list[Any]], Any]
Step = tuple[str, str, str]                      # link type, "out" or "in", the kind it leads to

SYSTEM_PLAN = """You read one question that was put to a graph database, and a numbered list of plans for finding an answer.
Say which one plan finds exactly what the question asks for: the same links, the same condition if there is one, nothing left out and nothing added.
If no plan does, reply: none.
Reply with one line only: the number, or: none"""
SYSTEM_NUMBER = """You read a question that asks for a number, and an answer that was given to it.
Say which number the answer gives as its result. Do not count anything yourself and do not judge whether it is correct.
Reply with one line of JSON only: {"number": <the number>}, or {"number": null} if the answer gives no number as its result."""


def say(v: Any) -> str:
    """A value as a question writes it."""
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


class Facts:
    """The canonical files, and what a plan finds in them."""

    def __init__(self, nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> None:
        self.nodes = {n["id"]: n for n in nodes}
        self.of_kind: dict[str, list[str]] = defaultdict(list)
        self._to: dict[tuple[str, str, str], set[str]] = defaultdict(set)
        self.schema: dict[str, set[Step]] = defaultdict(set)
        self._distinct: dict[tuple[str, str], bool] = {}
        for n in nodes:
            self.of_kind[n["label"]].append(n["id"])
        for e in links:
            a, b = e["source_id"], e["target_id"]
            for one, way, other in ((a, "out", b), (b, "in", a)):
                self._to[one, e["type"], way].add(other)
                self.schema[self.nodes[one]["label"]].add((e["type"], way, self.nodes[other]["label"]))

    def value(self, i: str, prop: str) -> Any:
        v = self.nodes[i].get("name") if prop == "name" else self.nodes[i]["properties"].get(prop)
        return None if v in ("", "NULL") or v == [] else v

    def mostly_distinct(self, kind: str, prop: str) -> bool:
        """Is the text different for more than :data:`MOST_DISTINCT` of the kind: a name or a key?"""
        if (kind, prop) not in self._distinct:
            every = [str(x) for i in self.of_kind[kind] if (v := self.value(i, prop)) is not None
                     for x in (v if isinstance(v, list) else [v])]
            self._distinct[kind, prop] = len(set(every)) > MOST_DISTINCT * len(every)
        return self._distinct[kind, prop]

    def step(self, ids: set[str], step: Step) -> set[str]:
        rel, way, kind = step
        return {y for x in ids for y in self._to.get((x, rel, way), ()) if self.nodes[y]["label"] == kind}

    def meets(self, i: str, condition: dict[str, Any]) -> bool:
        v, want = self.value(i, condition["property"]), condition["value"]
        if v is None:
            return False
        return {"at least": lambda: v >= want, "at most": lambda: v <= want, "is": lambda: v == want,
                "includes": lambda: want in v}[condition["op"]]()

    def answer(self, start: str, steps: list[Step], condition: dict[str, Any] | None = None) -> list[set[str]]:
        """The set after each step, the last one with the condition applied. Each entity counts once."""
        sets = [{start}]
        for s in steps:
            sets.append(self.step(sets[-1], s))
        if condition:
            sets.append({i for i in sets[-1] if self.meets(i, condition)})
        return sets[1:]


# -- drawing ---------------------------------------------------------------- #


def conditions(facts: Facts, card: dict[str, Any], kind: str, ids: set[str], rng: random.Random) -> dict[str, Any] | None:
    """One condition on ``ids`` that holds for some and not for all, or ``None``."""
    props = [(p, d["type"]) for p, d in sorted(card["node_properties"].get(kind, {}).items()) if p not in KEYS]
    rng.shuffle(props)
    for prop, typ in props:
        have = {i: v for i in sorted(ids) if (v := facts.value(i, prop)) is not None}
        if len(have) < HAVE_VALUE * len(ids):
            continue
        if typ in ("integer", "number", "date", "datetime"):
            made = [(op, v) for v in sorted(set(have.values())) for op in ("at least", "at most")]
        elif typ in ("string", "array", "boolean"):
            if typ != "boolean" and facts.mostly_distinct(kind, prop):
                continue
            # a small record in a list cannot be put in a question
            seen = {x for v in have.values() for x in (v if isinstance(v, list) else [v]) if not isinstance(x, (dict, list))}
            made = [("includes" if typ == "array" else "is", x) for x in sorted(seen, key=str)
                    if not isinstance(x, str) or (len(x) <= LONGEST_TEXT and re.search(r"[^\d.,\s-]", x))]
        else:
            continue
        rng.shuffle(made)
        for op, v in made:
            c = {"property": prop, "op": op, "value": v}
            if 0 < sum(facts.meets(i, c) for i in ids) < len(ids):
                return c
    return None


def _within(x: set[str], limits: tuple[int, int]) -> bool:
    return limits[0] <= len(x) <= limits[1]


def routes(facts: Facts, links: int) -> list[tuple[str, list[Step]]]:
    """Every start kind with one or two steps the graph has, one link type after another."""
    out = []
    for kind in sorted(facts.schema):
        for a in sorted(facts.schema[kind]):
            out += [(kind, [a])] if links == 1 else [(kind, [a, b]) for b in sorted(facts.schema[a[2]])]
    return out


def _in_turn(found: list[tuple[str, list[Step]]], rng: random.Random) -> Iterator[tuple[str, list[Step]]]:
    by: dict[tuple[str, ...], list[tuple[str, list[Step]]]] = defaultdict(list)
    for r in found:
        by[tuple(s[0] for s in r[1])].append(r)
    order = sorted(by)
    rng.shuffle(order)
    for v in by.values():
        rng.shuffle(v)
    while any(by.values()):
        for k in order:
            if by[k]:
                yield by[k].pop()


def draw(facts: Facts, card: dict[str, Any], form: str, *, used: set[str], tuning: Callable[[str], bool]) -> list[dict[str, Any]]:
    """Twice as many plans as the form needs, where the graph has them. ``used`` holds the starts taken so far."""
    need, links, conditioned, count = FORMS[form]
    rng = random.Random(f"{SEED}|{card['dataset']}|{form}")
    names = Counter(str(n.get("name") or "").strip().lower() for n in facts.nodes.values())
    found = list(_in_turn(routes(facts, links), rng))
    out: list[dict[str, Any]] = []
    for _ in range(PER_ROUTE):
        for kind, steps in found:
            if len(out) == 2 * need:
                return out
            by_name = len(out) % 2 == 1
            starts = [i for i in facts.of_kind[kind] if tuning(i) and i not in used]
            rng.shuffle(starts)
            plan = None
            for i in starts:
                name = str(facts.nodes[i].get("name") or "").strip()
                own = bool(name) and names[name.lower()] == 1 and name.lower() != i.lower()
                if not (own if by_name else CG.is_public_id(i)):
                    continue
                sets = facts.answer(i, steps)
                last, condition = sets[-1], None
                if links == 2 and (not _within(sets[0], MIDDLE) or last == sets[0] or i in last):
                    continue
                if conditioned:
                    if not _within(last, BEFORE_CONDITION) or not (condition := conditions(facts, card, steps[-1][2], last, rng)):
                        continue
                    last = facts.answer(i, steps, condition)[-1]
                if _within(last, COUNT if count else SET):
                    plan = {"form": form, "start": i, "ref": name if by_name else i, "kind": kind,
                            "steps": [list(s) for s in steps], "condition": condition, "count": count,
                            "between": sorted(sets[0]) if links == 2 else [], "gold": sorted(last)}
                    break
            if plan:
                used.add(plan["start"])
                out.append(plan)
    return out


# -- wording ---------------------------------------------------------------- #


def in_words(card: dict[str, Any], plan: dict[str, Any]) -> str:
    """A plan in plain words, for the writer, for the check on meaning and for a person."""
    kinds = lambda k: CG.plural(CG.plain_label(k))  # noqa: E731
    out = [f"Start with the {CG.plain_label(plan['kind'])} {plan['ref']}."]
    for n, (rel, way, to) in enumerate(plan["steps"]):
        gloss = CG.relation_gloss(card, rel)
        # which end is which is always said: a link may join two entities of one kind
        link = (f"that {'it has' if n == 0 else 'any of them has'} a {rel} link to" if way == "out" else
                f"that have a {rel} link to {'it' if n == 0 else 'any of them'}")
        out.append(f"Take the {kinds(to)} {link}{'' if gloss == rel else f' ({gloss})'}.")
    if c := plan["condition"]:
        out.append(f"Keep only those whose {c['property']} {c['op']} {say(c['value'])}." if c["op"] in ("is", "includes") else
                   f"Keep only those whose {c['property']} is {c['op']} {say(c['value'])}.")
    return " ".join([*out, "Count them." if plan["count"] else "List them."])


def problems(card: dict[str, Any], plan: dict[str, Any], text: str) -> list[str]:
    """Why a wording cannot be used (empty: it can)."""
    if not text:
        return ["empty"]
    out = [] if plan["ref"].lower() in text.lower() else [f"missing the exact reference '{plan['ref']}'"]
    if c := plan["condition"]:
        v = say(c["value"])
        if not re.search(rf"(?<![\w.]){re.escape(v)}(?!\w|\.\d)", text, re.IGNORECASE):
            out.append(f"missing the exact value '{v}'")
    if bool(re.search(r"\bhow many\b|\bnumber of\b|\bcount\b", text, re.IGNORECASE)) != plan["count"]:
        out.append("must ask how many there are" if plan["count"] else "must ask which ones, not how many")
    return out + CG.schema_label_copied(plan["steps"][-1][2], text.replace(plan["ref"], ""))


def word(writer: CG.Writer, card: dict[str, Any], plan: dict[str, Any]) -> str | None:
    """The question for a plan, in at most two tries."""
    kind = CG.plain_label(plan["steps"][-1][2])
    rules = [f"Refer to the known entity exactly as: {plan['ref']}",
             f"The answer to the question must be exactly what this plan finds: {in_words(card, plan)}",
             "Say every link and any condition, so that a reader who does not see the plan would find the same.",
             f"Ask {'how many ' + CG.plural(kind) + ' there are' if plan['count'] else 'which ' + CG.plural(kind) + ' they are'}. "
             "Write kinds in plain lower-case words, and do not mention the plan, links or a database."]
    if plan["condition"]:
        rules.append(f"Write the condition's value exactly as: {say(plan['condition']['value'])}")
    user = "\n".join(f"- {r}" for r in rules)
    system, more = CG.SYS_QUESTION_GENERAL if CG.is_general(card) else CG.SYS_QUESTION, ""
    for _ in range(2):
        text = CG._one_line(writer(system, user + more))
        if not (bad := problems(card, plan, text)):
            return text
        more = f"\n- Your last attempt broke the rules ({'; '.join(bad)}). Rewrite."
    return None


# -- the check on meaning --------------------------------------------------- #


def other_plans(facts: Facts, plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Up to 5 plans the question must not mean: without its condition or second step, and by other links."""
    less = [{**plan, "condition": None}] if plan["condition"] else \
        [{**plan, "steps": plan["steps"][:1]}] if len(plan["steps"]) == 2 else []
    target = plan["steps"][-1][2]
    more = [{**plan, "steps": [list(s) for s in steps]} for n in (1, 2) for kind, steps in routes(facts, n)
            if kind == plan["kind"] and steps[-1][2] == target and [list(s) for s in steps] != plan["steps"]]
    random.Random(f"{SEED}|{plan['form']}|{plan['start']}|plans").shuffle(more)
    return (less + more)[: PLANS - 1]


def _reply(reader: Reader, system: str, user: str, parse: Callable[[str], Any]) -> Any:
    for _ in range(TRIES):
        try:
            got = parse(str(getattr(reader([{"role": "system", "content": system}, {"role": "user", "content": user}], []),
                                    "text", "") or ""))
        except Exception:  # noqa: BLE001, S112 - a lost or unreadable reply is asked for again
            continue
        if got is not None:
            return got
    return LOST


def another_meaning(card: dict[str, Any], facts: Facts, plan: dict[str, Any], question: str, reader: Reader) -> str | None:
    """Why a question does not mean its plan, or ``None``: both replies must pick the plan."""
    plans = [plan, *other_plans(facts, plan)]
    random.Random(f"{SEED}|{plan['form']}|{plan['start']}|order").shuffle(plans)
    said = []
    for order in (plans, plans[::-1]):
        def parse(text: str, order: list[dict[str, Any]] = order) -> Any:
            last = [x for x in text.splitlines() if x.strip()][-1].strip().strip("*`.\"").lower()
            return NOBODY if last == NOBODY else order[int(last) - 1] if last.isdigit() and 1 <= int(last) <= len(order) else None

        user = "Question: {}\n\nPlans:\n{}\n\nWhich plan finds what the question asks for?".format(
            question, "\n".join(f"{k}. {in_words(card, p)}" for k, p in enumerate(order, 1)))
        said.append(_reply(reader, SYSTEM_PLAN, user, parse))
    if all(s is plan for s in said):
        return None
    return "may mean something else: read as " + " / and as ".join(
        s if isinstance(s, str) else "its plan" if s is plan else in_words(card, s) for s in said)


def make(card: dict[str, Any], nodes: list[dict[str, Any]], links: list[dict[str, Any]], writer: CG.Writer, *,
         kind_of: KindOf, reader: Reader, split_as: str | None = None, workers: int = 16) -> dict[str, Any]:
    """The harder questions of one graph, what was dropped and why, and how far each form fell short."""
    from concurrent.futures import ThreadPoolExecutor

    facts, ds, used = Facts(nodes, links), card["dataset"], set()
    plans = {f: draw(facts, card, f, used=used, tuning=lambda i: CG.split_of(split_as or ds, i) == "tuning") for f in FORMS}

    def one(plan: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
        text = word(writer, card, plan)
        start, steps = plan["start"], plan["steps"]
        key = json.dumps([ds, plan["form"], start, steps, plan["condition"]], sort_keys=True)
        q = {"id": "HQ-" + hashlib.sha256(key.encode()).hexdigest()[:12], "question": text or "",
             "plan": in_words(card, plan),
             "card_gen": {"kind": "answerable", "tier": plan["form"], "anchor": start, "gold_ids": plan["gold"],
                          "between": plan["between"], "condition": plan["condition"], "count": plan["count"],
                          "slot": {"dataset": ds, "label": plan["kind"], "steps": steps, "target": steps[-1][2]}}}
        if text is None:
            return q, "could not be worded with its reference and value"
        return q, wrong_kind(q, list(card["node_labels"]), kind_of) or another_meaning(card, facts, plan, text, reader)

    kept, refused, forms = [], [], {}
    with ThreadPoolExecutor(workers) as ex:
        for form, (need, *_) in FORMS.items():
            done = list(ex.map(one, plans[form]))
            good = [q for q, why in done if why is None][:need]
            bad = [{"id": q["id"], "part": f"{LINE}:{form}", "question": q["question"], "plan": q["plan"], "reason": why}
                   for q, why in done if why]
            kept += good
            refused += bad
            forms[form] = {"wanted": need, "made": len(good), "drawn": len(done), "dropped": len(bad)}
    return {"questions": kept, "refused": refused, "forms": forms}


# -- the score -------------------------------------------------------------- #


def read_number(question: str, answer: str, reader: Reader) -> list[Any]:
    """The number an answer gives as its result, read twice: a number, ``None`` for no number, or ``lost``."""
    def parse(text: str) -> Any:
        got = json.loads(text[text.index("{"): text.rindex("}") + 1])["number"]
        return (None,) if got is None else (float(str(got).replace(",", "")),)

    users = (f"Question: {question}\n\nAnswer:\n{answer}", f"Answer:\n{answer}\n\nIt was given to this question: {question}")
    said = [_reply(reader, SYSTEM_NUMBER, u, parse) for u in users]
    return [s if s == LOST else s[0] for s in said]


def score(q: dict[str, Any], row: dict[str, Any], reader: Reader) -> dict[str, Any]:
    """The verdict on one answer, by the rule at the top."""
    from scripts.era2_step11 import norm

    cg = q["card_gen"]
    out: dict[str, Any] = {"case_id": q["id"], "form": cg["tier"], "status": row.get("status")}
    if row.get("status") in ("error", "harness_error"):
        return out | {"verdict": "lost"}
    if row.get("status") != "answered":
        return out | {"verdict": "no_answer", "on_budget": "budget" in str(row.get("reason") or "")}
    gold = {norm(i) for i in cg["gold_ids"]}
    on_the_way = [{norm(cg["anchor"])}, {norm(i) for i in cg["between"]}]
    cited = [s for x in row.get("sets") or [] if (s := set(x))]
    has = gold in cited
    if not cg["count"]:
        clean = all(s == gold or s in on_the_way for s in cited)
        return out | {"verdict": "wrong" if not has else "right" if clean else "right_among_others"}
    two = read_number(q["question"], str(row.get("answer_text") or ""), reader)
    out |= {"read": two, "truth": len(gold)}
    if LOST in two or two[0] != two[1]:
        return out | {"verdict": "open"}
    if two[0] is None:
        return out | {"verdict": "set_only" if has else "wrong"}
    return out | {"verdict": "right" if two[0] == len(gold) else "wrong"}


VERDICTS = ("right", "right_among_others", "set_only", "wrong", "no_answer", "open", "lost")


def counts(scored: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Each form's verdicts, and how many of its ``no_answer`` ended on the budget."""
    return {f: {"n": sum(s["form"] == f for s in scored),
                **{v: sum(s["form"] == f and s["verdict"] == v for s in scored) for v in VERDICTS},
                "on_budget": sum(s["form"] == f and bool(s.get("on_budget")) for s in scored)} for f in FORMS}


__all__ = ["FORMS", "Facts", "LINE", "VERDICTS", "another_meaning", "conditions", "counts", "draw", "in_words", "make",
           "other_plans", "problems", "read_number", "routes", "score"]
