#!/usr/bin/env python3
"""Era 2 Step 15, Phase C: write the sealed study questions and their known answers.

THE SHAPES IN THIS FILE ARE PART OF THE SEALED SET. Nobody who builds or tunes a way of
answering may read them, the ``study-2026-12-29-*`` banks or their ``wording.json`` before
the main run.

The known answers are computed here, in plain Python, from the files the two graphs are loaded
from (``data/graphs/<dataset>/canonical/*.jsonl``). No agent, tool, query builder or database is
used. ``check`` also rebuilds the ATT&CK entries and links from the raw STIX bundle, and the CAPEC
ones from the raw XML, so that a fault in the build cannot pass unseen.

    draw   DATASET   seeded draw of the facts; writes facts to a scratch file for the writer
    build  DATASET   join facts and hand-written wordings into bank.json
    check            every check the plan asks for, counts only
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BANKS = ROOT / "docs/evaluation/banks"
SEED = 20261229


# --------------------------------------------------------------------------- the graph
class Graph:
    """One dataset, as dictionaries. ``out[link][node]`` and ``inn[link][node]`` are sets."""

    def __init__(self, dataset: str) -> None:
        self.dataset = dataset
        base = ROOT / f"data/graphs/{dataset}/canonical"
        self.files = [base / "nodes.jsonl", base / "relationships.jsonl"]
        self.nodes: dict[str, dict] = {}
        for line in self.files[0].open():
            node = json.loads(line)
            self.nodes[node["id"]] = node
        self.out: dict = collections.defaultdict(lambda: collections.defaultdict(set))
        self.inn: dict = collections.defaultdict(lambda: collections.defaultdict(set))
        self.edges: set[tuple[str, str, str]] = set()
        for line in self.files[1].open():
            rel = json.loads(line)
            s, t, kind = rel["source_id"], rel["target_id"], rel["type"]
            self.edges.add((s, kind, t))
            self.out[kind][s].add(t)
            self.inn[kind][t].add(s)
        self.by_label = collections.defaultdict(list)
        for i in sorted(self.nodes):
            self.by_label[self.nodes[i]["label"]].append(i)
        self.name_count = collections.Counter((n["name"] or "").lower() for n in self.nodes.values())
        self.by_pub = {self.pub(i): i for i in self.nodes}

    def label(self, i: str) -> str:
        return self.nodes[i]["label"]

    def name(self, i: str) -> str:
        return self.nodes[i]["name"] or ""

    def prop(self, i: str, key: str):
        return self.nodes[i]["properties"].get(key)

    def pub(self, i: str) -> str:
        """The id a person would write; entries without a public id keep their graph id."""
        if self.dataset == "attack":
            return self.nodes[i]["properties"]["attack_id"]
        kind, _, rest = i.removeprefix("capec:").partition(":")
        if kind in ("attack-pattern", "category", "view") and rest.isdigit():
            return f"CAPEC-{rest}"
        return f"CWE-{i[4:]}" if i.startswith("cwe:") else i


# --------------------------------------------------------------------------- earlier banks
ID_RE = re.compile(r"\b(?:T\d{4}(?:\.\d{3})?|TA\d{4}|[GSMC]\d{4}|DET\d{4}|DC\d{4}|AN\d{4}|(?:CAPEC|CWE)-\d+)\b")
ENTITY_KEYS = {"entities", "seed_ids", "anchor", "anchor_storage", "other_anchor", "name", "intended", "reference", "anchors", "id_list"}
KEYED = {"readings", "labels", "readings_storage"}
TEXT_KEYS = {"question", "text", "qwen_question", "template_question_raw", "sub_question", "query"}


def is_sealed(path: Path) -> bool:
    return bool(re.search(r"card-2026-11-16-.*-heldout|EXP-2026-11-012|study-2026-12-29", str(path)))


def earlier_files(everything: bool) -> list[Path]:
    """The banks folder, and with ``everything`` also the older sets kept elsewhere."""
    names = subprocess.run(["git", "ls-files", "docs/evaluation", "utils/specialists"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    keep = []
    for n in names:
        path = Path(n)
        if not n.endswith(".json") or is_sealed(path) or "/answers/" in n or "/experiments/" in n:
            continue
        inside = n.startswith("docs/evaluation/banks/")
        old = re.search(r"(^|/)(bank|bank-\w+|authored[\w-]*|anchors|drawn_anchors|\w+_questions|questions)\.json$", n) or "/composition/authored" in n
        if inside or (everything and old):
            keep.append(ROOT / n)
    return keep


def earlier_names(files: list[Path]) -> tuple[collections.Counter, list[str]]:
    """Ids and names that earlier questions name, with counts, and the question texts (never shown)."""
    named: collections.Counter = collections.Counter()
    texts: list[str] = []

    def walk(value, key: str = "") -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                if key in KEYED:
                    named[k] += 1
                walk(v, k)
        elif isinstance(value, list):
            for v in value:
                walk(v, key)
        elif isinstance(value, str):
            if key in ENTITY_KEYS:
                named[value] += 1
            if key in TEXT_KEYS:
                texts.append(value)
                named.update(ID_RE.findall(value))

    for path in files:
        walk(json.loads(path.read_text()))
    return named, texts


def used_entries(g: Graph, everything: bool) -> collections.Counter:
    named, texts = earlier_names(earlier_files(everything))
    low = collections.Counter()
    for k, v in named.items():
        low[k.lower()] += v
    words = collections.Counter()
    blob = " \n ".join(texts).lower()
    used: collections.Counter = collections.Counter()
    for i in g.nodes:
        name = g.name(i).lower()
        if g.label(i) in ("ExecutionStep",):
            continue
        n = low[g.pub(i).lower()] + low[i.lower()]
        if name:
            n += low[name]
            if name not in words:
                words[name] = len(re.findall(rf"(?<!\w){re.escape(name)}(?!\w)", blob)) if name in blob else 0
            n += words[name]
        if n:
            used[i] = n
    return used


# --------------------------------------------------------------------------- shapes of a fact
TECH = ("Technique", "SubTechnique")
WORD = {
    "Technique": "technique", "SubTechnique": "sub-technique", "Group": "group", "Software": "software", "Campaign": "campaign",
    "Mitigation": "mitigation", "Tactic": "tactic", "DataComponent": "data component", "DetectionStrategy": "detection strategy",
    "Analytic": "analytic", "AttackPattern": "attack pattern", "Weakness": "weakness", "Category": "category", "View": "view",
    "TaxonomyEntry": "external taxonomy entry", "ExternalReference": "reference", "AlternateTerm": "alternate term", "Matrix": "matrix",
}
SHAPES: dict[str, tuple] = {}
IDS, NUMBER, VALUE = "ids", "number", "value"


def shape(name: str, group: str, *slots, kind: str = IDS, keep=None):
    """Register a fact shape: its group, the slots to draw, and the function (answer, means)."""

    def wrap(fn):
        SHAPES[name] = (group, slots, fn, kind, keep)
        return fn

    return wrap


def d(g: Graph, i: str) -> str:
    label = WORD[g.label(i)]
    pub = g.pub(i)
    if g.label(i) == "TaxonomyEntry":
        return f'{g.prop(i, "taxonomy_name")} entry "{g.name(i)}" ({g.prop(i, "entry_id")})'
    return f"{label} {pub}" if g.name(i) in ("", pub) else f'{label} "{g.name(i)}" ({pub})'


def walk(g: Graph, start, *steps) -> set[str]:
    """Follow links from a set. A step is (link, '>' or '<', labels or None)."""
    here = {start} if isinstance(start, str) else set(start)
    for kind, way, labels in steps:
        table = g.out if way == ">" else g.inn
        here = {t for s in here for t in table[kind].get(s, ()) if labels is None or g.label(t) in labels}
    return here


def has(g: Graph, xs, key: str, value: str) -> set[str]:
    out = set()
    for x in xs:
        v = g.prop(x, key)
        if v == value or (isinstance(v, list) and value in v):
            out.add(x)
    return out


def top(g: Graph, xs, score, best=max) -> set[str]:
    scores = {x: score(x) for x in xs}
    if not scores:
        return set()
    edge = best(scores.values())
    return {x for x, s in scores.items() if s == edge}


def slot_pool(g: Graph, slot) -> list:
    if isinstance(slot, list):
        return slot
    if slot == "Leaf":  # a sub-technique, or a technique without sub-techniques: no doubt about roll-up
        return g.by_label["SubTechnique"] + [t for t in g.by_label["Technique"] if not g.out["HAS_SUBTECHNIQUE"].get(t)]
    if slot == "Parent":
        return [t for t in g.by_label["Technique"] if g.out["HAS_SUBTECHNIQUE"].get(t)]
    if slot == "PlainGroup":  # no campaign attributed, so "what the group uses" has one reading
        return [x for x in g.by_label["Group"] if not g.inn["ATTRIBUTED_TO"].get(x)]
    if slot == "AttackEntry":
        return [x for x in g.by_label["TaxonomyEntry"] if g.prop(x, "taxonomy_name") == "ATTACK"]
    if slot == "OtherEntry":
        return [x for x in g.by_label["TaxonomyEntry"] if g.prop(x, "taxonomy_name") != "ATTACK"]
    return g.by_label[slot]


TS = ("USES", ">", TECH)
SW = ("USES", ">", ("Software",))
by_g, by_s, by_c = ("USES", "<", ("Group",)), ("USES", "<", ("Software",)), ("USES", "<", ("Campaign",))
MIT, MITBY = ("MITIGATES", ">", TECH), ("MITIGATES", "<", None)
SUBS, PARENT = ("HAS_SUBTECHNIQUE", ">", None), ("HAS_SUBTECHNIQUE", "<", None)
TAC, INTAC = ("HAS_TECHNIQUE", "<", None), ("HAS_TECHNIQUE", ">", TECH)
ATTR, CAMPS = ("ATTRIBUTED_TO", ">", None), ("ATTRIBUTED_TO", "<", None)
DET, DETS = ("DETECTS", "<", None), ("DETECTS", ">", TECH)
ANA, ANAOF = ("HAS_ANALYTIC", ">", None), ("HAS_ANALYTIC", "<", None)
MON, MONBY = ("MONITORS", ">", None), ("MONITORS", "<", None)
BOTH = "techniques and sub-techniques (each counted only where it is linked itself)"


def chain(name, group, slot, phrase, *steps, drop_self=False):
    """A shape that only follows links; ``phrase`` says what the answer set is."""

    @shape(name, group, slot)
    def fn(g, a):
        got = walk(g, a, *steps)
        return (got - {a} if drop_self else got), phrase.format(a=d(g, a))


# ATT&CK, one link
ONE_A = [
    ("a_group_sw", "PlainGroup", "All software that {a} is linked to as a user.", SW),
    ("a_sw_groups", "Software", "All groups linked as users of {a} (campaigns not counted).", by_g),
    ("a_group_tech", "PlainGroup", "All " + BOTH + " that {a} uses.", TS),
    ("a_sw_tech", "Software", "All " + BOTH + " that {a} uses.", TS),
    ("a_tech_groups", "Leaf", "All groups linked as users of {a} (campaigns not counted).", by_g),
    ("a_tech_sw", "Leaf", "All software linked as using {a}.", by_s),
    ("a_mit_tech", "Mitigation", "All " + BOTH + " that {a} mitigates.", MIT),
    ("a_tech_mit", "Leaf", "All mitigations linked to {a}.", MITBY),
    ("a_camp_sw", "Campaign", "All software used in {a}.", SW),
    ("a_camp_tech", "Campaign", "All " + BOTH + " used in {a}.", TS),
    ("a_tech_camps", "Leaf", "All campaigns linked as using {a}.", by_c),
    ("a_tech_subs", "Parent", "All sub-techniques of {a}.", SUBS),
    ("a_sub_parent", "SubTechnique", "The parent technique of {a}.", PARENT),
    ("a_tech_tactics", "Technique", "All tactics that {a} belongs to.", TAC),
    ("a_an_dc", "Analytic", "All data components whose log sources {a} draws on.", MON),
    ("a_dc_an", "DataComponent", "All analytics that draw on {a}.", MONBY),
    ("a_group_camps", "Group", "All campaigns attributed to {a}.", CAMPS),
    ("a_camp_group", "Campaign", "The group or groups that {a} is attributed to.", ATTR),
    ("a_sw_camps", "Software", "All campaigns linked as using {a}.", by_c),
    ("a_ds_tech", "DetectionStrategy", "The technique or sub-technique that {a} detects.", DETS),
    ("a_ds_an", "DetectionStrategy", "All analytics that belong to {a}.", ANA),
    ("a_tech_ds", "Leaf", "The detection strategy that detects {a}.", DET),
]
for n, s, p, *st in ONE_A:
    chain(n, "one_link", s, p, *st)

# ATT&CK, two or three links
CHAIN_A = [
    ("a_group_camp_sw", "Group", "All software used in at least one campaign attributed to {a}.", CAMPS, SW),
    ("a_group_camp_tech", "Group", "All " + BOTH + " used in at least one campaign attributed to {a}.", CAMPS, TS),
    ("a_camp_group_sw", "Campaign", "All software linked directly to the group or groups that {a} is attributed to.", ATTR, SW),
    ("a_sw_camp_group", "Software", "All groups to which at least one campaign using {a} is attributed.", by_c, ATTR),
    ("a_parent_sub_mit", "Parent", "All mitigations linked to at least one sub-technique of {a} (links to {a} itself not counted).", SUBS, MITBY),
    ("a_parent_sub_groups", "Parent", "All groups that use at least one sub-technique of {a} (use of {a} itself not counted).", SUBS, by_g),
    ("a_mit_tactics", "Mitigation", "All tactics that contain at least one technique or sub-technique mitigated by {a}.", MIT, TAC),
    ("a_an_tech", "Analytic", "The technique or sub-technique detected by the detection strategy that {a} belongs to.", ANAOF, DETS),
    ("a_tech_an", "Leaf", "All analytics of the detection strategy that detects {a}.", DET, ANA),
    ("a_tech_dc", "Leaf", "All data components drawn on by the analytics of the detection strategy that detects {a}.", DET, ANA, MON),
    ("a_dc_tech", "DataComponent", "All " + BOTH + " detected by a strategy with at least one analytic that draws on {a}.", MONBY, ANAOF, DETS),
    ("a_sw_mit", "Software", "All mitigations linked to at least one technique or sub-technique that {a} uses.", TS, MITBY),
    ("a_group_sw_tech", "PlainGroup", "All " + BOTH + " used by at least one software that {a} uses.", SW, TS),
    ("a_tech_sw_groups", "Leaf", "All groups that use at least one software linked as using {a}.", by_s, by_g),
    ("a_camp_sw_groups", "Campaign", "All groups linked as users of at least one software used in {a}.", SW, by_g),
    ("a_sw_tactics", "Software", "All tactics that contain at least one technique or sub-technique that {a} uses.", TS, TAC),
    ("a_sw_ds", "Software", "All detection strategies that detect a technique or sub-technique that {a} uses.", TS, DET),
]
for n, s, p, *st in CHAIN_A:
    chain(n, "chain", s, p, *st)
chain("a_siblings", "chain", "SubTechnique", "All other sub-techniques of the parent technique of {a} ({a} itself left out).", PARENT, SUBS, drop_self=True)
chain("a_sw_cousins", "chain", "Software", "All other software used by at least one group that uses {a} ({a} itself left out).", by_g, SW, drop_self=True)


# ATT&CK, a property and a link
def filtered(name, slot, step, key, values, phrase, group="property_link", first=()):
    @shape(name, group, slot, values)
    def fn(g, a, v):
        return has(g, walk(g, a, *first, step), key, v), phrase.format(a=d(g, a), v=v)


OSES = ["Linux", "macOS", "Network Devices", "ESXi", "Containers", "IaaS", "SaaS", "Office Suite", "Identity Provider", "PRE"]
FILTER_A = [
    ("a_group_sw_type", "PlainGroup", SW, "stix_type", ["tool", "malware"], "All software that {a} uses whose type is '{v}'."),
    ("a_group_sw_os", "PlainGroup", SW, "x_mitre_platforms", ["Linux", "macOS", "Network Devices"], "All software that {a} uses whose platform list includes {v}."),
    ("a_group_tech_os", "PlainGroup", TS, "x_mitre_platforms", OSES, "All " + BOTH + " that {a} uses whose platform list includes {v}."),
    ("a_mit_tech_os", "Mitigation", MIT, "x_mitre_platforms", OSES, "All " + BOTH + " that {a} mitigates whose platform list includes {v}."),
    ("a_tech_sw_os", "Leaf", by_s, "x_mitre_platforms", ["Linux", "macOS", "Network Devices"], "All software linked as using {a} whose platform list includes {v}."),
    ("a_parent_sub_os", "Parent", SUBS, "x_mitre_platforms", OSES, "All sub-techniques of {a} whose platform list includes {v}."),
    ("a_sw_tech_os", "Software", TS, "x_mitre_platforms", OSES, "All " + BOTH + " that {a} uses whose platform list includes {v}."),
    ("a_tech_sw_type", "Leaf", by_s, "stix_type", ["tool"], "All software of type '{v}' linked as using {a}."),
    ("a_tactic_os", "Tactic", ("HAS_TECHNIQUE", ">", ("Technique",)), "x_mitre_platforms", OSES, "All techniques (sub-techniques not counted) under {a} whose platform list includes {v}."),
]
for n, s, st, k, vals, p in FILTER_A:
    filtered(n, s, st, k, vals, p)


def year(g, i, key):
    return int(g.prop(i, key)[:4])


@shape("a_tech_camps_since", "property_link", "Leaf", [2020, 2021, 2022, 2023, 2024])
def _(g, a, y):
    return {c for c in walk(g, a, by_c) if year(g, c, "first_seen") >= y}, f"All campaigns using {d(g, a)} whose first-seen date is in {y} or later."


@shape("a_sw_camps_before", "property_link", "Software", [2018, 2019, 2020, 2021, 2022])
def _(g, a, y):
    return {c for c in walk(g, a, by_c) if year(g, c, "last_seen") < y}, f"All campaigns using {d(g, a)} whose last-seen date is before 1 January {y}."


@shape("a_mit_impact", "property_link", "Mitigation", ["Availability", "Integrity"])
def _(g, a, v):
    return has(g, walk(g, a, MIT), "x_mitre_impact_type", v), f"All {BOTH} that {d(g, a)} mitigates whose impact type is {v}."


# ATT&CK, in both lists, or in one only
def pair(name, slot, step, both, one, slot_b=None):
    @shape(name + "_both", "two_lists", slot, slot_b or slot)
    def fn(g, a, b):
        return walk(g, a, step) & walk(g, b, step), both.format(a=d(g, a), b=d(g, b))

    @shape(name + "_only", "two_lists", slot, slot_b or slot)
    def fn2(g, a, b):
        x, y = walk(g, a, step), walk(g, b, step)
        return (x - y if x & y else set()), one.format(a=d(g, a), b=d(g, b))


pair("a_groups_sw", "PlainGroup", SW, "All software used by both {a} and {b}.", "All software that {a} uses and {b} does not.")
pair("a_groups_tech", "PlainGroup", TS, "All " + BOTH + " used by both {a} and {b}.", "All " + BOTH + " that {a} uses and {b} does not.")
pair("a_sws_tech", "Software", TS, "All " + BOTH + " used by both {a} and {b}.", "All " + BOTH + " that {a} uses and {b} does not.")
pair("a_sws_groups", "Software", by_g, "All groups that use both {a} and {b}.", "All groups that use {a} and do not use {b}.")
pair("a_techs_groups", "Leaf", by_g, "All groups that use both {a} and {b}.", "All groups that use {a} and do not use {b}.")
pair("a_techs_mit", "Leaf", MITBY, "All mitigations linked to both {a} and {b}.", "All mitigations linked to {a} and not to {b}.")
pair("a_techs_sw", "Leaf", by_s, "All software that uses both {a} and {b}.", "All software that uses {a} and does not use {b}.")
pair("a_camps_tech", "Campaign", TS, "All " + BOTH + " used in both {a} and {b}.", "All " + BOTH + " used in {a} and not in {b}.")


# ATT&CK, how many, most, fewest
def counted(name, slot, phrase, *steps):
    @shape(name, "count", slot, kind=NUMBER)
    def fn(g, a):
        return len(walk(g, a, *steps)), phrase.format(a=d(g, a))


counted("a_n_group_tech", "PlainGroup", "The number of distinct " + BOTH + " that {a} uses.", TS)
counted("a_n_sw_groups", "Software", "The number of groups linked as users of {a} (campaigns not counted).", by_g)
counted("a_n_sw_tech", "Software", "The number of distinct " + BOTH + " that {a} uses.", TS)
counted("a_n_tech_sw", "Leaf", "The number of software entries linked as using {a}.", by_s)
counted("a_n_mit_tech", "Mitigation", "The number of distinct " + BOTH + " that {a} mitigates.", MIT)
counted("a_n_dc_an", "DataComponent", "The number of analytics that draw on {a}.", MONBY)


def extreme(name, slot, pool, score, phrase, best=max):
    """Which member of a list has the most or fewest of something. Only draws with one winner."""

    @shape(name, "count", *([slot] if slot else []), keep=lambda g, p, ans: len(ans) == 1)
    def fn(g, *a):
        xs = pool(g, *a)
        return (top(g, xs, lambda x: len(walk(g, x, *score)), best) if len(xs) > 2 else set()), phrase.format(a=d(g, a[0]) if a else "")


extreme("a_max_group_sw", None, lambda g: g.by_label["Group"], (SW,), "The one group with the most directly linked software.")
extreme("a_max_sub_groups", "Parent", lambda g, a: walk(g, a, SUBS), (by_g,), "The one sub-technique of {a} used by the most groups.")
extreme("a_max_group_tool", "PlainGroup", lambda g, a: walk(g, a, SW), (by_g,), "The one software used by {a} that is used by the most groups in all.")
extreme("a_min_sw_tech", "PlainGroup", lambda g, a: walk(g, a, SW), (TS,), "The one software used by {a} that uses the fewest techniques and sub-techniques (counted together).", min)
extreme("a_max_sw_group_tech", "Software", lambda g, a: walk(g, a, by_g), (TS,), "Of the groups that use {a}, the one that uses the most techniques and sub-techniques (counted together).")
extreme("a_max_parent_sub", None, lambda g: g.by_label["Technique"], (SUBS,), "The one technique with the most sub-techniques.")
extreme("a_max_camp_tech", None, lambda g: g.by_label["Campaign"], (TS,), "The one campaign with the most techniques and sub-techniques (counted together).")


@shape("a_n_unmitigated", "count", kind=NUMBER)
def _(g):
    return sum(not g.inn["MITIGATES"].get(t) for t in g.by_label["SubTechnique"]), "The number of sub-techniques with no mitigation linked to them."


@shape("a_n_unattributed", "count", kind=NUMBER)
def _(g):
    return sum(not g.out["ATTRIBUTED_TO"].get(t) for t in g.by_label["Campaign"]), "The number of campaigns that are not attributed to any group."


# ATT&CK, a property of one entry
def prop_shape(name, slot, key, phrase, clean=lambda g, i, v: v):
    @shape(name, "property", slot, kind=VALUE)
    def fn(g, a):
        v = g.prop(a, key)
        return (clean(g, a, v) if v not in (None, "", []) else None), phrase.format(a=d(g, a))


def others(g, i, v):
    rest = sorted(x for x in v if x.lower() != g.name(i).lower())
    return rest or None


def day(g, i, v):
    return v[:10]


prop_shape("a_p_group_alias", "Group", "aliases", "All other names listed for {a}, without the main name.", others)
prop_shape("a_p_sw_alias", "Software", "x_mitre_aliases", "All other names listed for {a}, without the main name.", others)
prop_shape("a_p_sw_os", "Software", "x_mitre_platforms", "The platform list of {a}.", lambda g, i, v: sorted(v))
prop_shape("a_p_tech_os", "Leaf", "x_mitre_platforms", "The platform list of {a}.", lambda g, i, v: sorted(v))
prop_shape("a_p_camp_first", "Campaign", "first_seen", "The first-seen date of {a} (year and month are enough).", day)
prop_shape("a_p_camp_last", "Campaign", "last_seen", "The last-seen date of {a} (year and month are enough).", day)
prop_shape("a_p_tech_credit", "Leaf", "x_mitre_contributors", "The contributors credited on {a}.", lambda g, i, v: sorted(v))
prop_shape("a_p_version", "Group", "x_mitre_version", "The version number of the entry for {a}.")
prop_shape("a_p_created", "Software", "created", "The date on which the entry for {a} was created.", day)
prop_shape("a_p_impact", "Leaf", "x_mitre_impact_type", "The impact type of {a}.", lambda g, i, v: sorted(v))


# CAPEC
AP = ("AttackPattern",)
WK, WKBY = ("EXPLOITS_WEAKNESS", ">", None), ("EXPLOITS_WEAKNESS", "<", None)
UP, DOWN = ("ChildOf", ">", None), ("ChildOf", "<", None)
CAT, MEMBERS = ("MEMBER_OF", ">", None), ("MEMBER_OF", "<", None)
REF, REFBY = ("HAS_REFERENCE", ">", None), ("HAS_REFERENCE", "<", None)
MAP, MAPBY = ("MAPS_TO", ">", None), ("MAPS_TO", "<", None)
OWN = "(each as its own entry)"


def to_attack(g, xs):
    return {x for x in xs if g.prop(x, "taxonomy_name") == "ATTACK"}


ONE_C = [
    ("c_ap_cwe", "AttackPattern", "All weaknesses linked to {a} itself.", WK),
    ("c_cwe_ap", "Weakness", "All attack patterns linked to {a}.", WKBY),
    ("c_ap_kids", "AttackPattern", "All attack patterns whose direct parent is {a}.", DOWN),
    ("c_ap_up", "AttackPattern", "The direct parent or parents of {a}.", UP),
    ("c_att_ap", "AttackEntry", "All attack patterns mapped to {a}.", MAPBY),
    ("c_oth_ap", "OtherEntry", "All attack patterns mapped to {a}.", MAPBY),
    ("c_cat_ap", "Category", "All attack patterns that are direct members of {a}.", MEMBERS),
    ("c_ap_mit", "AttackPattern", "All mitigations listed for {a} " + OWN + ".", ("HAS_MITIGATION", ">", None)),
    ("c_ap_pre", "AttackPattern", "All prerequisites listed for {a} " + OWN + ".", ("HAS_PREREQUISITE", ">", None)),
    ("c_ap_skill", "AttackPattern", "All skill requirements listed for {a} " + OWN + ".", ("REQUIRES_SKILL", ">", None)),
    ("c_ap_ind", "AttackPattern", "All indicators listed for {a} " + OWN + ".", ("HAS_INDICATOR", ">", None)),
    ("c_ap_ex", "AttackPattern", "All example instances listed for {a} " + OWN + ".", ("HAS_EXAMPLE", ">", None)),
    ("c_ap_steps", "AttackPattern", "All steps of the execution flow of {a} " + OWN + ".", ("HAS_EXECUTION_STEP", ">", None)),
    ("c_ap_ref", "AttackPattern", "All references cited by {a}.", REF),
    ("c_ref_ap", "ExternalReference", "All attack patterns that cite {a}.", REFBY),
    ("c_term_ap", "AlternateTerm", "The attack pattern that {a} is another name for.", ("HAS_ALTERNATE_TERM", "<", None)),
    ("c_view_in", "View", "All entries (categories or attack patterns) that are direct members of {a}.", ("IN_VIEW", "<", None)),
]
for n, s, p, *st in ONE_C:
    chain(n, "one_link", s, p, *st)


@shape("c_ap_att", "one_link", "AttackPattern")
def _(g, a):
    return to_attack(g, walk(g, a, MAP)), f"All ATT&CK techniques that {d(g, a)} is mapped to."


def one_way(g, p, ans):
    """The other link that says the same thing backwards must add nothing."""
    return not g.inn["CanFollow"].get(p[0]) and not g.out["CanFollow"].get(p[0])


@shape("c_ap_next", "one_link", "AttackPattern", keep=one_way)
def _(g, a):
    return walk(g, a, ("CanPrecede", ">", None)), f"All attack patterns that {d(g, a)} can come before."


@shape("c_ap_prev", "one_link", "AttackPattern", keep=one_way)
def _(g, a):
    return walk(g, a, ("CanPrecede", "<", None)), f"All attack patterns that can come before {d(g, a)}."


CHAIN_C = [
    ("c_kids_cwe", "AttackPattern", "All weaknesses linked to at least one direct child of {a}.", DOWN, WK),
    ("c_grandkids", "AttackPattern", "All attack patterns exactly two levels below {a} (children of its direct children).", DOWN, DOWN),
    ("c_up_cwe", "AttackPattern", "All weaknesses linked to the direct parent or parents of {a}.", UP, WK),
    ("c_att_cwe", "AttackEntry", "All weaknesses linked to at least one attack pattern mapped to {a}.", MAPBY, WK),
    ("c_ref_cwe", "ExternalReference", "All weaknesses linked to at least one attack pattern that cites {a}.", REFBY, WK),
    ("c_cwe_up", "Weakness", "All attack patterns that are the direct parent of at least one attack pattern linked to {a}.", WKBY, UP),
    ("c_cat_kids", "Category", "All attack patterns that are direct children of at least one direct member of {a}.", MEMBERS, DOWN),
    ("c_cat_cwe", "Category", "All weaknesses linked to at least one direct member of {a}.", MEMBERS, WK),
    ("c_oth_cwe", "OtherEntry", "All weaknesses linked to at least one attack pattern mapped to {a}.", MAPBY, WK),
    ("c_kids_mit", "AttackPattern", "All mitigations listed for at least one direct child of {a} " + OWN + ".", DOWN, ("HAS_MITIGATION", ">", None)),
    ("c_up_up_kids", "AttackPattern", "All direct children of the grandparent or grandparents of {a} (the parent's parent), its own parent included.", UP, UP, DOWN),
]
for n, s, p, *st in CHAIN_C:
    chain(n, "chain", s, p, *st)
chain("c_siblings", "chain", "AttackPattern", "All other direct children of the direct parent or parents of {a} ({a} itself left out).", UP, DOWN, drop_self=True)
chain("c_cwe_cousins", "chain", "AttackPattern", "All other attack patterns linked to at least one weakness that {a} is linked to ({a} itself left out).", WK, WKBY, drop_self=True)


@shape("c_cwe_att", "chain", "Weakness")
def _(g, a):
    return to_attack(g, walk(g, a, WKBY, MAP)), f"All ATT&CK techniques mapped to at least one attack pattern linked to {d(g, a)}."


@shape("c_kids_att", "chain", "AttackPattern")
def _(g, a):
    return to_attack(g, walk(g, a, DOWN, MAP)), f"All ATT&CK techniques mapped to at least one direct child of {d(g, a)}."


@shape("c_next_cwe", "chain", "AttackPattern", keep=one_way)
def _(g, a):
    return walk(g, a, ("CanPrecede", ">", None), WK), f"All weaknesses linked to at least one attack pattern that {d(g, a)} can come before."


LEVELS = ["Very High", "High", "Medium", "Low"]
FILTER_C = [
    ("c_kids_sev", "AttackPattern", DOWN, "Typical_Severity", LEVELS, "All direct children of {a} whose typical severity is exactly {v}."),
    ("c_cwe_sev", "Weakness", WKBY, "Typical_Severity", LEVELS, "All attack patterns linked to {a} whose typical severity is exactly {v}."),
    ("c_cwe_like", "Weakness", WKBY, "Likelihood_Of_Attack", LEVELS[1:], "All attack patterns linked to {a} whose likelihood of attack is exactly {v}."),
    ("c_cwe_abs", "Weakness", WKBY, "Abstraction", ["Meta", "Standard", "Detailed"], "All attack patterns linked to {a} whose abstraction level is {v}."),
    ("c_cat_sev", "Category", MEMBERS, "Typical_Severity", LEVELS, "All direct members of {a} whose typical severity is exactly {v}."),
    ("c_ap_conseq", "AttackPattern", ("HAS_CONSEQUENCE", ">", None), "scopes", ["Availability", "Integrity", "Access Control"], "All consequences listed for {a} whose scope includes {v} " + OWN + "."),
    ("c_ap_skill_lv", "AttackPattern", ("REQUIRES_SKILL", ">", None), "level", ["High", "Medium", "Low"], "All skill requirements listed for {a} whose level is {v} " + OWN + "."),
    ("c_ap_phase", "AttackPattern", ("HAS_EXECUTION_STEP", ">", None), "phase", ["Explore", "Experiment", "Exploit"], "All steps of the execution flow of {a} that belong to the {v} phase " + OWN + "."),
    ("c_kids_like", "AttackPattern", DOWN, "Likelihood_Of_Attack", LEVELS[1:], "All direct children of {a} whose likelihood of attack is exactly {v}."),
]
for n, s, st, k, vals, p in FILTER_C:
    filtered(n, s, st, k, vals, p)

pair("c_aps_cwe", "AttackPattern", WK, "All weaknesses linked to both {a} and {b}.", "All weaknesses linked to {a} and not to {b}.")
pair("c_cwes_ap", "Weakness", WKBY, "All attack patterns linked to both {a} and {b}.", "All attack patterns linked to {a} and not to {b}.")
pair("c_aps_ref", "AttackPattern", REF, "All references cited by both {a} and {b}.", "All references cited by {a} and not by {b}.")


@shape("c_cat_cwe_both", "two_lists", "Category", "Weakness")
def _(g, a, b):
    return walk(g, a, MEMBERS) & walk(g, b, WKBY), f"All direct members of {d(g, a)} that are linked to {d(g, b)}."


@shape("c_kids_cwe_only", "two_lists", "AttackPattern", "Weakness")
def _(g, a, b):
    x, y = walk(g, a, DOWN), walk(g, b, WKBY)
    return (x - y if x & y else set()), f"All direct children of {d(g, a)} that are not linked to {d(g, b)}."


counted("c_n_cwe_ap", "Weakness", "The number of attack patterns linked to {a}.", WKBY)
counted("c_n_kids", "AttackPattern", "The number of direct children of {a}.", DOWN)
counted("c_n_steps", "AttackPattern", "The number of steps in the execution flow of {a}, over all phases.", ("HAS_EXECUTION_STEP", ">", None))
counted("c_n_pre", "AttackPattern", "The number of prerequisites listed for {a}.", ("HAS_PREREQUISITE", ">", None))
extreme("c_max_kid_cwe", "AttackPattern", lambda g, a: walk(g, a, DOWN), (WK,), "The one direct child of {a} linked to the most weaknesses.")
extreme("c_max_cwe_common", "AttackPattern", lambda g, a: walk(g, a, WK), (WKBY,), "Of the weaknesses linked to {a}, the one linked to the most attack patterns in all.")
extreme("c_min_cwe_common", "AttackPattern", lambda g, a: walk(g, a, WK), (WKBY,), "Of the weaknesses linked to {a}, the one linked to the fewest attack patterns in all.", min)
extreme("c_max_cwe_ap", None, lambda g: g.by_label["Weakness"], (WKBY,), "The one weakness linked to the most attack patterns.")


@shape("c_n_meta_high", "count", kind=NUMBER)
def _(g):
    return len(has(g, has(g, g.by_label["AttackPattern"], "Abstraction", "Meta"), "Typical_Severity", "High")), "The number of attack patterns of abstraction level Meta whose typical severity is exactly High."


@shape("c_n_noparent_cwe", "count", kind=NUMBER)
def _(g):
    return sum(not g.out["EXPLOITS_WEAKNESS"].get(x) for x in g.by_label["AttackPattern"]), "The number of attack patterns with no weakness linked to them."


prop_shape("c_p_sev", "AttackPattern", "Typical_Severity", "The typical severity of {a}.")
prop_shape("c_p_like", "AttackPattern", "Likelihood_Of_Attack", "The likelihood of attack of {a}.")
prop_shape("c_p_abs", "AttackPattern", "Abstraction", "The abstraction level of {a} (Meta, Standard or Detailed).")
prop_shape("c_p_ref_year", "ExternalReference", "publication_year", "The publication year recorded for {a}.")
prop_shape("c_p_ref_author", "ExternalReference", "author", "The author or authors recorded for {a}.")
prop_shape("c_p_status", "AttackPattern", "Status", "The editorial status of {a}.")


# --------------------------------------------------------------------------- what the texts say beyond the links
PAGE_RE = re.compile(r"attack\.mitre\.org/(?:software|groups|campaigns|techniques|mitigations)/([A-Z]+\d{4}(?:/\d{3})?)")
SHY = {"at", "net", "page", "reg", "route", "ping", "arp", "cmd", "ftp", "tor", "rdp", "nets", "play", "royal", "expand"}  # everyday words: matched only as code or with .exe


def with_texts(g: Graph) -> tuple[Graph, dict]:
    """A copy of the graph with a link added wherever a description names an entry that is not linked.

    It is only used to find questions whose answer would change if a reader counted those mentions too;
    no known answer is computed from it. Also returns the text behind each added link.
    """
    import copy

    more = copy.copy(g)
    more.out = collections.defaultdict(lambda: collections.defaultdict(set), {k: collections.defaultdict(set, {a: set(b) for a, b in v.items()}) for k, v in g.out.items()})
    more.inn = collections.defaultdict(lambda: collections.defaultdict(set), {k: collections.defaultdict(set, {a: set(b) for a, b in v.items()}) for k, v in g.inn.items()})
    why: dict[tuple, str] = {}

    def add(s: str, kind: str, t: str, text: str, at: int) -> None:
        if s != t and t not in g.out[kind].get(s, ()):
            more.out[kind][s].add(t)
            more.inn[kind][t].add(s)
            why.setdefault((s, kind, t), re.sub(r"\s+", " ", text[max(0, at - 160) : at + 120]))

    if g.dataset == "capec":
        for i in g.by_label["AttackPattern"]:
            own = [i, *(x for k in g.out if k.startswith(("HAS_", "REQUIRES_")) and k != "HAS_REFERENCE" for x in g.out[k].get(i, ()))]
            text = " ".join(json.dumps(g.nodes[x]["properties"], ensure_ascii=False) for x in own)
            for m in re.finditer(r"CWE[- ](\d+)", text):
                if f"cwe:{m[1]}" in g.nodes:
                    add(i, "EXPLOITS_WEAKNESS", f"cwe:{m[1]}", text, m.start())
            for m in re.finditer(r"CAPEC[- ](\d+)", text):
                if f"capec:attack-pattern:{m[1]}" in g.nodes:
                    add(i, "ChildOf", f"capec:attack-pattern:{m[1]}", text, m.start())
            for m in re.finditer(r"\bT(\d{4}(?:\.\d{3})?)\b", text):
                if f"capec:taxonomy:ATTACK:{m[1]}" in g.nodes:
                    add(i, "MAPS_TO", f"capec:taxonomy:ATTACK:{m[1]}", text, m.start())
        return more, why

    names: dict[str, set[str]] = collections.defaultdict(set)
    for label, key in (("Software", "x_mitre_aliases"), ("Group", "aliases"), ("Campaign", "aliases")):
        for i in g.by_label[label]:
            for n in {g.name(i), *(g.prop(i, key) or [])}:
                if len(n) > 2 or label == "Software":
                    names[n.lower()].add(i)
    pattern = re.compile(r"(?<![\w-])(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![\w-])", re.I)

    def named(text: str):
        for m in PAGE_RE.finditer(text):
            if m[1].replace("/", ".") in g.by_pub:
                yield g.by_pub[m[1].replace("/", ".")], m.start()
        for m in pattern.finditer(re.sub(r"\(Citation:[^)]*\)|\(https?:[^)]*\)", lambda c: " " * len(c[0]), text)):
            if m[1].lower() in SHY and not re.match(r"\.exe|</code>|`", text[m.end() :]):
                continue
            for i in names[m[1].lower()]:
                yield i, m.start()

    def note(s: str, text: str) -> None:
        a = g.label(s)
        for t, at in named(text or ""):
            b = g.label(t)
            if a in ("Group", "Campaign") and b in ("Software", *TECH):
                add(s, "USES", t, text, at)
            elif a == "Software" and b in TECH:
                add(s, "USES", t, text, at)
            elif a == "Software" and b in ("Group", "Campaign"):
                add(t, "USES", s, text, at)
            elif {a, b} == {"Campaign", "Group"}:
                add(*((s, "ATTRIBUTED_TO", t) if a == "Campaign" else (t, "ATTRIBUTED_TO", s)), text, at)
            elif a == "Mitigation" and b in TECH:
                add(s, "MITIGATES", t, text, at)

    for i in g.nodes:
        if g.label(i) in ("Software", "Group", "Campaign", "Mitigation"):
            note(i, g.prop(i, "description"))
    for line in g.files[1].open():
        rel = json.loads(line)
        if rel["type"] in ("USES", "ATTRIBUTED_TO", "MITIGATES"):
            note(rel["source_id"], rel["properties"].get("description"))
    return more, why


def text_changes(more: Graph, g: Graph, name: str, params: list) -> bool:
    """Whether the answer would be another one if the mentions in the texts counted as links."""
    fn = SHAPES[name][2]
    return fn(g, *params)[0] != fn(more, *params)[0]


# --------------------------------------------------------------------------- the seeded draw
GROUPS = ["one_link", "chain", "property_link", "two_lists", "count", "property", "empty", "not_in_graph"]
QUOTA = {
    "attack": dict(zip(GROUPS, (35, 30, 20, 15, 15, 10, 13, 12), strict=True)),
    "capec": dict(zip(GROUPS, (25, 20, 12, 10, 10, 6, 9, 8), strict=True)),
}
# shape, how many, and optionally the least and greatest answer size (default 1 to 30)
PLAN = {
    "attack": """a_group_sw 3|a_sw_groups 2|a_group_tech 2|a_sw_tech 2|a_tech_groups 3|a_tech_sw 2|a_tech_sw 1 101 400|a_mit_tech 1|a_mit_tech 1 101 400
        a_tech_mit 2 2 30|a_camp_sw 1 2 30|a_camp_tech 1|a_tech_camps 1 2 30|a_tech_subs 2|a_sub_parent 1|a_tech_tactics 1 2 9|a_an_dc 2 2 30|a_dc_an 1|a_dc_an 1 101 900
        a_group_camps 1|a_camp_group 1|a_sw_camps 1 2 30|a_ds_tech 1|a_ds_an 1 2 30
        a_group_camp_sw 1|a_group_camp_tech 1|a_camp_group_sw 2 1 50|a_sw_camp_group 1|a_parent_sub_mit 2 2 30|a_parent_sub_groups 2|a_mit_tactics 1|a_an_tech 2|a_tech_an 2 2 30
        a_tech_dc 2 2 30|a_dc_tech 1|a_dc_tech 1 101 500|a_sw_mit 2|a_group_sw_tech 1 1 60|a_group_sw_tech 1 101 210|a_tech_sw_groups 1|a_camp_sw_groups 1|a_sw_tactics 2|a_siblings 2 2 30|a_sw_cousins 2
        a_group_sw_type 3|a_group_sw_os 2|a_group_tech_os 2|a_mit_tech_os 2|a_tech_sw_os 2|a_parent_sub_os 2|a_sw_tech_os 2|a_tech_sw_type 1|a_tactic_os 1|a_tech_camps_since 1|a_sw_camps_before 1|a_mit_impact 1
        a_groups_sw_both 1|a_groups_sw_only 1|a_groups_tech_both 2|a_groups_tech_only 1|a_sws_tech_both 1|a_sws_tech_only 1|a_sws_groups_both 1|a_sws_groups_only 1
        a_techs_groups_both 1|a_techs_groups_only 1|a_techs_mit_both 1|a_techs_mit_only 1|a_techs_sw_both 1|a_camps_tech_both 1
        a_n_group_tech 1 3 60|a_n_sw_groups 2 2 60|a_n_sw_tech 1 3 60|a_n_tech_sw 1 3 60|a_n_tech_sw 1 101 400|a_n_mit_tech 1 3 60|a_max_group_sw 1|a_max_sub_groups 1|a_max_group_tool 1
        a_min_sw_tech 1|a_max_sw_group_tech 1|a_max_camp_tech 1|a_n_unmitigated 1 1 475|a_n_unattributed 1 1 56
        a_p_group_alias 1|a_p_sw_alias 1|a_p_sw_os 1|a_p_tech_os 1|a_p_camp_first 1|a_p_camp_last 1|a_p_tech_credit 1|a_p_version 1|a_p_created 1|a_p_impact 1
        a_sw_groups 1 0 0|a_group_camps 1 0 0|a_tech_mit 2 0 0|a_camp_group 1 0 0|a_group_sw 1 0 0|a_tech_camps 1 0 0|a_dc_an 1 0 0|a_camp_sw 1 0 0|a_tech_sw 1 0 0
        a_parent_sub_os 1 0 0|a_groups_sw_both 1 0 0|a_group_sw_type 1 0 0""",
    "capec": """c_ap_cwe 2|c_cwe_ap 3|c_ap_kids 2|c_ap_up 1|c_att_ap 2|c_oth_ap 1|c_cat_ap 2 1 60|c_ap_mit 1|c_ap_pre 1|c_ap_skill 1|c_ap_ind 1|c_ap_steps 1|c_ap_ref 1|c_ref_ap 2 2 30|c_term_ap 1
        c_view_in 1 1 60|c_ap_att 1|c_ap_next 1
        c_kids_cwe 2|c_grandkids 2|c_up_cwe 1|c_att_cwe 2|c_ref_cwe 1|c_cwe_up 2|c_cat_kids 1|c_cat_kids 1 101 200|c_cat_cwe 1 1 95|c_oth_cwe 1|c_siblings 2 2 30|c_cwe_cousins 1 101 200|c_cwe_att 1|c_kids_att 1|c_next_cwe 1
        c_kids_sev 2|c_cwe_sev 2|c_cwe_like 1|c_cwe_abs 1|c_cat_sev 1|c_ap_conseq 2|c_ap_skill_lv 1|c_ap_phase 1|c_kids_like 1
        c_aps_cwe_both 1|c_aps_cwe_only 2|c_cwes_ap_both 2|c_cwes_ap_only 1|c_aps_ref_both 1|c_cat_cwe_both 2|c_kids_cwe_only 1
        c_n_cwe_ap 2 3 60|c_n_kids 1 3 60|c_n_steps 1 3 60|c_n_pre 1 3 60|c_max_kid_cwe 1|c_max_cwe_common 1|c_min_cwe_common 1|c_max_cwe_ap 1|c_n_meta_high 1 1 99
        c_p_sev 1|c_p_like 1|c_p_abs 1|c_p_ref_year 1|c_p_ref_author 1|c_p_status 1
        c_ap_kids 1 0 0|c_ap_att 1 0 0|c_ap_mit 1 0 0|c_ap_ind 1 0 0|c_ap_ref 1 0 0|c_cwes_ap_both 1 0 0|c_kids_sev 1 0 0|c_ap_up 1 0 0|c_ap_skill 1 0 0""",
}
# what the graph does not hold: (kind of the named entry, what is asked for)
OUTSIDE = {
    "attack": [
        ("Group", "how many people belong to it"),
        ("Software", "the cryptographic hashes of its samples"),
        ("Software", "what a licence or copy costs"),
        ("SubTechnique", "a numeric severity score"),
        ("Mitigation", "what it costs to put in place"),
        ("Campaign", "the total money lost by the victims"),
        ("Analytic", "its measured false-positive rate"),
        ("Technique", "the matching D3FEND countermeasures"),
    ],
    "capec": [
        ("AttackPattern", "the threat groups known to have used it"),
        ("AttackPattern", "a CVSS base score"),
        ("Weakness", "the programming languages it affects"),
        ("Weakness", "its official title"),
        ("AttackPattern", "the commercial products that detect it"),
        ("AttackPattern", "the average cost of an incident"),
    ],
}
# entries that exist elsewhere, or nowhere, and are not in the loaded graph
ABSENT = {
    "attack": [
        ("T1430", "Location Tracking", "a technique of ATT&CK for Mobile; the graph holds Enterprise only", "the groups that use it"),
        ("T0831", "Manipulation of Control", "a technique of ATT&CK for ICS; the graph holds Enterprise only", "its mitigations"),
        ("", "Copper Lantern", "an invented group name; no entry, alias or text has it", "the software it uses"),
        ("", "VelvetSpindle", "an invented malware name; no entry, alias or text has it", "the techniques it uses"),
    ],
    "capec": [
        ("CAPEC-941", "", "a number that no CAPEC 3.9 entry has", "its mitigations"),
        ("CWE-1427", "", "a real weakness that no CAPEC 3.9 entry refers to", "the attack patterns linked to it"),
    ],
}
# question number -> how many further draws were passed over because their texts give an answer
REDRAWN = {"attack": {131: 6}, "capec": {49: 0, 96: 1}}
ID_ONLY = {"Analytic", "DetectionStrategy", "Weakness"}
NAME_ONLY = {"ExternalReference", "AlternateTerm"}


def size_of(answer, kind: str) -> int:
    return 0 if answer is None else answer if kind == NUMBER else len(answer) if kind == IDS else 1


def plan_of(dataset: str) -> list[tuple]:
    rows = []
    for part in re.split(r"[|\n]", PLAN[dataset]):
        if part.strip():
            name, n, *size = part.split()
            rows.append((name, int(n), *(map(int, size) if size else (1, 30))))
    return rows


def bad_name(g: Graph) -> set[str]:
    """Entries whose name is also another entry's other name, or has no usable name."""
    alias = collections.Counter()
    for i, n in g.nodes.items():
        for key in ("aliases", "x_mitre_aliases"):
            alias.update({a.lower() for a in n["properties"].get(key) or [] if a.lower() != g.name(i).lower()})
    titles = collections.Counter(g.name(i).lower() for i in g.by_label["ExternalReference"])
    bad = {i for i in g.nodes if alias[g.name(i).lower()]}
    terms = collections.Counter(g.name(i).lower() for i in g.by_label["AlternateTerm"])
    bad |= {i for i in g.by_label["AlternateTerm"] if terms[g.name(i).lower()] > 1}
    return bad | {i for i in g.by_label["ExternalReference"] if len(g.name(i)) < 12 or titles[g.name(i).lower()] > 1}


