"""Writes the invented graph of EXP-2026-12-026: recipes, cooks and ovens. The same file every time.

One recipe holds two texts of 400,000 characters. An oven has more than 300 properties. Nothing here is true.
Usage, from the repository root: python <this file>
"""
import json
import random
from pathlib import Path

OUT = Path("data-new-graphs/sources/kitchen_simplekg.json")
LONG = 400_000
END = " The final secret of this recipe is a spoon of grated tonka bean."
SETTINGS = {"low": "int", "high": "int", "minutes": "int", "fan": "bool", "door": "str", "probe": "str"}
ZONES = {f"zone_{z:02}_{s}": t for z in range(1, 51) for s, t in SETTINGS.items()}
KINDS = {"Recipe": {"year": "int", "serves": "int", "cuisine": "str", "ingredients": "list[str]", "notes": "str", "history": "str"},
         "Cook": {"town": "str"}, "Oven": {"maker": "str", **ZONES}}
A, B = ("Harvest", "Winter", "Garden", "River", "Copper", "Lantern", "Orchard", "Hearth"), ("Stew", "Pie", "Broth", "Loaf", "Salad")
COOKS = ("Ada Brindle", "Tomas Quill", "Mirela Vance", "Osric Tamm", "Junia Pell", "Bram Oduya", "Celie Marsh", "Ivo Lindqvist")
OVENS = ("Vulcan Nine", "Hearth Two", "Ember Queen", "Old Smokey", "Blue Comet", "Iron Duchess")
FOOD = ("leeks", "barley", "plums", "walnuts", "fennel", "smoked salt", "rye", "carrots", "thyme", "butter", "apples", "beans")


def text(rnd: random.Random, about: str, end: str = "") -> str:
    verbs, how = ("Stir", "Rinse", "Chop", "Roast", "Fold in", "Set aside", "Taste"), ("slowly", "twice", "by hand", "until soft", "off the heat")
    out, size = [], 0
    while size < LONG:
        s = f"{rnd.choice(verbs)} the {rnd.choice(FOOD)} {rnd.choice(how)} for {rnd.randint(2, 90)} minutes, as {rnd.choice(COOKS)} {about}. "
        out.append(s)
        size += len(s)
    return "".join(out)[:LONG - len(end)] + end


def batches(rnd: random.Random) -> str:
    """A log full of codes: many tokens for its length, so that the entry does not fit the model whole (262,144 tokens)."""
    out, size = [], 0
    while size < LONG:
        s = f"Batch {rnd.choice('KQXZV')}{rnd.randint(1, 9)}-{rnd.randint(100, 99999)}/{rnd.choice('abcdef')}{rnd.randint(10, 99)}, {rnd.choice(COOKS)}. "
        out.append(s)
        size += len(s)
    return "".join(out)[:LONG]


def build() -> dict:
    rnd = random.Random(20261229)
    ents, rels = [], []
    add = lambda i, label, name, props: ents.append({"eid": i, "label": label, "name": name, "properties": props})  # noqa: E731
    link = lambda t, a, b: rels.append({"rid": str(len(rels)), "label": t, "subj_id": a, "obj_id": b, "properties": {}})  # noqa: E731
    for n, c in enumerate(COOKS):
        add(f"CK{n + 1}", "Cook", c, {"town": rnd.choice(("Alder", "Birch Hill", "Corvane"))})
    for n, o in enumerate(OVENS):
        value = {"int": lambda: rnd.randint(20, 320), "bool": lambda: rnd.random() < .5, "str": lambda: rnd.choice(("left", "right", "none", "steel"))}
        add(f"OV{n + 1}", "Oven", o, {"maker": rnd.choice(("Tarn & Sons", "Kilnworks")), **{k: value[t]() for k, t in ZONES.items()}})
    for n, name in enumerate(f"{a} {b}" for a in A for b in B):
        p = {"year": rnd.randint(1900, 2020), "serves": rnd.randint(2, 40), "cuisine": rnd.choice(("coastal", "upland", "festive")),
             "ingredients": rnd.sample(FOOD, 4), "notes": f"Best with {rnd.choice(FOOD)}.", "history": f"First served in {rnd.choice(('Alder', 'Corvane'))}."}
        if name == "Harvest Stew":
            p |= {"year": 1987, "serves": 34, "notes": text(rnd, "notes", END), "history": batches(rnd)}
        add(f"RC{n + 1}", "Recipe", name, p)
        link("createdBy", f"RC{n + 1}", f"CK{rnd.randint(1, len(COOKS))}")
        link("bakedIn", f"RC{n + 1}", f"OV{rnd.randint(1, len(OVENS))}")
    return {"schema": {"name": "kitchen", "entities": [{"label": k, "description": None, "properties": v} for k, v in KINDS.items()],
                       "relations": [{"label": "createdBy", "subj_label": "Recipe", "obj_label": "Cook", "properties": {}},
                                     {"label": "bakedIn", "subj_label": "Recipe", "obj_label": "Oven", "properties": {}}]},
            "entities": ents, "relations": rels}


def questions(g: dict) -> list[dict]:
    """The eight questions with their known answers, read from the graph's own source."""
    by = {e["name"]: e for e in g["entities"]}
    to = lambda t: next(r["obj_id"] for r in g["relations"] if r["label"] == t and r["subj_id"] == by["Harvest Stew"]["eid"])  # noqa: E731
    v = lambda i, q, e, p: {"id": i, "question": q, "asks": "short", "entity": by[e]["eid"], "property": p, "gold": by[e]["properties"][p]}  # noqa: E731
    return [
        v("wide-1", "What is the high temperature of zone 37 of the oven Vulcan Nine?", "Vulcan Nine", "zone_37_high"),
        v("wide-2", "How many minutes is zone 12 of the oven Hearth Two set to?", "Hearth Two", "zone_12_minutes"),
        v("large-1", "In which year was the recipe Harvest Stew written?", "Harvest Stew", "year"),
        v("large-2", "How many people does the recipe Harvest Stew serve?", "Harvest Stew", "serves"),
        {"id": "link-1", "question": "Which cook created the recipe Harvest Stew?", "asks": "link", "gold": [to("createdBy")]},
        {"id": "link-2", "question": "Which oven is the recipe Harvest Stew baked in?", "asks": "link", "gold": [to("bakedIn")]},
        {"id": "long-1", "question": "What do the notes of the recipe Harvest Stew say?", "asks": "long", "entity": by["Harvest Stew"]["eid"], "property": "notes"},
        {"id": "long-2", "question": "What is the final secret in the notes of the recipe Harvest Stew?", "asks": "long",
         "entity": by["Harvest Stew"]["eid"], "property": "notes"}]


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    g = build()
    OUT.write_text(json.dumps(g, ensure_ascii=False))
    print({k: sum(e["label"] == k for e in g["entities"]) for k in KINDS}, len(g["relations"]), "links;", [(q["id"], q.get("gold")) for q in questions(g)])
