#!/usr/bin/env python3
"""Up to 6 questions per graph about something the graph does not hold (Era 2 Step 15).

The generator of Step 14 has no such kind. The rule here was written before the two closed graphs were
opened, and it does not depend on what a graph is about:

* :data:`TOPICS` is a fixed list of things a person may ask about almost anything. Each has the words by
  which a graph would name it, other names included;
* a topic is used only if **none** of its words is in the graph's schema (kinds, link types, property names of
  entries and links, and the card's descriptions of them) or in a value the graph uses as a category;
* an entity is used only if none of the words is in its own values, in those of the entities one link away,
  or in the values of those links;
* topics are drawn by seed, one question per topic, kinds of entity in turn, and named by identifier and by
  name in turn. Only the ``tuning`` half of the entities is used, as in the generator.

The model only words the question. That nothing is there is shown by this code from the card and the
canonical files, which both stores equal, and is confirmed by the independent checker.
"""

from __future__ import annotations

import hashlib
import random
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from typing import Any

from utils.graph_loader.protocol.probes import SEED
from utils.specialists.evalset import card_generator as CG

LINE = "absent"
WANTED = 6
RULES = "2026-12-30.1"
#: A property is a category if it has at most this many different values and they repeat.
MOST_CATEGORIES, SHORT = 200, 40
#: (what is asked for, does it ask for entities, the beginnings of words that would name it)
TOPICS: tuple[tuple[str, bool, tuple[str, ...]], ...] = (
    ("its carbon footprint", False, ("carbon", "footprint", "co2", "emission", "greenhouse", "climate")),
    ("the company that insures it", True, ("insur", "underwrit", "policyholder", "coverage")),
    ("its yearly electricity use", False, ("electric", "kilowatt", "kwh", "energy", "powerconsum")),
    ("the patents that mention it", True, ("patent", "invention", "inventor")),
    ("the court cases it was part of", True, ("court", "lawsuit", "litigat", "trial", "verdict", "plaintiff", "defendant")),
    ("its value in an auction", False, ("auction", "bid", "apprais", "valuation")),
    ("the museums that have shown it", True, ("museum", "exhibit", "galler", "curator")),
    ("its credit rating", False, ("credit", "creditworth", "solvenc", "ratingagency")),
    ("the auditors who examined it", True, ("audit", "accountant", "inspect")),
    ("its warranty end date", False, ("warrant", "guarantee")),
    ("the charities it supports", True, ("charit", "donat", "philanthrop", "nonprofit", "foundation")),
    ("its bar code number", False, ("barcode", "ean", "gtin", "upc", "isbn")),
    ("the trade unions that represent it", True, ("union", "laborer", "collectivebarg")),
    ("its nut allergy warnings", False, ("allerg", "nut", "intoleran")),
    ("the archaeologists who studied it", True, ("archaeolog", "archeolog", "excavat", "fossil")),
    ("its blood type", False, ("blood", "haemo", "hemo", "rhesus")),
    ("the composers who wrote music about it", True, ("compos", "music", "song", "opera", "symphon", "melod")),
    ("its noise level in decibels", False, ("noise", "decibel", "loud", "acoustic")),
    ("the satellites that photographed it", True, ("satellite", "orbit", "spacecraft", "photograph")),
    ("its customs tariff code", False, ("customs", "tariff", "dutycode", "hscode")),
    ("the embassies that vouched for it", True, ("embass", "consul", "diplomat", "ambassador")),
    ("its water consumption per day", False, ("water", "litre", "liter", "gallon")),
    ("the notaries who certified it", True, ("notar", "certif", "attest")),
    ("its monthly rent", False, ("rent", "lease", "landlord", "tenan")),
)
_TOKEN = re.compile(r"[a-z0-9]+")
_DOUBT = re.compile(r"\b(if any|if known|if available|on record|recorded|database|graph|dataset|missing|unknown)\b", re.IGNORECASE)


def _tokens(text: str) -> set[str]:
    """Words, cut at capitals too, and each run of letters whole: ``carbonFootprint`` gives all three."""
    text = str(text)
    split = _TOKEN.findall(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text).lower())
    return set(split) | set(_TOKEN.findall(text.lower())) | {a + b for a, b in zip(split, split[1:], strict=False)}


def names(words: tuple[str, ...], text: str) -> bool:
    return any(t.startswith(w) for t in _tokens(text) for w in words)


