#!/usr/bin/env python3
"""The agent contract (Era 2, Step 3; plan v2 §4): one request, one envelope, every path.

A caller -- a person, a script, a parent agent, an MCP client -- sends an
:class:`AgentRequest` and gets back an :class:`AnswerEnvelope`. It never sees
the loop's internals unless it reads the run log. Every path that answers a
question (the deterministic fast path, the agent loop) returns this envelope,
and every envelope validates against :data:`ENVELOPE_SCHEMA`.

The four exits, as the operator described them:

| Situation | ``status`` | What the caller gets |
|---|---|---|
| enough information | ``answered`` (``partial`` if a ceiling was hit) | the exact sets, text, citations |
| not enough in the graph | ``insufficient`` | what was searched, found empty, and why |
| doesn't know where to go next | ``needs_clarification`` (interactive) else ``insufficient`` | the questions, or the open alternatives |
| not expressible with the tools | ``not_expressible`` | which part, and which operator is missing |

plus ``error`` for a run that broke. The cross-field rules (an answered
envelope has an answer, a paused one has a clarification, every other exit has
a reason) are enforced by the model validator and stated in the schema's
description, because JSON Schema alone cannot say them clearly.

pydantic v2 models: typed like the dataclasses elsewhere in the codebase, and
they give the JSON Schema for free. ``extra="forbid"`` everywhere, so a field
nobody defined cannot ride along unnoticed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

STATUSES = ("answered", "partial", "insufficient", "needs_clarification", "not_expressible", "error")
Status = Literal["answered", "partial", "insufficient", "needs_clarification", "not_expressible", "error"]
Path_ = Literal["fast", "loop"]
Mode = Literal["fast", "auto", "thorough"]

#: Keys whose values depend on the clock, not on what the run did. Comparisons of
#: two envelopes (the crash test, the recorded-answer regression) exclude them.
CLOCK_KEYS = ("seconds", "created", "ts", "checked_at")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- #
# The request
# --------------------------------------------------------------------------- #


class Budget(_Strict):
    """What a run may spend. The defaults are the setting the loop was measured with."""

    steps: int = Field(16, ge=1, le=50, description="model calls the loop may make")
    seconds: float = Field(600.0, gt=0, description="wall-clock budget for the whole run")


class Caller(_Strict):
    kind: Literal["person", "script", "agent", "mcp"] = "script"
    id: str | None = None


class AgentRequest(_Strict):
    question: str = Field(min_length=1)
    graph: str | list[str] = Field(description="a source key, or a list of them for federation")
    mode: Mode = "auto"
    interactive: bool = Field(False, description="may the run pause to ask the caller?")
    budget: Budget = Field(default_factory=Budget)
    caller: Caller = Field(default_factory=Caller)

    @property
    def graphs(self) -> list[str]:
        return [self.graph] if isinstance(self.graph, str) else list(self.graph)


# --------------------------------------------------------------------------- #
# The envelope
# --------------------------------------------------------------------------- #


class AnswerSet(_Strict):
    handle: str = Field(description="server-side handle, e.g. set:7")
    kind: str = Field(description="the node label the set holds")
    total: int = Field(ge=0, description="exact size of the set")
    complete: bool = Field(description="false when a ceiling cut the set short")
    ids: list[str] = Field(default_factory=list, description="every member's identifier")


class StatedValue(_Strict):
    """A property value the answer states, as read from the store (Step 11, P5)."""

    id: str
    property: str
    value: Any = None


class Answer(_Strict):
    text: str
    sets: list[AnswerSet] = Field(default_factory=list)
    values: list[StatedValue] = Field(default_factory=list, description="property values the answer states")


class CitationRef(_Strict):
    id: str
    source: str
    query_hash: str | None = None


class Confidence(_Strict):
    score: float | None = Field(None, ge=0.0, le=1.0)
    threshold: float | None = Field(None, ge=0.0, le=1.0)
    calibrated_on: str | None = None


class Trace(_Strict):
    steps: int = Field(0, ge=0, description="model calls made")
    tools: list[str] = Field(default_factory=list, description="tool names, in call order")
    served_model: str | None = Field(None, description="registry name and verified token id, e.g. minicpm47-35b/248046")
    seconds: float = Field(0.0, ge=0)
    repairs: int = Field(0, ge=0, description="logged reply repairs over the run")


class ClarifyOption(_Strict):
    label: str = Field(min_length=1)
    detail: str = ""
    id: str | None = Field(None, description="the entity's identifier, when the option is an entity")
    kind: str = Field("", description="the entity's node label")
    total: int | None = Field(None, ge=0, description="how many results this reading gives")


class ClarifyQuestion(_Strict):
    header: str = Field(min_length=1, max_length=40)
    question: str = Field(min_length=1)
    options: list[ClarifyOption] = Field(min_length=2, max_length=4)
    allow_all: bool = Field(False, description="may the caller choose every reading?")
    more: int = Field(0, ge=0, description="readings that are not shown as options")


class Clarification(_Strict):
    resume: str = Field(description="the run id to pass to resume()")
    questions: list[ClarifyQuestion] = Field(min_length=1, max_length=4)
    why: str = ""


class ClarifyAnswer(_Strict):
    """The caller's answer to one question: exactly one of ``choice``, ``all`` and ``text``."""

    question: int = Field(0, ge=0, description="position in clarification.questions, from 0")
    choice: str | None = Field(None, min_length=1, description="the chosen option's label, as shown")
    all: bool = Field(False, description="every reading, each listed separately")
    text: str | None = Field(None, description="an identifier, or the caller's own words")

    @model_validator(mode="after")
    def _one(self) -> "ClarifyAnswer":
        if (self.choice is not None) + self.all + (self.text is not None) != 1:
            raise ValueError("give exactly one of choice, all and text")
        if self.text is not None and not self.text.strip():
            raise ValueError("text is empty")
        return self


