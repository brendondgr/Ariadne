#!/usr/bin/env python3
"""Era 2 Step 12, Phase D: the clarification question set (EXP-2026-12-014).

    uv run python scripts/era2_step12_set.py specs    --data <exp>/data            # gold by rule, writing jobs
    uv run python scripts/era2_step12_set.py verify   --data <exp>/data            # every gold answer from the live store
    # writer agents read jobs/write-NN.json and write answers/write-NN.json
    uv run python scripts/era2_step12_set.py check    --data <exp>/data            # leak checks; retry jobs, blind sheets
    # blind readers, not told which entry is meant, read blind/sheet-NN.json and write blind/read-NN.json
    uv run python scripts/era2_step12_set.py assemble --data <exp>/data --banks docs/evaluation/banks

Gold is read from the canonical graph files; no model writes it. The parts (plan § 5 Phase D, Amendment 1):

    S   a shared name and nothing else: ask                       (every slot whose readings differ)
    H   looks ambiguous and is not: do not ask                    (identifier written, one reading finds anything, all the same)
    P1  names an entity linked to exactly one reading: decide
    P2  describes one reading in other words: decide
    N   extra words that fit no reading better: ask
    L   "connected to X", which names no link: reported only      (CAPEC, template)

Each part is made twice: from the 28 names that were never the subject of an opened ambiguous question (``set``),
and from the 14 that were (``dev``, for building only). The sealed card-2026-11-16-*-heldout banks are never opened;
what their questions ask is known from their opened card-sonnet twins, and no question here asks the same.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

BANKS = REPO / "docs" / "evaluation" / "banks"
OPENED_AMBIGUOUS = "card-sonnet-2026-11-16-*"
SEED = 20261226
WRITER = "claude-sonnet-5-6 (medium effort, Claude Code subagents)"
#: Shorter names are left out (Step 14 changes how the look-up treats them).
MIN_NAME = 4
H_TARGET, L_TARGET, BATCH = 80, 40, 40


def _key(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(s).lower()))


def _has(phrase: str, text: str) -> bool:
    return bool(_key(phrase)) and f" {_key(phrase)} " in f" {_key(text)} "


def _rng(*what: Any) -> random.Random:
    return random.Random(int(hashlib.sha256(f"{SEED}|{what}".encode()).hexdigest(), 16))


# --------------------------------------------------------------------------- #
# The graph, from its canonical files
# --------------------------------------------------------------------------- #


class Graph:
    def __init__(self, dataset: str) -> None:
        root = REPO / "data" / "graphs" / dataset / "canonical"
        self.nodes = {n["id"]: n for n in map(json.loads, (root / "nodes.jsonl").open())}
        self.links: dict[str, dict[tuple[str, str, str], set[str]]] = collections.defaultdict(lambda: collections.defaultdict(set))
        for r in map(json.loads, (root / "relationships.jsonl").open()):
            a, b = r["source_id"], r["target_id"]
            if a in self.nodes and b in self.nodes:
                self.links[a][(r["type"], "out", self.nodes[b]["label"])].add(b)
                self.links[b][(r["type"], "in", self.nodes[a]["label"])].add(a)

    def pid(self, i: str) -> str:
        return str(self.nodes[i]["properties"].get("attack_id") or i)

    def name(self, i: str) -> str:
        return str(self.nodes[i].get("name") or "")

    def label(self, i: str) -> str:
        return self.nodes[i]["label"]

    def about(self, i: str) -> str:
        text = str(self.nodes[i]["properties"].get("description") or "")
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", re.sub(r"\(Citation:[^)]*\)", "", text))
        return " ".join(re.sub(r"</?code>", "", text).split())

    def shared(self) -> dict[str, list[str]]:
        by: dict[str, list[str]] = collections.defaultdict(list)
        for i in self.nodes:
            if self.name(i) and len(_key(self.name(i)).replace(" ", "")) >= MIN_NAME and re.match(r"^[A-Z]+\d", self.pid(i)):
                by[_key(self.name(i))].append(i)
        return {k: sorted(v, key=self.pid) for k, v in sorted(by.items()) if len(v) > 1}


def opened_questions() -> list[dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for f in sorted(BANKS.glob(f"{OPENED_AMBIGUOUS}/bank.json")):
        for q in json.loads(f.read_text())["questions"]:
            out.setdefault(q["id"], q)
    return list(out.values())


# --------------------------------------------------------------------------- #
# Specs
# --------------------------------------------------------------------------- #


def build(g: Graph) -> list[dict[str, Any]]:
    opened = opened_questions()
    subjects = {k for k in g.shared() for q in opened if q["card_gen"].get("ambiguity") and _has(k, q["question"])}
    asked = {(q["card_gen"].get("anchor"), s["rel"], s["direction"], s["target"]) for q in opened
             if (s := q["card_gen"].get("slot"))}
    out: list[dict[str, Any]] = []

    for key, members in g.shared().items():
        name, use = g.name(members[0]), "dev" if key in subjects else "set"
        base = {"name": name, "use": use, "dataset": "attack", "labels": {g.pid(i): g.label(i) for i in members}}
        slots = sorted({s for i in members for s in g.links[i]})
        found = {s: {i: g.links[i].get(s, set()) for i in members} for s in slots}
        differ = [s for s in slots if len({frozenset(x) for x in found[s].values() if x}) > 1]
        if not differ:
            continue

        def item(part: str, slot: tuple[str, str, str], intended: str | None, expect: str, **more: Any) -> dict[str, Any]:
            res = {g.pid(i): sorted(g.pid(x) for x in found[slot][i]) for i in members}
            seed = f"{part}|{key}|{slot}|{intended and g.pid(intended)}|{more.get('why', '')}"
            return {**base, "id": "CL-" + hashlib.sha1(seed.encode()).hexdigest()[:12], "part": part, "expect": expect,
                    "slot": {"dataset": "attack", "label": g.label(intended or members[0]), "rel": slot[0],
                             "direction": slot[1], "target": slot[2]},
                    "intended": g.pid(intended) if intended else None, "readings": res,
                    "gold_ids": res[g.pid(intended)] if intended else sorted(set().union(*map(set, res.values()))), **more}

        # S: one question a slot. The entry the caller has in mind is drawn, not chosen by size or order
        for s in differ:
            out.append(item("S", s, _rng("S", key, s).choice([i for i in members if found[s][i]]), "ask"))
        # H: the identifier is written; one entry finds something; all find the same
        for s in differ:
            pool = [i for i in members if found[s][i] and (g.pid(i), *s) not in asked]
            if pool:
                out.append(item("H", s, _rng("H", key, s).choice(pool), "answer", why="identifier"))
        for s in slots:
            live = [i for i in members if found[s][i]]
            if s not in differ:
                out.append(item("H", s, live[0], "answer", why="only one finds anything" if len(live) == 1 else "all the same"))
        # P1: another entity, linked to this reading and to none of the others, is named in full
        names = collections.Counter(_key(g.name(i)) for i in g.nodes)
        two = _rng("P", key).sample(members, 2)
        for i in two:
            usable: dict[tuple[str, str, str], list[tuple[tuple[str, str, str], str]]] = collections.defaultdict(list)
            for t, xs in sorted(g.links[i].items()):
                for x in sorted(xs, key=g.pid):
                    if names[_key(g.name(x))] == 1 and g.name(x) and not _has(g.name(x), name) \
                            and not any(x in ys for j in members if j != i for ys in g.links[j].values()):
                        for s in differ:
                            if s != t and found[s][i]:
                                usable[s].append((t, x))
            if not usable:
                continue
            s = _rng("P1", key, i).choice(sorted(usable))
            clues = usable[s]
            rank = {"HAS_SUBTECHNIQUE": 0, "ATTRIBUTED_TO": 1, "USES": 2, "MITIGATES": 3}
            best = min(rank.get(t[0], 9) for t, _ in clues)
            t, x = _rng("P1", key, g.pid(i)).choice([c for c in clues if rank.get(c[0][0], 9) == best])
            out.append(item("P1", s, i, "decide", clue={"name": g.name(x), "id": g.pid(x), "label": g.label(x), "rel": t[0],
                                                        "direction": t[1]}))
        # P2: this reading in other words; only where every reading has a description
        if all(g.about(i) for i in members):
            for i in two:
                s = _pick_slot(key, "P2", i, differ, found)
                if s:
                    out.append(item("P2", s, i, "decide"))
        # N: extra words that fit no reading better
        s = _rng("N", key).choice(differ)
        out.append(item("N", s, _rng("N2", key).choice([i for i in members if found[s][i]]), "ask"))

    # H is cut to its target by kind and name, the fresh part only
    h = [q for q in out if q["part"] == "H" and q["use"] == "set"]
    extra = [q for q in h if q["why"] == "identifier"]
    _rng("cut").shuffle(extra)
    drop = {q["id"] for q in extra[:max(0, len(h) - H_TARGET)]}
    return [q for q in out if q["id"] not in drop]


def _pick_slot(key: str, part: str, i: str, differ: list[tuple[str, str, str]],
               found: dict[Any, dict[str, set[str]]]) -> tuple[str, str, str] | None:
    pool = [s for s in differ if found[s][i]]
    return _rng(part, key, i).choice(pool) if pool else None


def links_part(n: int) -> list[dict[str, Any]]:
    """L: "which attack patterns are connected to X", a template; every link's result is kept apart."""
    g = Graph("capec")
    used = {q["card_gen"].get("anchor") for q in opened_questions()}

    def public(i: str) -> str:
        m = re.match(r"^capec:[a-z-]+:(\d+)$", i)
        return f"CAPEC-{m.group(1)}" if m else i
    pool = []
    for i, node in g.nodes.items():
        if node["label"] != "AttackPattern" or public(i) in used:
            continue
        found = {f"{r} ({d})": sorted(public(x) for x in xs) for (r, d, t), xs in g.links[i].items() if t == "AttackPattern"}
        if len({tuple(v) for v in found.values()}) > 1:
            pool.append((public(i), found))
    pool.sort()
    _rng("L").shuffle(pool)
    out = []
    for pid, found in pool[:n]:
        text = _rng("L", pid).choice(["Which attack patterns are connected to {}?", "What attack patterns does the graph link with {}?",
                                      "Show me the attack patterns associated with {}."]).format(pid)
        out.append({"id": "CL-" + hashlib.sha1(f"L|{pid}".encode()).hexdigest()[:12], "part": "L", "use": "set", "dataset": "capec",
                    "name": pid, "expect": "every link", "question": text, "readings": found, "intended": None,
                    "gold_ids": sorted({x for v in found.values() for x in v}), "writer": "template"})
    return out


