#!/usr/bin/env python3
"""Era 2 Step 15, Phase G: 60 sealed questions that go from one graph to the other.

THE SHAPES IN THIS FILE ARE PART OF THE SEALED SET, like ``scripts/era2_step15_questions.py``.

The known answers are computed in plain Python from the files the two graphs are loaded from. The
two graphs are joined by the identifiers the sources give for each other. Only CAPEC gives any that
count: its ATTACK taxonomy mappings. ATT&CK v19.0 names CAPEC ids on retired techniques only.

    draw  --file F     seeded draw of the facts, for the writer
    build --file F     join facts and hand-written wordings into bank.json
    check              every check, counts only
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import era2_step15_questions as base  # noqa: E402
from era2_step15_questions import (  # noqa: E402
    ATTR, BANKS, DOWN, IDS, MIT, MITBY, NUMBER, RAW, ROOT, SEED, SUBS, SW, TAC, TS, UP, VALUE, WK, WKBY, Graph, by_c, by_g, by_s, d, sha, walk,
)  # fmt: skip

FOLDER = BANKS / "study-2026-12-29-cross"
GROUPS = {"attack_to_capec": 15, "capec_to_attack": 15, "one_link_further": 15, "both_sides": 9, "empty": 6}
BANDS = {"few": (1, 10), "medium": (11, 40), "many": (41, 10**6)}


class Pair:
    """Both graphs and the join between them."""

    def __init__(self) -> None:
        self.a, self.c = Graph("attack"), Graph("capec")
        self.to_c, self.to_a = collections.defaultdict(set), collections.defaultdict(set)
        self.dead: dict[str, set[str]] = collections.defaultdict(set)  # patterns naming a technique the ATT&CK graph lacks
        self.recorded = 0
        for s, kind, t in self.c.edges:
            if kind != "MAPS_TO" or self.c.prop(t, "taxonomy_name") != "ATTACK":
                continue
            self.recorded += 1
            tech = self.a.by_pub.get("T" + self.c.prop(t, "entry_id"))
            if tech:
                self.to_c[tech].add(s)
                self.to_a[s].add(tech)
            else:
                self.dead[s].add(self.c.prop(t, "entry_id"))

    def graph(self, i: str) -> Graph:
        return self.a if i in self.a.nodes else self.c

    def capec(self, techs) -> set[str]:
        return {p for t in techs for p in self.to_c.get(t, ())}

    def attack(self, patterns) -> set[str]:
        """Techniques matched to the patterns. Remembers which patterns were crossed, for the dead-id test."""
        self.crossed = set(patterns)
        return {t for p in patterns for t in self.to_a.get(p, ())}

    def links(self, i: str) -> int:
        g = self.graph(i)
        return sum(len(table[k].get(i, ())) for table in (g.out, g.inn) for k in table)


SHAPES: dict[str, tuple] = {}


def shape(name: str, group: str, *slots, kind: str = IDS):
    def wrap(fn):
        SHAPES[name] = (group, slots, fn, kind)
        return fn

    return wrap


ALONE = "techniques and sub-techniques (each counted only where it is matched itself)"


def there(name, group, slot, phrase, *steps):
    """ATT&CK entry, own links, across, then CAPEC links after the '|'."""
    cut = steps.index("|")

    @shape(name, group, slot)
    def fn(x: Pair, i):
        return walk(x.c, x.capec(walk(x.a, i, *steps[:cut])), *steps[cut + 1 :]), phrase.format(a=d(x.a, i))


def back(name, group, slot, phrase, *steps):
    cut = steps.index("|")

    @shape(name, group, slot)
    def fn(x: Pair, i):
        return walk(x.a, x.attack(walk(x.c, i, *steps[:cut])), *steps[cut + 1 :]), phrase.format(a=d(x.c, i))


MATCH = "attack patterns matched to"
there("x_tech_ap", "attack_to_capec", "Leaf", f"All {MATCH} {{a}}.", "|")
there("x_parent_ap", "attack_to_capec", "Parent", f"All {MATCH} at least one sub-technique of {{a}} (matches of {{a}} itself not counted).", SUBS, "|")
there("x_group_ap", "attack_to_capec", "PlainGroup", f"All {MATCH} at least one technique or sub-technique that {{a}} uses.", TS, "|")
there("x_sw_ap", "attack_to_capec", "Software", f"All {MATCH} at least one technique or sub-technique that {{a}} uses.", TS, "|")
there("x_mit_ap", "attack_to_capec", "Mitigation", f"All {MATCH} at least one technique or sub-technique that {{a}} mitigates.", MIT, "|")
there("x_camp_ap", "attack_to_capec", "Campaign", f"All {MATCH} at least one technique or sub-technique used in {{a}}.", TS, "|")

back("x_ap_tech", "capec_to_attack", "AttackPattern", f"All {ALONE} matched to {{a}}.", "|")
back("x_cwe_tech", "capec_to_attack", "Weakness", f"All {ALONE} matched to at least one attack pattern linked to {{a}}.", WKBY, "|")
back("x_kids_tech", "capec_to_attack", "AttackPattern", f"All {ALONE} matched to at least one direct child of {{a}}.", DOWN, "|")
back("x_up_tech", "capec_to_attack", "AttackPattern", f"All {ALONE} matched to the direct parent or parents of {{a}}.", UP, "|")

there("x_tech_cwe", "one_link_further", "Leaf", "All weaknesses linked to at least one attack pattern matched to {a}.", "|", WK)
there("x_tech_kids", "one_link_further", "Leaf", "All attack patterns that are direct children of at least one attack pattern matched to {a}.", "|", DOWN)
there("x_sw_cwe", "one_link_further", "Software", f"All weaknesses linked to at least one attack pattern matched to a technique or sub-technique that {{a}} uses.", TS, "|", WK)
there("x_mit_cwe", "one_link_further", "Mitigation", f"All weaknesses linked to at least one attack pattern matched to a technique or sub-technique that {{a}} mitigates.", MIT, "|", WK)
there("x_group_up", "one_link_further", "PlainGroup", f"All attack patterns that are the direct parent of at least one attack pattern matched to a technique or sub-technique that {{a}} uses.", TS, "|", UP)
there("x_ds_ap", "attack_to_capec", "DetectionStrategy", f"All {MATCH} the technique or sub-technique that {{a}} detects.", base.DETS, "|")
there("x_an_ap", "attack_to_capec", "Analytic", f"All {MATCH} the technique or sub-technique detected by the detection strategy that {{a}} belongs to.", base.ANAOF, base.DETS, "|")
there("x_camp_cwe", "one_link_further", "Campaign", "All weaknesses linked to at least one attack pattern matched to a technique or sub-technique used in {a}.", TS, "|", WK)
there("x_sw_kids", "one_link_further", "Software", "All attack patterns that are direct children of at least one attack pattern matched to a technique or sub-technique that {a} uses.", TS, "|", DOWN)
TACTICS = "All tactics that contain at least one technique or sub-technique matched to"
back("x_ap_tac", "capec_to_attack", "AttackPattern", TACTICS + " {a}.", "|", TAC)
back("x_cwe_tac", "capec_to_attack", "Weakness", TACTICS + " an attack pattern linked to {a}.", WKBY, "|", TAC)
back("x_kids_tac", "capec_to_attack", "AttackPattern", TACTICS + " a direct child of {a}.", DOWN, "|", TAC)
back("x_up_tac", "capec_to_attack", "AttackPattern", TACTICS + " a direct parent of {a}.", UP, "|", TAC)
back("x_ap_an", "capec_to_attack", "AttackPattern", "All analytics of the detection strategies that detect a technique or sub-technique matched to {a}.", "|", base.DET, base.ANA)
back("x_none_mit", "empty", "AttackPattern", "All ATT&CK mitigations linked to at least one technique or sub-technique matched to {a}.", "|", MITBY)
back("x_none_by", "empty", "AttackPattern", "All software linked as using at least one technique or sub-technique matched to {a}.", "|", by_s)


@shape("x_ap_os", "capec_to_attack", "AttackPattern", kind=VALUE)
def _(x, p):
    techs = x.attack({p})
    platforms = x.a.prop(next(iter(techs)), "x_mitre_platforms") if len(techs) == 1 else None
    return sorted(platforms or []), f"The platform list of the one technique or sub-technique matched to {d(x.c, p)}."


back("x_ap_groups", "one_link_further", "AttackPattern", "All groups linked as users of at least one technique or sub-technique matched to {a} (campaigns not counted).", "|", by_g)
back("x_ap_sw", "one_link_further", "AttackPattern", "All software linked as using at least one technique or sub-technique matched to {a}.", "|", by_s)
back("x_ap_mit", "one_link_further", "AttackPattern", "All ATT&CK mitigations linked to at least one technique or sub-technique matched to {a}.", "|", MITBY)
back("x_ap_tactic", "one_link_further", "AttackPattern", "All tactics that contain at least one technique or sub-technique matched to {a}.", "|", TAC)
back("x_ap_camp", "one_link_further", "AttackPattern", "All campaigns linked as using at least one technique or sub-technique matched to {a}.", "|", by_c)


def severe(x: Pair, patterns, level):
    return {p for p in patterns if x.c.prop(p, "Typical_Severity") == level}


@shape("x_sw_tech_sev", "both_sides", "Software", ["Very High", "High", "Low"])
def _(x, i, level):
    return {t for t in walk(x.a, i, TS) if severe(x, x.to_c.get(t, ()), level)}, f"All {ALONE} that {d(x.a, i)} uses and that are matched to at least one attack pattern whose typical severity is exactly {level}."


@shape("x_group_ap_like", "both_sides", "PlainGroup", ["High", "Low"])
def _(x, i, level):
    got = {p for p in x.capec(walk(x.a, i, TS)) if x.c.prop(p, "Likelihood_Of_Attack") == level}
    return got, f"All {MATCH} at least one technique or sub-technique that {d(x.a, i)} uses whose likelihood of attack is exactly {level}."


@shape("x_cwe_tech_mit", "both_sides", "Weakness", "Mitigation")
def _(x, w, m):
    return x.attack(walk(x.c, w, WKBY)) & walk(x.a, m, MIT), f"All {ALONE} matched to at least one attack pattern linked to {d(x.c, w)} and mitigated by {d(x.a, m)}."


@shape("x_cwe_tech_os", "both_sides", "Weakness", ["Linux", "macOS", "Network Devices", "IaaS"])
def _(x, w, v):
    return base.has(x.a, x.attack(walk(x.c, w, WKBY)), "x_mitre_platforms", v), f"All {ALONE} matched to at least one attack pattern linked to {d(x.c, w)} whose platform list includes {v}."


@shape("x_n_mit_matched", "both_sides", "Mitigation", kind=NUMBER)
def _(x, m):
    return len({t for t in walk(x.a, m, MIT) if x.to_c.get(t)}), f"The number of {ALONE} that {d(x.a, m)} mitigates and that are matched to at least one attack pattern."


@shape("x_max_ap_groups", "both_sides", "AttackPattern")
def _(x, p):
    techs = x.attack({p})
    best = base.top(x.a, techs, lambda t: len(walk(x.a, t, by_g))) if len(techs) > 1 else set()
    return (best if len(best) == 1 else set()), f"Of the {ALONE} matched to {d(x.c, p)}, the one used by the most groups."


@shape("x_none_tech", "empty", "Leaf")
def _(x, t):
    return x.capec({t}), f"All {MATCH} {d(x.a, t)}."


@shape("x_none_ap", "empty", "AttackPattern")
def _(x, p):
    return x.attack({p}), f"All {ALONE} matched to {d(x.c, p)}."


@shape("x_none_sw", "empty", "Software")
def _(x, s):
    return x.capec(walk(x.a, s, TS)), f"All {MATCH} at least one technique or sub-technique that {d(x.a, s)} uses."


@shape("x_none_camp", "empty", "AttackPattern")
def _(x, p):
    return walk(x.a, x.attack({p}), by_c), f"All campaigns linked as using at least one technique or sub-technique matched to {d(x.c, p)}."


# shape, how many, least and greatest answer size
PLAN = [
    ("x_tech_ap", 2, 1, 30), ("x_parent_ap", 2, 1, 30), ("x_group_ap", 4, 1, 40), ("x_sw_ap", 4, 1, 40), ("x_mit_ap", 2, 1, 40), ("x_camp_ap", 1, 1, 40),
    ("x_ap_tech", 6, 1, 30), ("x_cwe_tech", 4, 1, 30), ("x_kids_tech", 3, 1, 30), ("x_up_tech", 2, 1, 30),
    ("x_tech_cwe", 1, 1, 30), ("x_tech_kids", 1, 1, 30), ("x_sw_cwe", 2, 1, 30), ("x_group_up", 1, 1, 30), ("x_mit_cwe", 1, 1, 30), ("x_ap_groups", 2, 1, 60), ("x_ap_sw", 2, 1, 60), ("x_ap_mit", 2, 1, 30), ("x_ap_tactic", 2, 1, 15), ("x_ap_camp", 1, 1, 30),
    ("x_sw_tech_sev", 2, 1, 30), ("x_group_ap_like", 1, 1, 30), ("x_cwe_tech_mit", 2, 1, 30), ("x_cwe_tech_os", 2, 1, 30), ("x_n_mit_matched", 1, 2, 60), ("x_max_ap_groups", 1, 1, 1),
    ("x_none_tech", 1, 0, 0), ("x_none_ap", 2, 0, 0), ("x_none_sw", 2, 0, 0), ("x_none_camp", 1, 0, 0),
]  # fmt: skip


#: Facts CAPEC alone would answer. They are taken out after the first draw and drawn again as REPLACED says.
CAPEC_ALONE = {"x_tech_ap", "x_parent_ap", "x_ap_tech", "x_cwe_tech", "x_kids_tech", "x_up_tech", "x_tech_cwe", "x_tech_kids", "x_none_tech", "x_none_ap"}
REPLACED = [
    ("x_ds_ap", 2, 1, 30), ("x_an_ap", 1, 1, 30), ("x_mit_ap", 1, 1, 40),
    ("x_ap_os", 4, 1, 12), ("x_ap_tac", 3, 1, 15), ("x_ap_an", 2, 1, 30), ("x_cwe_tac", 3, 1, 15), ("x_kids_tac", 2, 1, 15), ("x_up_tac", 1, 1, 15),
    ("x_camp_cwe", 1, 1, 30), ("x_sw_kids", 1, 1, 30),
    ("x_none_mit", 1, 0, 0), ("x_none_by", 1, 0, 0), ("x_none_camp", 1, 0, 0),
]  # fmt: skip


def size_of(answer) -> int:
    return answer if isinstance(answer, int) else len(answer)


def sound(x: Pair, more: Pair, name: str, params: list, answer) -> bool:
    """No second reading: no dead id on the way, no unlinked name in a text, no roll-up, no campaign detour."""
    x.crossed = set()
    fn = SHAPES[name][2]
    fn(x, *params)
    if any(x.dead.get(p) for p in x.crossed):
        return False
    if fn(more, *params)[0] != answer:
        return False
    if name in ("x_ap_groups", "x_max_ap_groups"):
        techs = x.attack({params[0]})
        if any(not walk(x.a, t, by_c, ATTR) <= walk(x.a, t, by_g) for t in techs):
            return False
    if name in ("x_ap_groups", "x_ap_sw", "x_ap_mit", "x_ap_camp", "x_none_camp", "x_none_mit", "x_none_by", "x_ap_os", "x_ap_an", "x_max_ap_groups"):
        techs = x.attack({params[0]})
        if not techs or any(x.a.out["HAS_SUBTECHNIQUE"].get(t) for t in techs):
            return False
    if name == "x_none_tech":  # nothing on its parent either, so a rolled-up reading is empty as well
        return not x.capec(walk(x.a, params[0], base.PARENT))
    if name == "x_none_ap":  # nor on its parents or children
        return not x.attack(walk(x.c, params[0], UP) | walk(x.c, params[0], DOWN))
    if name == "x_none_sw":
        return len(walk(x.a, params[0], TS)) >= 2 and not x.capec(walk(x.a, params[0], TS, base.PARENT))
    return True


def study_entries() -> set[str]:
    used = set()
    for name in ("attack", "capec"):
        for q in json.loads((base.bank_dir(name) / "bank.json").read_text())["questions"]:
            used |= {n["graph_id"] for n in q["named_entries"] if n["graph_id"]}
    return used


def with_text_links(x: Pair) -> Pair:
    more = Pair()
    more.a, more.c = base.with_texts(x.a)[0], base.with_texts(x.c)[0]
    for p, ts in more.c.out["MAPS_TO"].items():
        for t in ts:
            tech = x.a.by_pub.get("T" + str(x.c.prop(t, "entry_id"))) if x.c.prop(t, "taxonomy_name") == "ATTACK" else None
            if tech:
                more.to_a[p].add(tech)
                more.to_c[tech].add(p)
    return more


def draw(x: Pair) -> list[dict]:
    rng = random.Random(f"{SEED}-cross")
    more = with_text_links(x)
    strict = {**base.used_entries(x.a, True), **base.used_entries(x.c, True)}
    banks = {**base.used_entries(x.a, False), **base.used_entries(x.c, False)}
    bad = base.bad_name(x.a) | base.bad_name(x.c)
    taken = study_entries()
    band_count: collections.Counter = collections.Counter()

    by_slot: dict[str, list] = {}
    guarded = False

    def tier(i: str) -> int:
        return 2 if i in banks else 1 if i in strict else 0

    def pool(slot) -> list:
        if isinstance(slot, list):
            return slot
        if slot in by_slot:
            return [i for i in by_slot[slot] if i not in taken]
        g = x.c if slot in ("AttackPattern", "Weakness") else x.a
        by_slot[slot] = [i for i in base.slot_pool(g, slot) if i not in bad]
        return [i for i in by_slot[slot] if i not in taken]

    def one(name: str, lo: int, hi: int) -> dict:
        group, slots, fn, _ = SHAPES[name]
        starts, second = pool(slots[0]), pool(slots[1]) if len(slots) > 1 else [None]
        order = sorted(BANDS, key=lambda b: (band_count[b], rng.random()))
        for level in (0, 1, 2):
            for band in order:
                low, high = BANDS[band]
                pairs = [(i, j) for i in starts if tier(i) <= level and low <= x.links(i) <= high for j in second if j is None or j not in x.a.nodes or tier(j) <= level]
                rng.shuffle(pairs)
                for i, j in pairs:
                    params = [i] if j is None else [i, j]
                    answer, means = fn(x, *params)
                    if guarded and (name_tells(x, params) or (name == "x_max_ap_groups" and sum(bool(walk(x.a, t, by_g)) for t in x.to_a.get(i, ())) < 2)):
                        continue
                    if not lo <= size_of(answer) <= hi or not sound(x, more, name, params, answer):
                        continue
                    named = [p for p in params if p in x.a.nodes or p in x.c.nodes]
                    taken.update(named)
                    band_count[band] += 1
                    return {"group": group, "shape": name, "params": params, "named": named, "means": means, "size": size_of(answer), "band": band, "tier": max(map(tier, named))}
        raise SystemExit(f"no fact for {name}")

    facts = [one(name, lo, hi) for name, n, lo, hi in PLAN for _ in range(n)]
    drawn_first = rng

    def twin(f: dict, others: list[dict]) -> bool:
        """The same shape over the same matched techniques: two wordings of one question."""
        same = lambda f: (f["shape"], frozenset(x.attack({f["params"][0]})))  # noqa: E731
        return bool(same(f)[1]) and same(f) in map(same, others)

    again = [f for n, f in enumerate(facts) if f["shape"] not in CAPEC_ALONE and twin(f, facts[:n])]
    for f in [*again, *(f for f in facts if f["shape"] in CAPEC_ALONE)]:
        facts.remove(f)
        band_count[f["band"]] -= 1
        taken.difference_update(f["named"])
    rng = random.Random(f"{SEED}-cross-both")
    span = {name: (lo, hi) for name, _, lo, hi in PLAN}
    for name, lo, hi in [*((n, lo, hi) for n, k, lo, hi in REPLACED for _ in range(k)), *((f["shape"], *span[f["shape"]]) for f in again)]:
        while twin(new := one(name, lo, hi), facts):
            band_count[new["band"]] -= 1
        facts.append(new)
    rng = drawn_first
    facts.sort(key=lambda f: list(GROUPS).index(f["group"]))
    # last, facts whose attack pattern has much the same name as its technique, so that ATT&CK alone would do
    rng, guarded = random.Random(f"{SEED}-cross-names"), True
    for n, f in enumerate(facts):
        if name_tells(x, f["params"]):
            band_count[f["band"]] -= 1
            others = facts[:n] + facts[n + 1 :]
            name = f["shape"]
            low, high = next((lo, hi) for shape_name, _, lo, hi in [*PLAN, *REPLACED] if shape_name == name)
            while twin(new := one(name, low, high), others):
                band_count[new["band"]] -= 1
            facts[n] = new
    rng = drawn_first
    # attack patterns are named by name only: their public id would name the database
    free = [f for f in facts if all(x.graph(i) is x.a for i in f["named"])]
    by_id = {id(f) for f in facts if any(x.c.nodes.get(i, {}).get("label") == "Weakness" or x.graph(i).label(i) in base.ID_ONLY for i in f["named"])}
    by_id |= {id(f) for f in rng.sample(free, max(0, min(len(free), 20 - len(by_id))))}
    for n, f in enumerate(facts, 1):
        f["key"], f["by_id"] = f"S15-X-{n:03d}", id(f) in by_id
    return facts


def solve(x: Pair, name: str, params: list) -> dict:
    answer = SHAPES[name][2](x, *params)[0]
    if isinstance(answer, int):
        return {"answer_type": NUMBER, "answer": answer, "expected_exit": "answer"}
    if SHAPES[name][3] == VALUE:
        return {"answer_type": VALUE, "answer": answer, "expected_exit": "answer"}
    pub = lambda i: x.graph(i).pub(i)  # noqa: E731
    order = sorted(answer, key=lambda i: (pub(i).split("-")[0], len(pub(i)), pub(i)))
    entries = [{"id": pub(i), "graph_id": i, "dataset": x.graph(i).dataset, "label": x.graph(i).label(i), "name": x.graph(i).name(i) or None} for i in order]
    return {"answer_type": IDS, "answer": [e["id"] for e in entries], "expected_exit": "answer" if order else "nothing_found", "answer_entries": entries}


def band_of(links: int) -> str:
    return next(b for b, (lo, hi) in BANDS.items() if lo <= links <= hi)


class Missing(Exception):
    """Something was asked of the source that is not at hand."""


class Closed(dict):
    def __getitem__(self, key):
        raise Missing(key)

    def get(self, key, default=None):
        raise Missing(key)


def one_source(x: Pair, only: str) -> Pair:
    """The pair as someone with one source sees it: whatever the other one records raises Missing.

    CAPEC holds the matches, and with them the ids and names of the matched techniques. The id of a
    sub-technique also gives away its parent, so those links stay readable without ATT&CK.
    """
    import copy

    lone = copy.copy(x)
    shut = copy.copy(x.a if only == "capec" else x.c)
    shut.out, shut.inn = Closed(), Closed()

    def prop(i, key):
        raise Missing(key)

    shut.prop = prop
    if only == "capec":

        class ByNumber(dict):
            def __init__(self, table):
                super().__init__(table)

            def __getitem__(self, kind):
                if kind != "HAS_SUBTECHNIQUE":
                    raise Missing(kind)
                return dict.__getitem__(self, kind)

        shut.out, shut.inn = ByNumber(x.a.out), ByNumber(x.a.inn)
        lone.a = shut
    else:
        lone.c, lone.to_a, lone.to_c = shut, Closed(), Closed()
    return lone


def words_of(name: str) -> set[str]:
    """The words that carry a name, cut to their stems so that "Modification" meets "Modify"."""
    small = {"a", "an", "and", "as", "by", "for", "from", "in", "into", "of", "on", "or", "over", "the", "to", "via", "with"}
    return {w[:5] for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in small}


def alike(one: str, two: str) -> bool:
    """Whether a reader would take one name for the other: one holds the other, or they share half their words."""
    for part in {two, *re.split(r"\s*[/:]\s*", two)}:
        a, b = words_of(one), words_of(part)
        if a and b and (a <= b or b <= a or len(a & b) / len(a | b) >= 0.5):
            return True
    return False


def nearest_names(x: Pair, name: str) -> set[str]:
    """The techniques whose names share the most telling words with a name; rare words count for more."""
    if not hasattr(x, "tech_words"):
        x.tech_words = {t: words_of(x.a.name(t)) for t in x.a.by_label["Technique"] + x.a.by_label["SubTechnique"]}
        x.word_use = collections.Counter(w for ws in x.tech_words.values() for w in ws)
    mine = words_of(name)
    near = lambda w: any(w == v or (min(len(w), len(v)) >= 4 and (w.startswith(v) or v.startswith(w))) for v in mine)  # noqa: E731
    score = {t: sum(math.log(len(x.tech_words) / x.word_use[w]) for w in ws if near(w)) for t, ws in x.tech_words.items()}
    best = max(score.values())
    return {t for t, v in score.items() if v >= best - 1e-9} if best > 0 else set()


def name_tells(x: Pair, params: list) -> bool:
    """Whether the name of the attack pattern in the question leads to a matched technique without the join.

    It does if the two names are alike, or if a matched technique is among the at most three nearest names.
    """
    p = params[0]
    if x.graph(p) is not x.c or not x.to_a.get(p):
        return False
    near = nearest_names(x, x.c.name(p))
    return any(alike(x.c.name(p), x.a.name(t)) for t in x.to_a[p]) or (len(near) <= 3 and bool(near & x.to_a[p]))


def enough_alone(x: Pair, name: str, params: list) -> list[str]:
    """Which single sources give the known answer without the other."""
    fn, got = SHAPES[name][2], []
    for only in ("capec", "attack"):
        try:
            if fn(one_source(x, only), *params)[0] == fn(x, *params)[0]:
                got.append(only)
        except Missing:
            pass
    if name_tells(x, params) and "attack" not in got:
        got.append("attack")
    return got


def build(wording: Path) -> None:
    x = Pair()
    words = dict(line.split("|", 1) for line in wording.read_text().splitlines() if line.strip())
    questions = []
    for f in draw(x):
        start = f["params"][0]
        named = [{"id": x.graph(i).pub(i), "graph_id": i, "dataset": x.graph(i).dataset, "name": x.graph(i).name(i) or None, "label": x.graph(i).label(i), "in_graph": True, "links": x.links(i)} for i in f["named"]]
        questions.append({
            "id": f["key"], "dataset": "attack+capec", "group": f["group"], "question": words[f["key"][-3:]].strip(), "means": f["means"], "named_entries": named,
            "named_by": "id" if f["by_id"] else "name", "earlier_use": ["none", "older sets only", "banks folder"][f["tier"]],
            "start": x.graph(start).dataset, "links": x.links(start), "start_links": x.links(start), "start_band": band_of(x.links(start)), "one_source_suffices": enough_alone(x, f["shape"], f["params"]),
            **solve(x, f["shape"], f["params"]), "fact": {"shape": f["shape"], "params": f["params"]},
        })  # fmt: skip
    live = sum(len(v) for v in x.to_a.values())
    count = lambda key: dict(collections.Counter(q[key] for q in questions))  # noqa: E731
    meta = {
        "study": "Era 2 Step 15, Phase G", "dataset": "attack+capec", "created": "2026-12-29", "seed": SEED, "sealed": True, "n": len(questions),
        "writer": "claude-opus-5-6 (Claude Code subagent)", "generator": "scripts/era2_step15_cross_questions.py", "groups": count("group"), "exits": count("expected_exit"),
        "named_by": count("named_by"), "start": count("start"), "start_band": count("start_band"), "bands": {b: f"{lo} to {hi}" if hi < 10**6 else f"{lo} and more" for b, (lo, hi) in BANDS.items()},
        "one_source_suffices": sum(bool(q["one_source_suffices"]) for q in questions),
        "join": {"recorded_in": "CAPEC taxonomy mappings to ATTACK", "recorded": x.recorded, "both_ends_loaded": live, "techniques_matched": len(x.to_c), "patterns_matched": len(x.to_a), "recorded_in_attack_on_loaded_techniques": 0},
        "entries_used_before": sorted({n["id"] for q in questions if q["earlier_use"] != "none" for n in q["named_entries"]}),
        "sources": {str(p.relative_to(ROOT)): sha(p) for p in [*x.a.files, *x.c.files, *RAW.values()]},
    }  # fmt: skip
    FOLDER.mkdir(parents=True, exist_ok=True)
    (FOLDER / "bank.json").write_text(json.dumps({"meta": meta, "questions": questions}, indent=1, ensure_ascii=False) + "\n")


def raw_join() -> tuple[set, int, int]:
    """The matches read from the raw XML, and how often raw ATT&CK names a CAPEC id (all, on loaded techniques)."""
    nodes, edges = base.raw_capec()
    objects = json.loads(RAW["attack"].read_text())["objects"]
    alive = {("T" + r["external_id"][1:]) for o in objects if o["type"] == "attack-pattern" and not o.get("revoked") and not o.get("x_mitre_deprecated") for r in o["external_references"] if r["source_name"] == "mitre-attack"}
    named = [(o, r) for o in objects for r in o.get("external_references", []) if r.get("source_name") == "capec"]
    match = {(s, "T" + t[1]) for s, k, t in edges if k == "MAPS_TO" and t[0] == "ATTACK" and "T" + t[1] in alive}
    return match, len(named), sum(not o.get("revoked") and not o.get("x_mitre_deprecated") for o, _ in named)


def check() -> int:
    bad = 0

    def report(what: str, wrong) -> None:
        nonlocal bad
        wrong = list(wrong)
        bad += len(wrong)
        print(f"  {'ok  ' if not wrong else 'FAIL'} {what}{': ' + ', '.join(map(str, wrong[:8])) if wrong else ''}")

    x = Pair()
    more = with_text_links(x)
    bank = json.loads((FOLDER / "bank.json").read_text())
    meta, qs = bank["meta"], bank["questions"]
    print(len(qs), {k: meta[k] for k in ("groups", "exits", "named_by", "start", "start_band", "one_source_suffices", "join")})
    match, in_attack, in_attack_live = raw_join()
    print(f"  raw ATT&CK names a CAPEC id {in_attack} times, {in_attack_live} of them on loaded techniques")
    report("join equals the raw source", match ^ {(p, x.a.pub(t)) for p, ts in x.to_a.items() for t in ts})
    report("ATT&CK records no usable match", range(in_attack_live))
    report("source checksums", [p for p, h in meta["sources"].items() if sha(ROOT / p) != h])
    report("group counts", [k for k, n in GROUPS.items() if sum(q["group"] == k for q in qs) != n])
    again = {q["id"]: json.loads(json.dumps(solve(x, q["fact"]["shape"], q["fact"]["params"]))) for q in qs}
    report("known answers recompute", [q["id"] for q in qs if any(q.get(k) != v for k, v in again[q["id"]].items())])
    report("meanings recompute", [q["id"] for q in qs if SHAPES[q["fact"]["shape"]][2](x, *q["fact"]["params"])[1] != q["means"]])
    report("exit and answer agree", [q["id"] for q in qs if (q["expected_exit"] == "answer") != bool(q["answer"]) or (q["group"] == "empty") != (q["expected_exit"] == "nothing_found")])
    report("one reading each", [q["id"] for q in qs if not sound(x, more, q["fact"]["shape"], q["fact"]["params"], SHAPES[q["fact"]["shape"]][2](x, *q["fact"]["params"])[0])])
    alone = {q["id"]: enough_alone(x, q["fact"]["shape"], q["fact"]["params"]) for q in qs}
    print(f"  answered by CAPEC alone: {sum('capec' in v for v in alone.values())}, by ATT&CK alone: {sum('attack' in v for v in alone.values())}")
    report("every question needs both sources", [k for k, v in alone.items() if v])
    report("start links recount", [q["id"] for q in qs if not q["links"] == q["start_links"] == x.links(q["fact"]["params"][0]) or q["start_band"] != band_of(q["start_links"])])
    per = collections.Counter(n["graph_id"] for q in qs for n in q["named_entries"])
    report("one question per named entry", [k for k, n in per.items() if n > 1])
    report("no named entry of the 250 study questions", set(per) & study_entries())
    for what, everything in (("the banks folder", False), ("any earlier set", True)):
        used = {**base.used_entries(x.a, everything), **base.used_entries(x.c, everything)}
        hit = [i for i in per if i in used]
        print(f"  named entries used before in {what}: {len(hit)} of {len(per)}")
        report(f"those are reported ({what})", [i for i in hit if x.graph(i).pub(i) not in meta["entries_used_before"]])
    low = {q["id"]: q["question"].lower() for q in qs}
    report("every named entry is in its question", [q["id"] for q in qs for n in q["named_entries"] if (n["id"] if q["named_by"] == "id" else n["name"]).lower() not in low[q["id"]]])
    report("the technique's mitigations are told from the pattern's", [q["id"] for q in qs if q["fact"]["shape"] in ("x_ap_mit", "x_none_mit") and not re.search(r"(?:for|against) the attack pattern", low[q["id"]])])
    report("no database is named", [i for i, t in low.items() if re.search(r"att&ck|capec|mitre|neo4j|gremlin", t)])
    tokens = [t for g in (x.a, x.c) for t in [*g.by_label, *g.out] if re.search(r"[a-z][A-Z]|_", t)]
    report("no label or link names of the graph", [q["id"] for q in qs if any(t in q["question"] for t in tokens)])
    plain = lambda t: re.sub(r"\W+", " ", t.lower()).strip()  # noqa: E731
    others = [q["question"] for n in ("attack", "capec") for q in json.loads((base.bank_dir(n) / "bank.json").read_text())["questions"]]
    old = {plain(t) for t in [*others, *base.earlier_names(base.earlier_files(True))[1]]}
    report("ids unique", [k for k, n in collections.Counter(q["id"] for q in qs).items() if n > 1])
    report("no wording twice", [n for n in collections.Counter(map(plain, low.values())).values() if n > 1])
    report("no wording of an earlier set", [i for i, t in low.items() if plain(t) in old])
    sizes = [len(q["answer"]) for q in qs if q["answer_type"] == IDS and q["answer"]]
    print(f"  list answers: {sum(s <= 30 for s in sizes)} of 1-30, {sum(s > 30 for s in sizes)} over 30")
    print("all checks passed" if not bad else f"{bad} faults")
    return int(bool(bad))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["draw", "build", "check"])
    parser.add_argument("--file", type=Path)
    args = parser.parse_args()
    if args.command == "check":
        return check()
    if not args.file:
        parser.error("draw and build need --file")
    if args.command == "build":
        build(args.file)
        return 0
    x = Pair()
    args.file.write_text("".join(f'{f["key"]} {f["group"]} {f["shape"]} size={f["size"]} {f["band"]} {x.links(f["params"][0])}{" BY-ID" if f["by_id"] else ""}{" tier" + str(f["tier"]) if f["tier"] else ""}{" SHARED-NAME" if any(x.graph(i).name_count[x.graph(i).name(i).lower()] > 1 for i in f["named"]) else ""}\n    {f["means"]}\n' for f in draw(x)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