#: Shapes that ask for "the groups using X". A group can also be tied to X only through a campaign
#: attributed to it, which gives the question a second reading; those entries are not drawn.
DIRECT_GROUPS = {
    "a_sw_groups", "a_tech_groups", "a_n_sw_groups", "a_sws_groups_both", "a_sws_groups_only", "a_techs_groups_both", "a_techs_groups_only",
    "a_sw_cousins", "a_max_sw_group_tech", "a_parent_sub_groups",
}


def one_reading(g: Graph, name: str, params: list) -> bool:
    if name not in DIRECT_GROUPS:
        return True
    first = [SUBS] if name == "a_parent_sub_groups" else []
    return all(walk(g, p, *first, by_c, ATTR) <= walk(g, p, *first, by_g) for p in params)


def draw(g: Graph) -> list[dict]:
    rng = random.Random(f"{SEED}-{g.dataset}")
    strict, banks = used_entries(g, True), used_entries(g, False)
    bad = bad_name(g)
    taken: collections.Counter = collections.Counter()
    seen: set[tuple] = set()

    def tier(i: str) -> int:
        return 2 if i in banks else 1 if i in strict else 0

    def pick(slot, level: int):
        pool = slot_pool(g, slot)
        if isinstance(slot, list):
            return rng.choice(pool)
        cap = 2 if len(g.by_label[g.label(pool[0])]) < 60 else 1
        pool = [i for i in pool if i not in bad and taken[i] < cap and tier(i) <= level]
        return rng.choice(pool) if pool else None

    def one(name: str, lo: int, hi: int, group: str) -> dict:
        _, slots, fn, kind, keep = SHAPES[name]
        edges = [b for b in ((0, 0), (1, 1), (2, 5), (6, 12), (13, 30), (31, 60), (61, 100), (101, 999)) if b[1] >= lo and b[0] <= hi]
        rng.shuffle(edges)
        for level in (0, 1, 2):
            for low, high in edges:
                for _ in range(4000 if len(slots) > 1 else 1500):
                    params = [pick(s, level) for s in slots]
                    if None in params or (len(params) == 2 and params[0] == params[1]):
                        continue
                    answer, means = fn(g, *params)
                    size = size_of(answer, kind)
                    if not (max(lo, low) <= size <= min(hi, high)) or (keep and not keep(g, params, answer)):
                        continue
                    if (name, tuple(params)) in seen or not one_reading(g, name, params):
                        continue
                    if group == "empty" and not empty_is_fair(g, name, params):
                        continue
                    ids = [p for p in params if p in g.nodes]
                    taken.update(ids)
                    seen.add((name, tuple(params)))
                    return {"group": group, "shape": name, "params": params, "named": ids, "means": means, "size": size}
        raise SystemExit(f"no fact for {name} {lo}-{hi}")

    facts = []
    for name, n, lo, hi in plan_of(g.dataset):
        group = "empty" if hi == 0 else SHAPES[name][0]
        facts += [one(name, lo, hi, group) for _ in range(n)]
    for slot, topic in OUTSIDE[g.dataset]:
        i = next(x for level in (0, 1, 2) if (x := pick(slot, level)))
        taken[i] += 1
        facts.append({"group": "not_in_graph", "shape": "outside", "params": [i, topic], "named": [i], "means": f"The graph holds {d(g, i)}, but not {topic}.", "size": 0})
    for pub, name, why, topic in ABSENT[g.dataset]:
        facts.append({"group": "not_in_graph", "shape": "absent", "params": [pub, name, topic], "named": [], "means": f"{name or pub}{f' ({pub})' if name and pub else ''} is not in the graph ({why}), so {topic} cannot be given.", "size": 0})
    facts.sort(key=lambda f: GROUPS.index(f["group"]))
    # facts replaced after the independent check: same shape, drawn again from a seed of their own
    more = with_texts(g)[0]
    first_rng = rng
    sizes = {name: (lo, hi) for name, n, lo, hi in plan_of(g.dataset) if n}
    for k, skip in REDRAWN[g.dataset].items():
        rng, old = random.Random(f"{SEED}-{g.dataset}-{k}"), facts[k - 1]
        kept = [f for f in facts if f["shape"] == old["shape"] and f is not old]
        while True:
            if old["shape"] == "outside":
                i, topic = pick(g.label(old["params"][0]), 0), old["params"][1]
                taken[i] += 1
                new = {**old, "params": [i, topic], "named": [i], "means": f"The graph holds {d(g, i)}, but not {topic}."}
            else:
                new = one(old["shape"], *((0, 0) if old["group"] == "empty" else sizes[old["shape"]]), old["group"])
                if text_changes(more, g, old["shape"], new["params"]):
                    continue
                if old["group"] != "empty" and any(SHAPES[f["shape"]][2](g, *f["params"])[0] & SHAPES[f["shape"]][2](g, *new["params"])[0] for f in kept):
                    continue
            if not skip:
                break
            skip -= 1
        facts[k - 1] = new
    rng = first_rng
    # about a third of the questions name their entries by public id
    with_name = [f for f in facts if f["named"]]
    forced = [f for f in with_name if any(g.label(i) in ID_ONLY for i in f["named"])]
    free = [f for f in with_name if f not in forced and not any(g.label(i) in NAME_ONLY for i in f["named"])]
    more = rng.sample(range(len(free)), max(0, min(len(free) // 4 if g.dataset == "capec" else len(free), round(len(with_name) / 3) - len(forced))))
    if g.dataset == "capec" and len(more) < 8:
        more = rng.sample(range(len(free)), 8)
    chosen = {id(free[k]) for k in more} | {id(f) for f in forced}
    for n, f in enumerate(facts, 1):
        f["key"] = f"S15-{g.dataset[0].upper()}-{n:03d}"
        f["by_id"] = id(f) in chosen
        f["tier"] = max([tier(i) for i in f["named"]], default=0)
        f["name_shared"] = [i for i in f["named"] if g.name(i) and g.name_count[g.name(i).lower()] > 1]
    return facts


def empty_is_fair(g: Graph, name: str, params: list) -> bool:
    """A filtered or two-list question is only empty in earnest when each part has something."""
    if name in ("a_parent_sub_os", "a_group_sw_type", "c_kids_sev"):
        step = {"a_parent_sub_os": SUBS, "a_group_sw_type": SW, "c_kids_sev": DOWN}[name]
        return len(walk(g, params[0], step)) >= 3
    if name == "a_groups_sw_both":
        return all(len(walk(g, p, SW)) >= 3 for p in params)
    if name == "c_cwes_ap_both":
        return all(len(walk(g, p, WKBY)) >= 3 for p in params)
    return True


def show(g: Graph, facts: list[dict]) -> str:
    lines = []
    for f in facts:
        lines.append(f'{f["key"]} {f["group"]} {f["shape"]} size={f["size"]}{" BY-ID" if f["by_id"] else ""}{" tier" + str(f["tier"]) if f["tier"] else ""}{" SHARED-NAME" if f["name_shared"] and not f["by_id"] else ""}\n    {f["means"]}')
    return "\n".join(lines)


# --------------------------------------------------------------------------- the banks
def bank_dir(dataset: str) -> Path:
    return BANKS / f"study-2026-12-29-{dataset}"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


RAW = {"attack": ROOT / "data/raw/attack/v19.0/enterprise-attack.json", "capec": ROOT / "data/raw/capec/v3.9/capec_latest.xml"}


def solve(g: Graph, name: str, params: list) -> dict:
    """The known answer of one fact, computed afresh."""
    if name in ("outside", "absent"):
        return {"answer_type": VALUE if name == "outside" else IDS, "answer": None, "expected_exit": "not_in_graph"}
    _, _, fn, kind, _ = SHAPES[name]
    answer, _ = fn(g, *params)
    out = {"answer_type": kind, "answer": answer, "expected_exit": "answer"}
    if kind == IDS:
        order = sorted(answer, key=lambda i: (g.pub(i).split("-")[0], len(g.pub(i)), g.pub(i)))
        out["answer"] = [g.pub(i) for i in order]
        out["answer_entries"] = [{"id": g.pub(i), "graph_id": i, "label": g.label(i), "name": g.name(i) or None} for i in order]
        out["expected_exit"] = "answer" if order else "nothing_found"
    return out


def build(dataset: str, wording: Path) -> None:
    g = Graph(dataset)
    facts = draw(g)
    words = dict(line.split("|", 1) for line in wording.read_text().splitlines() if line.strip())
    questions = []
    for f in facts:
        named = [{"id": g.pub(i), "graph_id": i, "name": g.name(i) or None, "label": g.label(i), "in_graph": True} for i in f["named"]]
        if f["shape"] == "absent":
            named = [{"id": f["params"][0] or None, "graph_id": None, "name": f["params"][1] or None, "label": None, "in_graph": False}]
        questions.append({
            "id": f["key"], "dataset": dataset, "group": f["group"], "question": words[f["key"][-3:]].strip(), "means": f["means"], "named_entries": named,
            "named_by": None if not named else "id" if f["by_id"] or not named[0]["name"] else "name", "earlier_use": ["none", "older sets only", "banks folder"][f["tier"]],
            **solve(g, f["shape"], f["params"]), "fact": {"shape": f["shape"], "params": f["params"]},
        })  # fmt: skip
    reused = sorted({n["id"] for q in questions if q["earlier_use"] != "none" for n in q["named_entries"]})
    meta = {
        "study": "Era 2 Step 15, Phase C", "dataset": dataset, "created": "2026-12-29", "seed": SEED, "sealed": True, "n": len(questions),
        "writer": "claude-opus-5-6 (Claude Code subagent)", "generator": "scripts/era2_step15_questions.py",
        "groups": dict(collections.Counter(q["group"] for q in questions)), "exits": dict(collections.Counter(q["expected_exit"] for q in questions)),
        "named_by": dict(collections.Counter(q["named_by"] or "no entry named" for q in questions)),
        "questions_naming_an_entry_used_before": len([q for q in questions if q["earlier_use"] != "none"]), "entries_used_before": reused,
        "sources": {str(p.relative_to(ROOT)): sha(p) for p in [*g.files, RAW[dataset]]},
    }  # fmt: skip
    folder = bank_dir(dataset)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "bank.json").write_text(json.dumps({"meta": meta, "questions": questions}, indent=1, ensure_ascii=False) + "\n")


# --------------------------------------------------------------------------- the checks
def raw_attack() -> tuple[set, set]:
    """Entries and links straight from the STIX bundle, by our own reading of the load rules."""
    objects = {}
    for o in json.loads(RAW["attack"].read_text())["objects"]:
        if not o.get("revoked") and not o.get("x_mitre_deprecated"):
            objects[o["id"]] = o
    kinds = {"attack-pattern", "intrusion-set", "malware", "tool", "course-of-action", "campaign", "x-mitre-tactic", "x-mitre-matrix", "x-mitre-data-component", "x-mitre-detection-strategy", "x-mitre-analytic"}
    nodes = {i for i, o in objects.items() if o["type"] in kinds}
    tactic = {objects[i]["x_mitre_shortname"]: i for i in nodes if objects[i]["type"] == "x-mitre-tactic"}
    names = {"uses": "USES", "mitigates": "MITIGATES", "detects": "DETECTS", "attributed-to": "ATTRIBUTED_TO"}
    edges = set()
    for o in objects.values():
        if o["type"] == "relationship":
            if o["relationship_type"] == "subtechnique-of":
                edges.add((o["target_ref"], "HAS_SUBTECHNIQUE", o["source_ref"]))
            else:
                edges.add((o["source_ref"], names.get(o["relationship_type"], o["relationship_type"]), o["target_ref"]))
        for phase in o.get("kill_chain_phases", []):
            edges.add((tactic.get(phase["phase_name"]), "HAS_TECHNIQUE", o["id"]))
        for t in o.get("tactic_refs", []):
            edges.add((o["id"], "HAS_TACTIC", t))
        for t in o.get("x_mitre_analytic_refs", []):
            edges.add((o["id"], "HAS_ANALYTIC", t))
        for ref in o.get("x_mitre_log_source_references", []):
            edges.add((o["id"], "MONITORS", ref["x_mitre_data_component_ref"]))
    return nodes, {e for e in edges if e[0] in nodes and e[2] in nodes}


def raw_capec() -> tuple[set, set]:
    """CAPEC patterns, and the links between entries with a public id or a list of their own."""
    ns = "{http://capec.mitre.org/capec-3}"
    root = ET.parse(RAW["capec"]).getroot()
    live = lambda e: e.get("Status") not in ("Deprecated", "Obsolete")  # noqa: E731
    aps = {e.get("ID"): e for e in root.iter(f"{ns}Attack_Pattern") if live(e)}
    cats = {e.get("ID"): e for e in root.iter(f"{ns}Category") if live(e)}
    views = {e.get("ID"): e for e in root.iter(f"{ns}View") if live(e)}
    nodes = {f"capec:attack-pattern:{i}" for i in aps} | {f"capec:category:{i}" for i in cats} | {f"capec:view:{i}" for i in views}
    edges = set()
    lists = {
        "Mitigations/Mitigation": ("HAS_MITIGATION", "mitigation"), "Prerequisites/Prerequisite": ("HAS_PREREQUISITE", "prerequisite"),
        "Skills_Required/Skill": ("REQUIRES_SKILL", "skill"), "Indicators/Indicator": ("HAS_INDICATOR", "indicator"),
        "Consequences/Consequence": ("HAS_CONSEQUENCE", "consequence"), "Execution_Flow/Attack_Step": ("HAS_EXECUTION_STEP", "step"),
        "Example_Instances/Example": ("HAS_EXAMPLE", "example"), "Resources_Required/Resource": ("REQUIRES_RESOURCE", "resource"),
        "Alternate_Terms/Alternate_Term": ("HAS_ALTERNATE_TERM", "alternate-term"),
    }  # fmt: skip
    for i, e in aps.items():
        me = f"capec:attack-pattern:{i}"
        for r in e.iter(f"{ns}Related_Attack_Pattern"):
            if r.get("CAPEC_ID") in aps:
                edges.add((me, r.get("Nature"), f"capec:attack-pattern:{r.get('CAPEC_ID')}"))
        for r in e.iter(f"{ns}Related_Weakness"):
            edges.add((me, "EXPLOITS_WEAKNESS", f"cwe:{r.get('CWE_ID')}"))
        for r in e.findall(f"{ns}References/{ns}Reference"):
            edges.add((me, "HAS_REFERENCE", f"capec:external-reference:{r.get('External_Reference_ID')}"))
        for m in e.iter(f"{ns}Taxonomy_Mapping"):
            entry = m.findtext(f"{ns}Entry_ID") or m.findtext(f"{ns}Entry_Name")
            edges.add((me, "MAPS_TO", (m.get("Taxonomy_Name"), entry)))
        for path, (kind, part) in lists.items():
            found = e.findall("/".join(ns + p for p in path.split("/")))
            edges |= {(me, kind, f"{me}:{part}:{n}") for n in range(1, len(found) + 1)}
    for i, e in cats.items():
        edges |= {(f"capec:attack-pattern:{m.get('CAPEC_ID')}", "MEMBER_OF", f"capec:category:{i}") for m in e.iter(f"{ns}Has_Member") if m.get("CAPEC_ID") in aps}
    for i, e in views.items():
        for m in e.iter(f"{ns}Has_Member"):
            n = m.get("CAPEC_ID")
            if n in cats or n in aps:
                edges.add((f"capec:{'category' if n in cats else 'attack-pattern'}:{n}", "IN_VIEW", f"capec:view:{i}"))
    return nodes, edges


def check() -> int:
    """Every check the plan asks for. Prints counts and question ids only, never wordings or answers."""
    bad = 0

    def report(what: str, wrong) -> None:
        nonlocal bad
        wrong = list(wrong)
        bad += len(wrong)
        print(f"  {'ok  ' if not wrong else 'FAIL'} {what}{': ' + ', '.join(map(str, wrong[:8])) if wrong else ''}")

    seen_ids: list[str] = []
    seen_words: list[str] = []
    for dataset in ("attack", "capec"):
        g = Graph(dataset)
        bank = json.loads((bank_dir(dataset) / "bank.json").read_text())
        qs = bank["questions"]
        print(dataset, len(qs), bank["meta"]["groups"])
        nodes, edges = raw_attack() if dataset == "attack" else raw_capec()
        own = set(g.nodes) if dataset == "attack" else {i for i in g.nodes if g.label(i) in ("AttackPattern", "Category", "View")}
        kinds = {e[1] for e in edges}
        entry = lambda i: (g.prop(i, "taxonomy_name"), g.prop(i, "entry_id")) if g.label(i) == "TaxonomyEntry" else i  # noqa: E731
        ours = {(s, k, entry(t)) for s, k, t in g.edges if k in kinds}
        print(f"  raw source against loaded files: entries {len(nodes)}/{len(own)}, links {len(edges)}/{len(ours)} of {len(g.edges)}")
        report("entries equal the raw source", nodes ^ own)
        report("links equal the raw source", [e[1] for e in edges ^ ours])
        if dataset == "capec":
            ns = "{http://capec.mitre.org/capec-3}"
            wrong = []
            for e in ET.parse(RAW["capec"]).getroot().iter(f"{ns}Attack_Pattern"):
                i = f"capec:attack-pattern:{e.get('ID')}"
                for key in ("Abstraction", "Status", "Typical_Severity", "Likelihood_Of_Attack"):
                    if i in g.nodes and (e.get(key) or e.findtext(f"{ns}{key}")) != g.prop(i, key):
                        wrong.append(f"{i} {key}")
            report("ratings equal the raw source", wrong)
        else:
            source = {o["id"]: o for o in json.loads(RAW["attack"].read_text())["objects"]}
            keys = ("x_mitre_platforms", "aliases", "x_mitre_aliases", "first_seen", "last_seen", "created", "x_mitre_version", "x_mitre_contributors", "x_mitre_impact_type")
            report("properties equal the raw source", [i for i in g.nodes for k in keys if source[i].get(k) != g.prop(i, k)])
        report("source checksums", [p for p, h in bank["meta"]["sources"].items() if sha(ROOT / p) != h])
        report("group counts", [k for k, n in QUOTA[dataset].items() if bank["meta"]["groups"].get(k) != n or sum(q["group"] == k for q in qs) != n])
        again = {q["id"]: json.loads(json.dumps(solve(g, q["fact"]["shape"], q["fact"]["params"]))) for q in qs}
        report("known answers recompute", [q["id"] for q in qs if any(q.get(k) != v for k, v in again[q["id"]].items())])
        report("meanings recompute", [q["id"] for q in qs if q["fact"]["shape"] in SHAPES and SHAPES[q["fact"]["shape"]][2](g, *q["fact"]["params"])[1] != q["means"]])
        report("exit and answer agree", [q["id"] for q in qs if (q["expected_exit"] == "answer") != bool(q["answer"]) or (q["group"] == "empty") != (q["expected_exit"] == "nothing_found") or (q["group"] == "not_in_graph") != (q["expected_exit"] == "not_in_graph")])
        if dataset == "attack":
            more, _ = with_texts(g)
            told = [q for q in qs if q["fact"]["shape"] in SHAPES and text_changes(more, g, q["fact"]["shape"], q["fact"]["params"])]
            print(f"  questions whose answer would change if names in descriptions counted: {len(told)}")
            report("those ask for what ATT&CK lists or attributes", [q["id"] for q in told if not re.search(r"\\blist|attribut", q["question"])])
        text = RAW[dataset].read_text()
        report("absent entries are absent", [q["id"] for q in qs if q["fact"]["shape"] == "absent" and (q["named_entries"][0]["id"] in g.by_pub or any(n and n.lower() == g.name(i).lower() for n in [q["fact"]["params"][1]] for i in g.nodes) or (not q["named_entries"][0]["id"] and q["named_entries"][0]["name"].lower() in text.lower()))])
        per = collections.Counter(n["id"] or n["name"] for q in qs for n in q["named_entries"])
        report("at most two questions per entry", [k for k, n in per.items() if n > 2])
        named, _ = earlier_names(earlier_files(True))
        report("absent entries new", [q["id"] for q in qs for n in q["named_entries"] if not n["in_graph"] and (named[n["id"]] or named[n["name"]])])
        strict, banks = used_entries(g, True), used_entries(g, False)
        for what, used in (("the banks folder", banks), ("any earlier set", strict)):
            hit = {n["graph_id"] for q in qs for n in q["named_entries"] if n["graph_id"] in used}
            print(f"  named entries used before in {what}: {len(hit)} of {len(per)}")
            report(f"those are reported ({what})", [i for i in hit if g.pub(i) not in bank["meta"]["entries_used_before"]])
        wrong_name = []
        for q in qs:
            low = q["question"].lower()
            for n in q["named_entries"]:
                name = (n["name"] or "").lower().split(":")[-1].strip() if n["label"] == "TaxonomyEntry" else (n["name"] or "").lower()
                if (n["id"].lower() not in low) if q["named_by"] == "id" and n["id"] else name not in low:
                    wrong_name.append(q["id"])
        report("every named entry is in its question", wrong_name)
        tokens = [t for t in [*g.by_label, *g.out] if re.search(r"[a-z][A-Z]|_", t)]
        report("no label or link names of the graph", [q["id"] for q in qs if any(t in q["question"] for t in tokens)])
        sizes = [len(q["answer"]) for q in qs if q["answer_type"] == IDS and q["answer"]]
        print(f"  list answers: {sum(s <= 30 for s in sizes)} of 1-30, {sum(30 < s <= 100 for s in sizes)} of 31-100, {sum(s > 100 for s in sizes)} over 100")
        print(f"  named by: {bank['meta']['named_by']}")
        seen_ids += [q["id"] for q in qs]
        seen_words += [re.sub(r"\W+", " ", q["question"].lower()).strip() for q in qs]
    report("ids unique", [k for k, n in collections.Counter(seen_ids).items() if n > 1])
    report("no wording twice", [n for n in collections.Counter(seen_words).values() if n > 1])
    _, texts = earlier_names(earlier_files(True))
    old = {re.sub(r"\W+", " ", t.lower()).strip() for t in texts}
    report("no wording of an earlier set", [i for i, w in zip(seen_ids, seen_words, strict=True) if w in old])
    print("all checks passed" if not bad else f"{bad} faults")
    return bool(bad)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["draw", "build", "check"])
    parser.add_argument("dataset", nargs="?", choices=["attack", "capec"])
    parser.add_argument("--file", type=Path, help="draw: where to write the facts; build: the wordings, one 'NNN|question' a line")
    args = parser.parse_args()
    if args.command == "check":
        return check()
    if not args.dataset or not args.file:
        parser.error("draw and build need a dataset and --file")
    if args.command == "draw":
        g = Graph(args.dataset)
        args.file.write_text(show(g, draw(g)) + "\n")
    else:
        build(args.dataset, args.file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