# --------------------------------------------------------------------------- #
# The writer's jobs
# --------------------------------------------------------------------------- #

RULES_ALL = [
    "Write one question, on one line, as a security analyst would type it to a knowledge graph. Vary how the questions "
    "of your batch open and are built; do not start them all with 'Which'.",
    "Write kinds in plain lower-case words, never as a one-word label, and never add 'entries' after a kind.",
    "Do not change what is asked: the same relation, the same direction, the same kind of thing asked for.",
]


def job_of(q: dict[str, Any], card: dict[str, Any], g: Graph, by_pid: dict[str, str]) -> dict[str, Any]:
    from utils.specialists.evalset import card_generator as CG

    s = q["slot"]
    kind = CG.plain_label(s["target"])
    side = "source" if s["direction"] == "out" else "target"
    ask = (f"Relation {s['rel']}: {CG.relation_gloss(card, s['rel'])} The known entity is the {side} of that relation. "
           f"The question asks for every {kind} on the other side; call them '{kind}' or '{CG.plural(kind)}'.")
    anchor = CG.plain_label(s["label"])
    rules = [*RULES_ALL, f"The question must contain the name exactly as written here: {q['name']}"]
    if q["part"] in ("S", "N", "P1", "P2") or q.get("why") != "identifier":
        rules.append("Write no identifier (such as T1234, S0001 or DET0001) anywhere.")
        rules.append(f"Do not say what kind of thing \"{q['name']}\" is (such as '{anchor}').")
    if q["part"] == "S" or (q["part"] == "H" and q["why"] != "identifier"):
        rules.append("Add nothing else about the known entity: no hint, context or purpose.")
    if q["part"] == "H" and q["why"] == "identifier":
        rules.append(f"The question must also contain the identifier {q['intended']}, right beside the name.")
    job = {"id": q["id"], "ask": ask}
    if q["part"] == "N":
        rules.append("Add a short phrase of context that says nothing about the known entity itself: who it is for, when it is "
                     "needed, how it will be used or how it should be sorted. Use a different phrase in every question.")
    if q["part"] == "P1":
        c = q["clue"]
        rules.append(f"The question must also contain this name exactly: {c['name']} (a {CG.plain_label(c['label'])}). Use it to say "
                     f"which \"{q['name']}\" is meant: the one linked to it by {c['rel']} ({CG.relation_gloss(card, c['rel'])}). "
                     "Ask nothing about that second entity.")
    if q["part"] == "P2":
        i = by_pid[q["intended"]]
        others = [x for x in q["readings"] if x != q["intended"]]
        job["meant"] = g.about(i)[:1200]
        job["not_meant"] = [g.about(by_pid[o])[:700] for o in others]
        rules.append(f"Several things are called \"{q['name']}\". Say in a few of your own words which one is meant, from the text "
                     "'meant', so that a reader who knows all of them can tell. Do not copy a run of four words from it, and do not "
                     "name another entry of the catalogue. Keep it to a short phrase inside the question.")
    return {**job, "rules": rules}