def _texts(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from _texts(v)
    elif isinstance(value, (list, tuple, set)):
        for v in value:
            yield from _texts(v)
    elif isinstance(value, str):
        yield value


def schema_texts(card: dict[str, Any], nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> set[str]:
    """Everything the graph calls something: from the card, and from the records themselves."""
    out = {*card["node_labels"], *card["relationship_types"]}
    out |= {p for v in card["node_properties"].values() for p in v}
    out |= set(_texts(card.get("entity_descriptions") or {}))
    for n in nodes:
        out |= {n["label"], *(n.get("labels") or ()), *(n.get("properties") or {})}
    for e in links:
        out |= {e["type"], *(e.get("properties") or {})}
    return out


def category_values(nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> set[str]:
    """Short values that repeat, as in ``type: insurance``: a graph may name a thing there and not in its schema."""
    seen: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for where, records in (("n", nodes), ("e", links)):
        for r in records:
            for k, v in (r.get("properties") or {}).items():
                seen[where + str(r.get("label") or r.get("type")), k].update(x for x in _texts(v) if len(x) <= SHORT)
    return {x for c in seen.values() if len(c) <= MOST_CATEGORIES and sum(c.values()) >= 2 * len(c) for x in c}


class Around:
    """An entity's own values and those one link away."""

    def __init__(self, nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> None:
        self.nodes = {n["id"]: n for n in nodes}
        self.near: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
        for e in links:
            self.near[e["source_id"]].append((e["target_id"], e))
            self.near[e["target_id"]].append((e["source_id"], e))

    def _own(self, i: str) -> Iterator[str]:
        n = self.nodes[i]
        yield str(n.get("name") or "")
        yield from _texts(n.get("properties") or {})

    def mentions(self, i: str, words: tuple[str, ...]) -> bool:
        return any(names(words, t) for t in self._own(i)) or any(
            names(words, t) for j, e in self.near[i] for t in (*self._own(j), *_texts(e.get("properties") or {})))


def draw(card: dict[str, Any], nodes: list[dict[str, Any]], links: list[dict[str, Any]], *, split_as: str | None = None,
         used: frozenset[str] = frozenset()) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Twice as many plans as are wanted, where the graph allows it, and why each other topic was passed over."""
    ds = card["dataset"]
    rng = random.Random(f"{SEED}|{ds}|{LINE}")
    schema, categories, around = schema_texts(card, nodes, links), category_values(nodes, links), Around(nodes, links)
    shared = Counter(str(n.get("name") or "").strip().lower() for n in nodes)
    by_kind: dict[str, list[str]] = defaultdict(list)
    for n in nodes:
        if n["id"] not in used and CG.split_of(split_as or ds, n["id"]) == "tuning":
            by_kind[n["label"]].append(n["id"])
    kinds = sorted(by_kind)
    rng.shuffle(kinds)
    for v in by_kind.values():
        v.sort()
        rng.shuffle(v)
    topics = list(TOPICS)
    rng.shuffle(topics)
    out: list[dict[str, Any]] = []
    passed: dict[str, str] = {}
    turn = 0
    for asked, entities, words in topics:
        if len(out) == 2 * WANTED:
            break
        if any(names(words, t) for t in schema):
            passed[asked] = "a word for it is in the schema"
            continue
        if any(names(words, t) for t in categories):
            passed[asked] = "a word for it is a category value"
            continue
        for by_name in (len(out) % 2 == 1, len(out) % 2 == 0):       # the other way only if this one finds nobody
            for step in range(len(kinds)):
                kind = kinds[(turn + step) % len(kinds)]
                i = next((i for i in by_kind[kind] if _can_be_named(around.nodes[i], shared, by_name) and not around.mentions(i, words)), None)
                if i is not None:
                    break
            else:
                continue
            by_kind[kind].remove(i)
            turn += step + 1
            name = str(around.nodes[i].get("name") or "").strip()
            out.append({"start": i, "kind": kind, "ref": name if by_name else i, "asked": asked, "entities": entities, "words": list(words)})
            break
        else:
            passed[asked] = "no entity can be named for it"
    return out, passed


def _can_be_named(n: dict[str, Any], shared: Counter[str], by_name: bool) -> bool:
    name = str(n.get("name") or "").strip()
    if by_name:
        return 2 < len(name) <= 80 and shared[name.lower()] == 1 and name.lower() != n["id"].lower()
    return CG.is_public_id(n["id"])


def in_words(plan: dict[str, Any]) -> str:
    return f"Start with the {CG.plain_label(plan['kind'])} {plan['ref']}. Asked for: {plan['asked']}. The graph holds nothing of this kind."


def problems(plan: dict[str, Any], text: str) -> list[str]:
    if not text:
        return ["empty"]
    rest = re.sub(re.escape(plan["ref"]), " ", text, flags=re.IGNORECASE)
    out = [] if plan["ref"].lower() in text.lower() else [f"missing the exact reference '{plan['ref']}'"]
    if not names(tuple(plan["words"]), rest):
        out.append(f"does not say what is asked for: {plan['asked']}")
    return out + [f"hints that it may be missing: '{m}'" for m in _DOUBT.findall(rest)] + CG.schema_label_copied(plan["kind"], rest)


def word(writer: CG.Writer, card: dict[str, Any], plan: dict[str, Any]) -> str | None:
    """The question for a plan, in at most two tries."""
    user = "\n".join(f"- {r}" for r in (
        f"Refer to the known entity exactly as: {plan['ref']}", f"The known entity is a {CG.plain_label(plan['kind'])}.",
        f"Ask for exactly this and nothing else: {plan['asked']} ('it' is the known entity).",
        "Ask as if the answer surely existed. Do not mention a graph or a database."))
    system, more = CG.SYS_QUESTION_GENERAL if CG.is_general(card) else CG.SYS_QUESTION, ""
    for _ in range(2):
        text = CG._one_line(writer(system, user + more))
        if not (bad := problems(plan, text)):
            return text
        more = f"\n- Your last attempt broke the rules ({'; '.join(bad)}). Rewrite."
    return None


def make(card: dict[str, Any], nodes: list[dict[str, Any]], links: list[dict[str, Any]], writer: CG.Writer, *,
         split_as: str | None = None, used: frozenset[str] = frozenset()) -> dict[str, Any]:
    plans, passed = draw(card, nodes, links, split_as=split_as, used=used)
    kept, refused = [], []
    for plan in plans:
        if len(kept) == WANTED:
            break
        text = word(writer, card, plan)
        key = f"{card['dataset']}|{LINE}|{plan['start']}|{plan['asked']}"
        q = {"id": "NG-" + hashlib.sha256(key.encode()).hexdigest()[:12], "question": text or "", "plan": plan, "means": in_words(plan)}
        (kept if text else refused).append(q if text else q | {"part": LINE, "reason": "could not be worded by the rules"})
    return {"questions": kept, "refused": refused, "topics_passed_over": passed, "rules": RULES}


__all__ = ["LINE", "RULES", "TOPICS", "WANTED", "Around", "category_values", "draw", "in_words", "make", "names", "problems", "schema_texts", "word"]