class Alternative(_Strict):
    """One reading of a question nobody could be asked about, with its complete result."""

    label: str = Field(min_length=1)
    id: str | None = None
    detail: str = ""
    likelier: bool = Field(False, description="favoured by weak evidence; not the answer")
    set: AnswerSet


class ReadingRef(_Strict):
    """One entity a shared name may mean."""

    id: str
    label: str = Field(min_length=1, description="its name and identifier, as shown")
    kind: str = ""
    detail: str = Field("", description="a line that tells it apart")
    total: int | None = Field(None, ge=0, description="how many results this reading gives")
    handles: list[str] = Field(default_factory=list, description=(
        "when every reading was given: the sets of the answer that belong to this one"))


class Interpretation(_Strict):
    """How a shared name the answer rests on was read (Step 12, A9)."""

    name: str = Field(min_length=1, description="the shared name, as looked up")
    chosen: ReadingRef | None = Field(None, description="null: every reading was given")
    by: Literal["identifier", "kind", "only_result", "link", "model", "caller", "every"] = Field(
        description="who or what decided; 'every': nothing did, and each reading's sets are given apart")
    reason: str = Field(min_length=1, description="one plain sentence")
    others: list[ReadingRef] = Field(default_factory=list)


class Notice(_Strict):
    """Something the run did to text before the model read it (Step 13, U6). Never quotes the text."""

    code: Literal["control_text"] = Field("control_text", description="marks that could pass for a model's own were made inert")
    source: str = Field(description="'question', or the tool whose result held it")
    call: str | None = Field(None, description="that tool call's id in the run log")
    kinds: list[str] = Field(description="which kinds of mark")
    count: int = Field(ge=1)


class PartRead(_Strict):
    property: str
    shown: int = Field(ge=0, description="how much of the value the model read, from its start")
    of: int = Field(ge=1, description="how long the value is")
    unit: Literal["characters", "items"]