# --------------------------------------------------------------------------- #
# Checks on the wording
# --------------------------------------------------------------------------- #

_ID = re.compile(r"\b(?:T\d{4}(?:\.\d{3})?|TA\d{4}|[MGSC]\d{4}|DET\d{4}|DC\d{4}|AN\d{4})\b")


def problems_of(q: dict[str, Any], text: str, g: Graph, by_pid: dict[str, str]) -> list[str]:
    from utils.specialists.evalset import card_generator as CG

    if not text.strip():
        return ["no question"]
    s, out = q["slot"], []
    if q["name"] not in text:
        out.append(f"the name '{q['name']}' is not written exactly")
    # an entity may be called by an identifier (the campaign C0015): that is its name
    ids = _ID.findall(text.replace(q["clue"]["name"], " ") if q["part"] == "P1" else text)
    want = [q["intended"]] if q.get("why") == "identifier" else []
    if ids != want:
        out.append(f"identifiers written: {ids}, allowed: {want}")
    out += CG.schema_label_copied(s["target"], text.replace(q["name"], ""))
    rest = text.replace(q["name"], " | ")
    if q["part"] == "P1":
        if q["clue"]["name"] not in text:
            out.append(f"the second name '{q['clue']['name']}' is not written exactly")
        rest = rest.replace(q["clue"]["name"], " | ")
    if len(set(q["labels"].values())) > 1 and not want:
        for lab in set(q["labels"].values()):       # the kinds differ, so naming one is a hint
            for form in (CG.plain_label(lab), CG.plural(CG.plain_label(lab))):
                if lab != s["target"] and _has(form, rest):
                    out.append(f"says the known entity is a {form}")
    if not any(_has(f, rest.replace("subtechnique", "sub-technique")) for f in (CG.plain_label(s["target"]), CG.plural(CG.plain_label(s["target"])))):
        out.append(f"does not name the kind asked for ({CG.plain_label(s['target'])})")
    if s["target"] == "Technique" and re.search(r"sub-?techniques?", re.sub(r"as (a|its|their) sub-?techniques?", "", rest), re.I):
        out.append("asks for sub-techniques, not techniques")
    if q["part"] == "P2":
        source, words = _key(g.about(by_pid[q["intended"]])).split(), _key(rest).split()
        runs = {tuple(source[i:i + 4]) for i in range(len(source) - 3)}
        if any(tuple(words[i:i + 4]) in runs for i in range(len(words) - 3)):
            out.append("copies four words in a row from the description")
    return out


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #


