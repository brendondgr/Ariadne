#!/usr/bin/env python3
"""A graph's registration file: the only thing a person writes to bring a graph in."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from utils.kg_builder.external import DATASET

#: Ports of stores that hold something else. A registration that names one is refused before any write.
FORBIDDEN_PORTS = frozenset({"5456", "6455", "5458", "5459", "8766", "5470", "6470"})
GROUPS = ("unseen", "schema-seen", "format-seen", "shape", "seen")
_FIELDS = {"name", "group", "source", "stores", "licence", "publish"}
#: ``memory: large`` for a graph that runs alone. ``split_as``: use the probe/reserve halves of the graph
#: of that name, whose ids this one shares. ``probes_from``: ask this graph the questions of that one.
#: ``held_out: true``: a graph kept closed for Step 15. Nothing of it is read until HELD_OUT_SWITCH is "open".
_OPTIONAL = {"memory", "split_as", "probes_from", "held_out"}
HELD_OUT_SWITCH = "ARIADNE_STEP15_HELD_OUT"


class RegistrationError(ValueError):
    pass


@dataclass(frozen=True)
class Registration:
    name: str
    group: str
    source_format: str
    source_location: str
    neo4j: str
    gremlin: str
    licence: str
    publish: bool
    memory: str = "normal"
    split_as: str | None = None
    probes_from: str | None = None
    held_out: bool = False


def parse(raw: Any) -> Registration:
    if not isinstance(raw, dict) or set(raw) - _OPTIONAL != _FIELDS:
        got = sorted(raw) if isinstance(raw, dict) else type(raw).__name__
        raise RegistrationError(f"a registration has these fields: {sorted(_FIELDS)}, and may have {sorted(_OPTIONAL)}; "
                                f"got {got}")
    if not DATASET.match(str(raw["name"])) or raw["name"].startswith("tmp-") \
            or raw["name"] in ("attack", "capec", "merged", "identity"):
        raise RegistrationError(f"name: {raw['name']!r} is not free, or not lower-case letters, digits and hyphens")
    if raw["group"] not in GROUPS:
        raise RegistrationError(f"group: one of {GROUPS}")
    if not isinstance(raw["publish"], bool):
        raise RegistrationError("publish: true or false")
    if raw.get("memory", "normal") not in ("normal", "large"):
        raise RegistrationError("memory: normal or large")
    if not isinstance(raw.get("held_out", False), bool):
        raise RegistrationError("held_out: true or false")
    src, stores = raw["source"], raw["stores"]
    if not isinstance(src, dict) or set(src) != {"format", "location"}:
        raise RegistrationError("source: has exactly format and location")
    if not isinstance(stores, dict) or set(stores) != {"neo4j", "gremlin"}:
        raise RegistrationError("stores: has exactly neo4j and gremlin")
    for uri in stores.values():
        port = re.search(r":(\d+)(?:/|$)", str(uri))
        if port is None or port.group(1) in FORBIDDEN_PORTS:
            raise RegistrationError(f"stores: {uri!r} has no port, or is a store that holds something else")
    return Registration(raw["name"], raw["group"], str(src["format"]), str(src["location"]), str(stores["neo4j"]),
                        str(stores["gremlin"]), str(raw["licence"]), raw["publish"],
                        **{k: raw[k] if k == "held_out" else str(raw[k]) for k in _OPTIONAL if k in raw})


def load(path: str | Path, *, listing: bool = False) -> Registration:
    """The registration in ``path``. One that is held out is refused; ``listing`` only names it in a report."""
    reg = parse(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    if Path(path).stem != reg.name:
        raise RegistrationError(f"the file is named {Path(path).stem!r} and the graph {reg.name!r}")
    if reg.held_out and not listing and os.environ.get(HELD_OUT_SWITCH) != "open":
        raise RegistrationError(f"{reg.name} is held out for Step 15 and stays closed: no restore, no schema, no card, "
                                "no counts")
    return reg