class ShortenedNotice(_Strict):
    """One look at an entity whose longest values the model read only the start of (T7)."""

    code: Literal["shortened"] = Field(description="the entity's values were too long to be read whole")
    source: str = Field(description="the tool whose result was shortened")
    call: str = Field(description="that tool call's id in the run log")
    entity: str = Field(description="the entity's identifier")
    parts: list[PartRead] = Field(min_length=1)
    text: str = Field(min_length=1, description="the same in one plain sentence")


class AnswerEnvelope(_Strict):
    """What every path returns. See the module docstring for the four exits."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"description": (
            "Rules beyond the field types: status answered|partial requires answer; "
            "status needs_clarification requires clarification (and no other status may carry one); "
            "status insufficient|not_expressible|error requires reason; "
            "alternatives only with status insufficient."
        )},
    )

    run_id: str
    status: Status
    path: Path_
    answer: Answer | None = None
    citations: list[CitationRef] = Field(default_factory=list)
    confidence: Confidence | None = None
    trace: Trace = Field(default_factory=Trace)
    clarification: Clarification | None = None
    reason: str | None = None
    related: list[AnswerSet] = Field(default_factory=list, description=(
        "with status insufficient: sets the run reached by another route than the one asked; not the answer"))
    interpretations: list[Interpretation] = Field(default_factory=list, description=(
        "one per shared name the answer rests on: the reading taken, who decided, why, and the others"))
    alternatives: list[Alternative] = Field(default_factory=list, description=(
        "with status insufficient: one per reading of an ambiguous question, each with its whole result"))
    notices: list[Notice | ShortenedNotice] = Field(default_factory=list, description=(
        "text the run made inert before the model read it (text from the graph is data, whether or not it is listed), and "
        "values the model read only the start of"))

    @model_validator(mode="after")
    def _exits(self) -> "AnswerEnvelope":
        if self.status in ("answered", "partial") and self.answer is None:
            raise ValueError(f"status {self.status} requires an answer")
        if (self.status == "needs_clarification") != (self.clarification is not None):
            raise ValueError("clarification is set exactly when status is needs_clarification")
        if self.status in ("insufficient", "not_expressible", "error") and not self.reason:
            raise ValueError(f"status {self.status} requires a reason")
        if self.alternatives and self.status != "insufficient":
            raise ValueError("alternatives are given only with status insufficient")
        if self.clarification is not None and self.clarification.resume != self.run_id:
            raise ValueError("clarification.resume must be this run's id")
        return self

    def comparable(self) -> dict[str, Any]:
        """The envelope as a dict without clock keys, for byte-level comparison."""
        return strip_clock(self.model_dump(mode="json"))


def strip_clock(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: strip_clock(v) for k, v in obj.items() if k not in CLOCK_KEYS}
    if isinstance(obj, list):
        return [strip_clock(v) for v in obj]
    return obj


def validate_envelope(data: dict[str, Any]) -> AnswerEnvelope:
    """Validate a dict (from JSON, an API, a log) as an envelope. Raises on failure."""
    return AnswerEnvelope.model_validate(data)


def sets_from_evidence(evidence: Any, store: Any = None) -> list[AnswerSet]:
    """One set per specialist result that returned records (Era 2 Step 5).

    Each set holds every distinct primary id the result returned -- the full
    result, not what the composer chose to list -- and is stored under a handle
    when a :class:`~utils.agent.handles.HandleStore` is given. A result cut at
    the row ceiling is ``complete=False``, and its ``total`` is then a lower
    bound (the ids retrieved), never presented as the true size.
    """
    from collections import Counter

    results = getattr(evidence, "results", None)
    if results is None and isinstance(evidence, dict):
        results = evidence.get("results") or []
    out: list[AnswerSet] = []
    for i, r in enumerate(results or []):
        records = getattr(r, "records", None) or []
        ids = list(dict.fromkeys(str(x.primary_id) for x in records if getattr(x, "primary_id", None)))
        if not ids:
            continue
        kind = Counter(getattr(x, "label", "") or "" for x in records).most_common(1)[0][0] or "unknown"
        complete = not any(getattr(t, "step", None) == "ceiling" for t in getattr(r, "traces", None) or [])
        handle = f"result:{getattr(getattr(r, 'task', None), 'sub_question_id', None) or i + 1}"
        if store is not None:
            handle = store.put(kind, ids, total=len(ids), complete=complete, query=getattr(r, "query", "") or "",
                               origin={"path": "fast", "sub_question_id": handle[7:]}).handle
        out.append(AnswerSet(handle=handle, kind=kind, total=len(ids), complete=complete, ids=sorted(ids)))
    return out


def envelope_from_synthesis(answer: Any, run_id: str, *, served_model: str | None = None,
                            seconds: float = 0.0, evidence: Any = None, store: Any = None) -> AnswerEnvelope:
    """The fast path's envelope: today's pipeline answer (``SynthesizedAnswer`` or its dict).

    Only claims the verifier supported are shown (a dict without verdicts, as in
    the recorded answers, is taken as already rendered). With ``evidence``, the
    answer carries the full result sets (:func:`sets_from_evidence`), stored as
    handles when ``store`` is given, and an answer resting on a cut set is
    ``partial``. Without it (the recorded answers), ``answer.sets`` is empty and
    the claims' citations carry the identifiers.
    """
    d = answer.to_dict() if hasattr(answer, "to_dict") else dict(answer)
    claims = [c for c in d.get("claims") or []
              if not isinstance(c.get("verdict"), dict) or c["verdict"].get("supported", True)]
    seen: set[tuple[str, str]] = set()
    cites = []
    for c in claims:
        for ref in c.get("citations") or []:
            key = (str(ref.get("primary_id") or ""), str(ref.get("source") or ""))
            if key[0] and key not in seen:
                seen.add(key)
                cites.append(CitationRef(id=key[0], source=key[1]))
    trace = Trace(steps=0, served_model=served_model, seconds=seconds)
    sets = sets_from_evidence(evidence, store) if evidence is not None else []
    if claims:
        text = (d.get("narrative") or d.get("headline") or " ".join(c.get("text", "") for c in claims)).strip()
        status = "partial" if any(not s.complete for s in sets) else "answered"
        return AnswerEnvelope(run_id=run_id, status=status, path="fast",
                              answer=Answer(text=text or claims[0].get("text", ""), sets=sets),
                              citations=cites, trace=trace)
    statements = [a.get("statement", "") for a in d.get("abstentions") or [] if a.get("statement")]
    reason = "; ".join(statements) or d.get("fallback_reason") or "no verified claims"
    return AnswerEnvelope(run_id=run_id, status="insufficient", path="fast", trace=trace, reason=reason)


ENVELOPE_SCHEMA: dict[str, Any] = AnswerEnvelope.model_json_schema()
REQUEST_SCHEMA: dict[str, Any] = AgentRequest.model_json_schema()
SCHEMA_DIR = Path(__file__).with_name("schemas")


def write_schemas(directory: Path = SCHEMA_DIR) -> list[Path]:
    """Write the JSON Schemas a non-Python caller reads. A test keeps them current."""
    directory.mkdir(parents=True, exist_ok=True)
    out = []
    for name, schema in (("envelope", ENVELOPE_SCHEMA), ("request", REQUEST_SCHEMA)):
        p = directory / f"{name}.schema.json"
        p.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
        out.append(p)
    return out


__all__ = [
    "CLOCK_KEYS",
    "ENVELOPE_SCHEMA",
    "REQUEST_SCHEMA",
    "STATUSES",
    "AgentRequest",
    "Alternative",
    "Answer",
    "AnswerEnvelope",
    "AnswerSet",
    "Budget",
    "Caller",
    "CitationRef",
    "Clarification",
    "ClarifyAnswer",
    "Interpretation",
    "Notice",
    "PartRead",
    "ShortenedNotice",
    "ReadingRef",
    "ClarifyOption",
    "ClarifyQuestion",
    "Confidence",
    "StatedValue",
    "Trace",
    "envelope_from_synthesis",
    "sets_from_evidence",
    "strip_clock",
    "validate_envelope",
    "write_schemas",
]