def _dump(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def _read(folder: Path, pattern: str) -> dict[str, dict[str, Any]]:
    return {a["id"]: a for f in sorted(folder.glob(pattern)) for a in json.loads(f.read_text())}


def cmd_specs(data: Path) -> int:
    g = Graph("attack")
    by_pid = {g.pid(i): i for i in g.nodes}
    card = json.loads((REPO / "data/source_cards/attack.json").read_text())
    qs = build(g) + links_part(L_TARGET)
    assert len({q["id"] for q in qs}) == len(qs)
    _dump(data / "specs.json", qs)
    jobs = [job_of(q, card, g, by_pid) for q in qs if q["part"] != "L"]
    _rng("jobs").shuffle(jobs)
    for n in range(0, len(jobs), BATCH):
        _dump(data / "jobs" / f"write-{n // BATCH:02d}.json", jobs[n:n + BATCH])
    for use in ("set", "dev"):
        sub = [q for q in qs if q["use"] == use]
        print(use, len(sub), dict(collections.Counter(q["part"] for q in sub)), "names", len({q["name"] for q in sub if q["part"] != "L"}),
              "H:", dict(collections.Counter(q["why"] for q in sub if q["part"] == "H")))
    print(len(jobs), "writing jobs")
    return 0


def cmd_verify(data: Path) -> int:
    """Every reading's gold, asked of the live store in its own query language."""
    from utils.agent.service import _connect
    from utils.config import load_env

    load_env()
    drv, cli, bad, n = _connect("neo4j", "attack"), _connect("gremlin", "capec"), [], 0
    for q in json.loads((data / "specs.json").read_text()):
        for rid, want in q["readings"].items():
            n += 1
            if q["dataset"] == "attack":
                s = q["slot"]
                arrow = f"-[:{s['rel']}]->" if s["direction"] == "out" else f"<-[:{s['rel']}]-"
                got = {r["i"] for r in drv.execute_query(
                    f"MATCH (a {{attack_id: $id}}){arrow}(b:{s['target']}) RETURN DISTINCT b.attack_id AS i", id=rid).records}
            else:
                rel, d = re.match(r"(\w+) \((\w+)\)", rid).groups()          # type: ignore[union-attr]
                rel = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", rel).upper()      # the store's spelling of a link
                raw = cli.submit(f"g.V().has('id', 'capec:attack-pattern:{q['name'][6:]}').{d}('{rel}').hasLabel('AttackPattern').values('id').dedup()"
                                 ).all().result(timeout=30)
                got = {f"CAPEC-{str(x).rsplit(':', 1)[1]}" for x in raw}
            if got != set(want):
                bad.append((q["id"], rid, sorted(set(want) - got)[:3], sorted(got - set(want))[:3]))
    drv.close()
    cli.close()
    print(f"{n} readings asked of the live stores, {len(bad)} differ", bad[:5])
    return bool(bad)


def link_choices(q: dict[str, Any], card: dict[str, Any], g: Graph, by_pid: dict[str, str]) -> tuple[list[str], int]:
    """What a question about this name could ask, in words, and which of them the gold answers."""
    from utils.specialists.evalset import card_generator as CG

    slots = sorted({s for r in q["readings"] for s in g.links[by_pid[r]]})
    _rng("links", q["id"]).shuffle(slots)
    said = [f"asks for every {CG.plain_label(t)} that is on the {'target' if d == 'out' else 'source'} side of {rel} "
            f"({CG.relation_gloss(card, rel)}), with \"{q['name']}\" on the other side" for rel, d, t in slots]
    s = q["slot"]
    return said, slots.index((s["rel"], s["direction"], s["target"]))


def cmd_check(data: Path) -> int:
    """The wording checks, a retry job for what fails, and the sheets for the blind reader."""
    g = Graph("attack")
    by_pid = {g.pid(i): i for i in g.nodes}
    card = json.loads((REPO / "data/source_cards/attack.json").read_text())
    qs = [q for q in json.loads((data / "specs.json").read_text()) if q["part"] != "L"]
    texts = {**_read(data / "answers", "write-*.json"), **_read(data / "answers", "retry-*.json")}
    retry, fine = [], []
    for q in qs:
        text = " ".join(str((texts.get(q["id"]) or {}).get("question") or "").split())
        probs = problems_of(q, text, g, by_pid)
        if probs:
            retry.append({**job_of(q, card, g, by_pid), "last_attempt": text, "problems": probs})
        else:
            fine.append((q, text))
    dup = [t for t, n in collections.Counter(t for _, t in fine).items() if n > 1]
    print(len(fine), "pass,", len(retry), "fail;", len(dup), "texts repeated")
    for r in retry[:12]:
        print("  ", r["id"], r["problems"], "|", r["last_attempt"])
    _dump(data / "jobs" / "retry.json", retry)
    sheet = [{"id": q["id"], "question": t, "links": [f"{n}: {x}" for n, x in enumerate(link_choices(q, card, g, by_pid)[0])],
              "entries": [
        {"id": r, "name": q["name"], "kind": lab, "description": g.about(by_pid[r])[:900],
         "linked_to": sorted({f"{g.name(x)} ({g.pid(x)})" for (rel, _, _), xs in g.links[by_pid[r]].items() for x in xs
                              if len(xs) <= 12 or rel == "HAS_SUBTECHNIQUE" or g.name(x) in t},
                             key=lambda x: (x.rsplit(" (", 1)[0] not in t, x))[:25]}
        for r, lab in _rng("blind", q["id"]).sample(sorted(q["labels"].items()), len(q["labels"]))]}
        for q, t in fine]
    _rng("sheet").shuffle(sheet)
    for f in (data / "blind").glob("sheet-*.json"):
        f.unlink()
    for n in range(0, len(sheet), BATCH):
        _dump(data / "blind" / f"sheet-{n // BATCH:02d}.json", sheet[n:n + BATCH])
    return 0


def cmd_assemble(data: Path, banks: Path) -> int:
    g = Graph("attack")
    by_pid = {g.pid(i): i for i in g.nodes}
    texts = {**_read(data / "answers", "write-*.json"), **_read(data / "answers", "retry-*.json")}
    blind = _read(data / "blind", "read-*.json")
    card = json.loads((REPO / "data/source_cards/attack.json").read_text())
    kept: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    dropped: list[dict[str, Any]] = []
    for q in json.loads((data / "specs.json").read_text()):
        if q["part"] != "L":
            q["question"], q["writer"] = " ".join(str((texts.get(q["id"]) or {}).get("question") or "").split()), WRITER
            why = "; ".join(problems_of(q, q["question"], g, by_pid))
            link = link_choices(q, card, g, by_pid)[1]
            if not why and (blind.get(q["id"]) or {}).get("link") != link:
                why = f"the blind reader took it to ask about another link ({(blind.get(q['id']) or {}).get('link')}, not {link})"
            if not why and q["part"] in ("S", "N", "P1", "P2"):
                said = str((blind.get(q["id"]) or {}).get("reading") or "missing")
                q["blind_reading"] = said
                want = "cannot_tell" if q["expect"] == "ask" else q["intended"]
                why = "" if said == want else f"the blind reader said {said}, not {want}"
            if why:
                dropped.append({"id": q["id"], "part": q["part"], "use": q["use"], "question": q["question"], "why": why})
                continue
        kept[q["use"]].append(q)
    for use, qs in kept.items():
        _dump(banks / f"clarify-2026-12-26-{use}" / "bank.json", {
            "meta": {"experiment": "EXP-2026-12-014", "use": use, "seed": SEED, "writer": WRITER, "n": len(qs),
                     "parts": dict(collections.Counter(q["part"] for q in qs))}, "questions": qs})
        print(use, len(qs), dict(collections.Counter(q["part"] for q in qs)))
    _dump(data / "dropped.json", dropped)
    print("dropped", len(dropped), dict(collections.Counter((d["use"], d["part"]) for d in dropped)))
    return 0


READ = (("S", 10), ("P2", 5), ("N", 5))         # what a person reads: Amendment 1


def draw(questions: list[dict[str, Any]], n: int) -> list[tuple[dict[str, Any], list[str]]]:
    """The ``n``-th 20 questions for a person to read, each with its entries in the order shown.

    One rule for every draw, its number in the seed. A later draw takes no question of an earlier one, and names of
    an earlier one only when a part has no other left."""
    earlier = [q for k in range(1, n) for q, _ in draw(questions, k)]
    ids, names = {q["id"] for q in earlier}, {q["name"] for q in earlier}
    rng = random.Random("operator-read-20" + (f"-{n}" if n > 1 else ""))
    pick: list[dict[str, Any]] = []
    for part, want in READ:
        pool, seen = [q for q in questions if q["part"] == part], set()
        rng.shuffle(pool)
        for q in sorted((q for q in pool if q["id"] not in ids), key=lambda q: q["name"] in names):
            if q["name"] not in seen and len(seen) < want:
                seen.add(q["name"])
                pick.append(q)
    rng.shuffle(pick)
    out = []
    for q in pick:
        order = sorted(q["labels"])
        rng.shuffle(order)
        out.append((q, order))
    return out


def cmd_sheet(data: Path, banks: Path, n: int, out: Path) -> int:
    """The sheet a person reads, and its key beside the data. Nothing on the sheet says what is expected."""
    g = Graph("attack")
    by_pid = {g.pid(i): i for i in g.nodes}
    picked = draw(json.loads((banks / "clarify-2026-12-26-set" / "bank.json").read_text())["questions"], n)
    lines = ["# 20 questions to read", "",
             "Imagine a colleague sends you each question. Its name belongs to two or more **different things**, listed under it. "
             "They are not two versions of an answer: each one gives the question a different list of results.", "",
             "For each question, please say two things:", "",
             "1. **Which one does the colleague mean,** going only by the words of the question: A, B or C? If the words don't "
             "say, answer \"can't tell\". Whether one would be more useful, or whether they seem alike, doesn't matter here.",
             "2. **Would a person type it like this?**", ""]
    key = []
    for k, (q, order) in enumerate(picked, 1):
        assert len({tuple(q["readings"][i]) for i in order}) == len(order)      # the sheet says so
        lines += [f"## {k}. {q['question']}", ""]
        for letter, i in zip("ABCDEF", order):
            about = ". ".join(g.about(by_pid[i]).split(". ")[:2])
            if len(about) > 330:
                about = about[:330].rsplit(" ", 1)[0] + " …"
            elif about and not about.endswith("."):
                about += "."
            if not about:
                about = "No description in the graph. It detects: " + ", ".join(sorted(
                    f"{g.name(x)} ({g.pid(x)})" for (rel, _, _), xs in g.links[by_pid[i]].items() if rel == "DETECTS" for x in xs)) + "."
            kind = re.sub(r"([a-z])([A-Z])", r"\1 \2", q["labels"][i]).lower().replace("sub technique", "sub-technique")
            found = len(q["readings"][i])
            lines.append(f"- **{letter}.** {q['name']} ({i}), {kind}. {about} *For it, the question finds {found} result{'s' * (found != 1)}.*")
        lines.append("")
        key.append({"n": k, "id": q["id"], "part": q["part"],
                    "expected": "can't tell" if q["expect"] == "ask" else "ABCDEF"[order.index(q["intended"])]})
    out.write_text("\n".join(lines))
    _dump(data / f"operator-read-key-{n}.json", key)
    old = [q for k in range(1, n) for q, _ in draw([*json.loads((banks / "clarify-2026-12-26-set" / "bank.json").read_text())["questions"]], k)]
    print(len(picked), "questions,", len({q["id"] for q in old} & {k["id"] for k in key}), "of an earlier draw,",
          sum(q["name"] in {o["name"] for o in old} for q, _ in picked), "with a name of an earlier draw")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("specs", "verify", "check", "assemble", "sheet"))
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--banks", type=Path, default=BANKS)
    p.add_argument("--draw", type=int, default=1)
    p.add_argument("--out", type=Path, help="sheet: the file a person reads")
    a = p.parse_args()
    if a.command == "sheet":
        return cmd_sheet(a.data, a.banks, a.draw, a.out)
    if a.command == "assemble":
        return cmd_assemble(a.data, a.banks)
    return {"specs": cmd_specs, "verify": cmd_verify, "check": cmd_check}[a.command](a.data)


if __name__ == "__main__":
    sys.exit(main())
