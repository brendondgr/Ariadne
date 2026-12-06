#!/usr/bin/env python3
"""Declared canonical join keys for cross-source planning.

The planner may only propose a cross-source join on a **declared, canonical**
key that is actually present in both source cards. If the key is not declared,
or the required labels/edges are absent from either card, the planner does not
invent a join — it marks the cross-source part unsupported (briefing §1.2).

The single declared bridge for the demonstration sources is the ATT&CK
technique id: a CAPEC ``AttackPattern`` ``MAPS_TO`` a ``TaxonomyEntry`` whose
``entry_id`` (taxonomy ``ATTACK``, e.g. ``1574.010``) corresponds to an ATT&CK
``Technique``/``SubTechnique`` ``attack_id`` (``T1574.010``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .edge_correspondence import SOURCE_DATASET, TARGET_DATASET, mapped_edges

if TYPE_CHECKING:  # avoid an import cycle; cards imports nothing from here
    from .cards import SourceCardView


@dataclass(frozen=True)
class JoinKeyEndpoint:
    """How one source exposes the canonical join key."""

    dataset: str
    labels: tuple[str, ...]  # any of these labels carries the key
    property: str            # the property holding the key value
    via_edge: str | None = None  # edge that must exist to reach the key
    note: str = ""
    # Edge types whose *type* corresponds to the key, for a source that carries
    # the key nowhere in its data. ATT&CK and CAPEC bridge on a shared string:
    # both graphs contain the technique id and the planner compares values it
    # read out of them. An identity graph contains no ATT&CK identifier at all,
    # so there is nothing to compare -- the correspondence is that a `DC_SYNC`
    # edge *is* T1003.006, which is declared in ``edge_correspondence`` and
    # derivable from neither graph. An endpoint with ``edges`` is present when
    # the card declares any of them, and produces key values rather than
    # carrying them.
    edges: tuple[str, ...] = ()
    #: How this side writes the key: the shared value with ``prefix`` in front ("T" + "1574.010").
    prefix: str = ""
    #: Property values a node must also hold to carry the key (which taxonomy an entry belongs to).
    where: tuple[tuple[str, str], ...] = ()

    @property
    def produces(self) -> bool:
        """Does this endpoint *derive* key values rather than store them?

        Either by walking a mapping edge to reach them (CAPEC's ``MAPS_TO``) or
        by holding an edge whose type corresponds to one (identity's
        ``DC_SYNC``). The consumer is the endpoint whose records natively carry
        the key, and it is seeded with what the producer yields.
        """
        return bool(self.via_edge) or bool(self.edges)


@dataclass(frozen=True)
class JoinKey:
    """A declared canonical join key bridging two sources."""

    name: str
    description: str
    endpoints: tuple[JoinKeyEndpoint, JoinKeyEndpoint]

    def endpoint_for(self, dataset: str) -> JoinKeyEndpoint | None:
        for endpoint in self.endpoints:
            if endpoint.dataset == dataset:
                return endpoint
        return None


# The full registry of canonical join keys. Adding a new cross-source bridge is
# a deliberate, reviewed edit here — never something the planner fabricates.
CANONICAL_JOIN_KEYS: tuple[JoinKey, ...] = (
    JoinKey(
        name="attack-technique-id",
        description=(
            "ATT&CK technique id bridges CAPEC and ATT&CK: CAPEC AttackPattern "
            "-[MAPS_TO]-> TaxonomyEntry(taxonomy_name=ATTACK).entry_id  <->  ATT&CK "
            "Technique/SubTechnique.attack_id (with the 'T' prefix)."
        ),
        endpoints=(
            JoinKeyEndpoint(
                dataset="capec",
                labels=("TaxonomyEntry",),
                property="entry_id",
                via_edge="MAPS_TO",
                note="taxonomy_name == 'ATTACK'; entry_id form '####[.###]'",
                where=(("taxonomy_name", "ATTACK"),),
            ),
            JoinKeyEndpoint(
                dataset="attack",
                labels=("Technique", "SubTechnique"),
                property="attack_id",
                via_edge=None,
                note="attack_id form 'T####[.###]'",
                prefix="T",
            ),
        ),
    ),
    JoinKey(
        name="identity-edge-technique",
        description=(
            "An identity edge type corresponds to an ATT&CK technique: the "
            "customer's DC_SYNC edge is T1003.006, WRITE_GP_LINK is T1484.001. "
            "Unlike attack-technique-id this is NOT a value join — the identity "
            "graph contains no ATT&CK identifier anywhere — so the mapping is "
            "authored and declared in utils.planner.edge_correspondence, never "
            "inferred from either graph."
        ),
        endpoints=(
            JoinKeyEndpoint(
                dataset=SOURCE_DATASET,
                labels=(),
                property="",
                edges=tuple(sorted(mapped_edges())),
                note=(
                    "the edge TYPE is the key; a partial right contributes "
                    "nothing alone (see produced_technique_ids)"
                ),
            ),
            JoinKeyEndpoint(
                dataset=TARGET_DATASET,
                labels=("Technique", "SubTechnique"),
                property="attack_id",
                via_edge=None,
                note="attack_id form 'T####[.###]'",
            ),
        ),
    ),
)


def value_keys_between(a: str, b: str) -> list[JoinKey]:
    """The declared keys that join datasets ``a`` and ``b`` by a stored value on both sides."""
    out = []
    for key in CANONICAL_JOIN_KEYS:
        ea, eb = key.endpoint_for(a), key.endpoint_for(b)
        if a != b and ea is not None and eb is not None and ea.property and eb.property:
            out.append(key)
    return out


def is_declared(name: str) -> bool:
    """Return True when ``name`` is a declared canonical join key."""
    return any(key.name == name for key in CANONICAL_JOIN_KEYS)


def get_join_key(name: str) -> JoinKey | None:
    """Return the declared join key by name, or None."""
    for key in CANONICAL_JOIN_KEYS:
        if key.name == name:
            return key
    return None


def _endpoint_present(endpoint: JoinKeyEndpoint, card: "SourceCardView") -> bool:
    """A card carries the key when it has one of the labels and (if required)
    the bridging edge in its introspected structure.

    An endpoint declared by ``edges`` is label-agnostic: the correspondence is
    to the edge *type*, which any labelled pair may connect, so requiring a
    label as well would exclude perfectly valid anchors. It is present when the
    card declares at least one of the edges — checked against the card's
    introspected relationship types, so a correspondence declared for an edge
    this customer does not have simply does not bind.
    """
    if card.dataset != endpoint.dataset:
        return False
    if endpoint.edges:
        return any(card.has_relationship(edge) for edge in endpoint.edges)
    if not any(card.has_label(label) for label in endpoint.labels):
        return False
    if endpoint.via_edge is not None and not card.has_relationship(endpoint.via_edge):
        return False
    return True


def resolve_join_key(card_a: "SourceCardView", card_b: "SourceCardView") -> JoinKey | None:
    """Return a declared join key bindable across both cards, else None.

    The key binds only when the two cards are **distinct** sources that together
    cover both of the key's endpoints, and each card exposes its endpoint's
    required labels and bridging edge in the cards' **introspected** structure.
    An undeclared, same-dataset, or half-present key returns None so the planner
    marks the join unsupported.
    """
    if card_a.dataset == card_b.dataset:
        return None
    for key in CANONICAL_JOIN_KEYS:
        datasets = {endpoint.dataset for endpoint in key.endpoints}
        if datasets != {card_a.dataset, card_b.dataset}:
            continue
        ep_a = key.endpoint_for(card_a.dataset)
        ep_b = key.endpoint_for(card_b.dataset)
        if ep_a is None or ep_b is None:
            continue
        if _endpoint_present(ep_a, card_a) and _endpoint_present(ep_b, card_b):
            return key
    return None
