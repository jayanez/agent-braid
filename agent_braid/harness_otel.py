# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T006: pure converter from harness records to OTel GenAI spans (OTLP JSON).

Implements the mapping contract ``agent-braid-otel-genai/v0.1``
(``specs/086-harness-otel-telemetry/contracts/otel-genai-mapping.md``), pinned to
``otel-semconv-genai-v0.1.0``. The converter takes already-read records as arguments and
reads no file, network, environment or clock. Ids derive from record hashes, so the same
records give the same bytes. The serializer is allowlist-based for keys and values; any
other attribute is dropped and counted. Spans carry outcome classes only, never a score
or verdict, and every span carries ``agent_braid.execution_authorization = false``.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field, replace
from datetime import datetime
from fractions import Fraction
from hashlib import sha256
import json
import math
import re
from typing import Any, Callable, Mapping, Sequence

from . import host_registry

MAPPING_VERSION = "agent-braid-otel-genai/v0.1"
PIN_ID = "otel-semconv-genai-v0.1.0"
SCHEMA_URL = "https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev"
AGENT_NAME = "agent-braid-harness"
SCOPE_NAME = "agent-braid.harness"
SPAN_KIND_INTERNAL = 1
STATUS_ERROR = 2
NANOS = 10**9

GAPS = ("agent.id", "agent.version", "end_time", "host", "start_time")
OUTCOMES = ("correct", "incorrect", "ungraded", "not-completed", "not-attempted", "infra-error",
            "unobserved")
TERMINALS = ("completed", "failed", "interrupted", "refused", "unobserved")
END_BASES = ("observed", "reconciled", "open")
TOOL_NAMES = ("other",)  # v0.1: no tool-name field exists in the records (contract §4)
INFRA_SUBCLASSES = ("setup", "provider", "quota-stop", "runtime-crash", "verifier-crash", "config-drift")
ERROR_TYPES = {sub: "agent_braid.infra." + sub.replace("-", "_") for sub in INFRA_SUBCLASSES}
EVALUATION_OUTCOMES = ("correct", "incorrect", "ungraded", "not-completed", "not-attempted")
TRIAL_OUTCOMES = {"pass": "correct", "fail": "incorrect", "infra-error": "infra-error"}

_HEX = re.compile(r"[0-9a-f]{64}\Z")
_HASH = re.compile(r"sha256:[0-9a-f]{64}\Z")
_VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+-]{0,63}\Z")
_STARTED_AT = "%Y-%m-%dT%H:%M:%SZ"


class OtelError(ValueError):
    """Sanitized refusal carrying a fixed reason code only."""

    def __init__(self, reason: str = "invalid_record"):
        self.reason = reason
        super().__init__(reason)


def _require(condition: bool, reason: str = "invalid_record") -> None:
    if not condition:
        raise OtelError(reason)


# --- inputs -------------------------------------------------------------------------


@dataclass(frozen=True)
class JournalAttempt:
    """A SPEC-048 attempt: its ``start`` record (the anchor), its end record and observation."""

    attempt_id: str
    start: Mapping[str, Any]
    start_sha256: str
    end: Mapping[str, Any] | None = None
    observation: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class Evaluation:
    """The SPEC-049 report and registration fields the mapping reads."""

    registration_sha256: str
    profile_sha256: str
    arms: Mapping[str, str]
    cells: Sequence[Mapping[str, Any]]


@dataclass(frozen=True)
class TrialRecord:
    """A SPEC-082 trial record and the sha256 of its bytes."""

    record: Mapping[str, Any]
    sha256: str


@dataclass(frozen=True)
class Span:
    trace_id: str
    span_id: str
    parent_id: str | None
    name: str
    start: int
    end: int
    error: bool
    attributes: Mapping[str, Any] = field(default_factory=dict)
    gaps: frozenset = frozenset()


# --- allowlist ----------------------------------------------------------------------


def _count(value: Any) -> bool:
    return type(value) is int and value >= 0


def _hash(value: Any) -> bool:
    return type(value) is str and _HASH.match(value) is not None


def _one_of(values: Sequence[str]) -> Callable[[Any], bool]:
    return lambda value: type(value) is str and value in values


_SPAN_KEYS: Mapping[str, Callable[[Any], bool]] = {
    "gen_ai.operation.name": _one_of(("invoke_agent", "invoke_workflow", "execute_tool")),
    "gen_ai.agent.name": _one_of((AGENT_NAME,)),
    "gen_ai.agent.id": _hash,
    "gen_ai.agent.version": _hash,
    "gen_ai.tool.name": _one_of(TOOL_NAMES),
    "error.type": _one_of(tuple(ERROR_TYPES.values())),
    "agent_braid.host": _one_of((*host_registry.IDENTIFIERS, "unknown")),
    "agent_braid.outcome": _one_of(OUTCOMES),
    "agent_braid.terminal": _one_of(TERMINALS),
    "agent_braid.end_basis": _one_of(END_BASES),
    "agent_braid.manifest_sha256": _hash,
    "agent_braid.source_sha256": _hash,
    "agent_braid.tool.untimed_count": _count,
    "agent_braid.observation.loss_count": _count,
    "agent_braid.not_attempted_count": _count,
    "agent_braid.conformance_gaps": lambda v: (type(v) in (list, tuple) and len(v) > 0
                                               and all(type(g) is str and g in GAPS for g in v)),
    "agent_braid.execution_authorization": lambda v: v is False,
}
_RESOURCE_KEYS: Mapping[str, Callable[[Any], bool]] = {
    "service.name": _one_of(("agent-braid",)),
    "service.version": lambda v: type(v) is str and _VERSION.match(v) is not None,
    "agent_braid.otel.mapping_version": _one_of((MAPPING_VERSION,)),
    "agent_braid.otel.pin": _one_of((PIN_ID,)),
}


def _allowed(key: str, value: Any) -> bool:
    check = _SPAN_KEYS.get(key)
    return check is not None and check(value)


def _allowed_resource(key: str, value: Any) -> bool:
    check = _RESOURCE_KEYS.get(key)
    return check is not None and check(value)


# --- serialization ------------------------------------------------------------------


def _value(value: Any) -> dict:
    if type(value) is bool:
        return {"boolValue": value}
    if type(value) is int:
        return {"intValue": str(value)}
    if type(value) in (list, tuple):
        return {"arrayValue": {"values": [{"stringValue": item} for item in value]}}
    return {"stringValue": value}


def _attributes(items: Mapping[str, Any], allowed: Callable[[str, Any], bool]) -> tuple[list[dict], int]:
    kept = {key: value for key, value in items.items() if allowed(key, value)}
    dropped = len(items) - len(kept)
    if dropped:
        kept["agent_braid.otel.dropped_count"] = dropped
    return [{"key": key, "value": _value(kept[key])} for key in sorted(kept)], dropped


def _serialize(spans: Sequence[Span], service_version: str,
               resource: Mapping[str, Any] | None) -> tuple[bytes, int]:
    base = {"service.name": "agent-braid", "service.version": service_version,
            "agent_braid.otel.mapping_version": MAPPING_VERSION, "agent_braid.otel.pin": PIN_ID}
    resource_attributes, dropped = _attributes({**base, **(resource or {})}, _allowed_resource)
    out = []
    for span in sorted(spans, key=lambda s: (s.trace_id, s.start, s.span_id)):
        attributes, lost = _attributes(span.attributes, _allowed)
        dropped += lost
        item: dict[str, Any] = {"traceId": span.trace_id, "spanId": span.span_id}
        if span.parent_id is not None:
            item["parentSpanId"] = span.parent_id
        item.update(name=span.name, kind=SPAN_KIND_INTERNAL, startTimeUnixNano=str(span.start),
                    endTimeUnixNano=str(span.end), attributes=attributes)
        if span.error:
            item["status"] = {"code": STATUS_ERROR}
        out.append(item)
    document = {"resourceSpans": [{
        "resource": {"attributes": resource_attributes},
        "scopeSpans": [{"scope": {"name": SCOPE_NAME}, "spans": out}],
        "schemaUrl": SCHEMA_URL}]}
    return (json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n").encode(), dropped


def serialize(spans: Sequence[Span], *, service_version: str,
              resource: Mapping[str, Any] | None = None) -> bytes:
    """OTLP JSON for ``spans``; keys and values off the allowlist are dropped and counted."""
    return _serialize(spans, service_version, resource)[0]


def check_file(data: bytes) -> None:
    """Refuse a span file whose mapping version or pin is missing or unknown (REQ-002)."""
    try:
        groups = json.loads(data)["resourceSpans"]
        _require(type(groups) is list and len(groups) > 0, "invalid_file")
        for group in groups:
            pairs = [(a["key"], a["value"].get("stringValue")) for a in group["resource"]["attributes"]]
            found = dict(pairs)
            _require(len(found) == len(pairs), "invalid_file")
            version, pin = found.get("agent_braid.otel.mapping_version"), found.get("agent_braid.otel.pin")
            _require(version is not None, "mapping_version_missing")
            _require(version == MAPPING_VERSION, "mapping_version_unknown")
            _require(pin is not None, "pin_missing")
            _require(pin == PIN_ID and group.get("schemaUrl") == SCHEMA_URL, "pin_unknown")
    except OtelError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError):
        raise OtelError("invalid_file") from None


# --- input checks -------------------------------------------------------------------


def _is_hex(value: Any) -> bool:
    return type(value) is str and _HEX.match(value) is not None


def _nat(value: Any) -> bool:
    return type(value) is int and value >= 0


def _seconds(record: Mapping[str, Any], key: str) -> int | None:
    """Unix seconds as nanoseconds; absent is ``None``, malformed refuses."""
    value = record.get(key)
    if value is None:
        return None
    _require(_nat(value))
    return value * NANOS


def _started_at(value: Any) -> int | None:
    if value is None:
        return None
    _require(type(value) is str)
    try:
        return calendar.timegm(datetime.strptime(value, _STARTED_AT).timetuple()) * NANOS
    except ValueError:
        raise OtelError() from None


def _elapsed(value: Any) -> int | None:
    if value is None:
        return None
    _require(type(value) in (int, float) and math.isfinite(value) and value >= 0)
    return round(Fraction(str(value)) * NANOS)


def _terminal(value: Any) -> str:
    if value is None:
        return "unobserved"
    _require(value in TERMINALS)
    return value


def _loss_count(loss: Any) -> int | None:
    if loss is None:
        return None
    _require(type(loss) is dict)
    lists = [loss.get(key, []) for key in ("missingSeq", "duplicateSeq", "transportErrors")]
    malformed = loss.get("malformedEvents", 0)
    _require(all(type(item) is list for item in lists) and _nat(malformed))
    return sum(map(len, lists)) + malformed


def _untimed_tools(events: Any) -> int:
    if events is None:
        return 0
    _require(type(events) is list and all(type(e) is dict for e in events))
    return sum(1 for e in events if e.get("kind") == "tool")


def _unique(values: Sequence[Any]) -> None:
    _require(len(set(values)) == len(values), "duplicate_id")


# --- conversion ---------------------------------------------------------------------


def _digest(size: int, text: str) -> str:
    suffix = b""
    while True:
        value = sha256(text.encode() + suffix).digest()[:size]
        if any(value):
            return value.hex()
        suffix += b"\x00"


def _trace_id(root: str) -> str:
    return _digest(16, f"{MAPPING_VERSION}|{PIN_ID}|trace|{root}")


def _span_id(kind: str, source: str, number: int | None = None) -> str:
    tail = "" if number is None else f"|{number}"
    return _digest(8, f"{MAPPING_VERSION}|{PIN_ID}|{kind}|{source}{tail}")


def _agent_attributes(source: str, outcome: str) -> dict:
    return {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": AGENT_NAME,
            "agent_braid.host": "unknown", "agent_braid.outcome": outcome,
            "agent_braid.source_sha256": "sha256:" + source,
            "agent_braid.execution_authorization": False}


def _bindings(attempts: Sequence[JournalAttempt], evaluations: Sequence[Evaluation],
              report: dict) -> dict[str, tuple[Evaluation, Mapping[str, Any]]]:
    ids = {a.attempt_id for a in attempts}
    found: dict[str, tuple[Evaluation, Mapping[str, Any]]] = {}
    _unique([e.registration_sha256 for e in evaluations])
    for evaluation in evaluations:
        _require(_is_hex(evaluation.registration_sha256) and _is_hex(evaluation.profile_sha256)
                 and all(_is_hex(c) for c in evaluation.arms.values()))
        for cell in evaluation.cells:
            attempt_id, outcome = cell.get("attemptId"), cell.get("outcome")
            _require(outcome in EVALUATION_OUTCOMES and cell.get("arm") in evaluation.arms)
            if outcome == "not-attempted":
                _require(attempt_id not in ids)
                report["notAttemptedCells"] += 1
            elif attempt_id not in ids:
                report["unmatchedCells"] += 1
            else:
                _require(attempt_id not in found, "binding_ambiguous")
                found[attempt_id] = (evaluation, cell)
    return found


def _journal_span(attempt: JournalAttempt, binding: tuple[Evaluation, Mapping[str, Any]] | None,
                  report: dict) -> Span | None:
    _require(_is_hex(attempt.start_sha256) and attempt.start.get("attemptId", attempt.attempt_id)
             == attempt.attempt_id)
    evaluation = binding[0] if binding else None
    gaps = {"host"}
    attrs = _agent_attributes(attempt.start_sha256, "unobserved")
    if binding is not None:
        cell = binding[1]
        attrs["gen_ai.agent.id"] = "sha256:" + evaluation.profile_sha256
        attrs["gen_ai.agent.version"] = "sha256:" + evaluation.arms[cell["arm"]]
        attrs["agent_braid.outcome"] = cell["outcome"]
        report["boundAttempts"] += 1
    else:
        gaps |= {"agent.id", "agent.version"}
        report["unboundAttempts"] += 1
    manifest = attempt.start.get("manifestSha256")
    if manifest is not None:
        _require(_is_hex(manifest))
        attrs["agent_braid.manifest_sha256"] = "sha256:" + manifest
    observation = attempt.observation
    if observation is not None:
        _require(type(observation) is dict)
        untimed = _untimed_tools(observation.get("events"))
        loss = _loss_count(observation.get("loss"))
        if loss is not None:
            attrs["agent_braid.observation.loss_count"] = loss
    else:
        untimed = 0
    attrs["agent_braid.tool.untimed_count"] = untimed
    report["untimedToolEvents"] += untimed
    start = _seconds(attempt.start, "at")
    if start is None:
        report["gaps"]["start_time"] += 1
        return None
    end_record = attempt.end
    end = None
    if end_record is not None:
        _require(type(end_record) is dict and end_record.get("kind") in ("terminal", "reconciled"))
        end = _seconds(end_record, "at")
    if end is not None:
        _require(end >= start)
        attrs["agent_braid.end_basis"] = "observed" if end_record["kind"] == "terminal" else "reconciled"
        attrs["agent_braid.terminal"] = _terminal(end_record.get("state"))
    else:
        end = start
        attrs["agent_braid.end_basis"] = "open"
        gaps.add("end_time")
        attrs["agent_braid.terminal"] = _terminal((observation or {}).get("terminal"))
    root = evaluation.registration_sha256 if evaluation else attempt.start_sha256
    return Span(_trace_id(root), _span_id("invoke_agent", attempt.start_sha256), None,
                "invoke_agent " + AGENT_NAME, start, end, False, attrs, frozenset(gaps))


def _trial_spans(trial: TrialRecord, report: dict) -> list[Span]:
    _require(_is_hex(trial.sha256))
    attempts = trial.record.get("attempts")
    _require(type(attempts) is list and all(type(a) is dict for a in attempts))
    _unique([a.get("attempt") for a in attempts])
    if not attempts:
        report["notAttemptedTrials"] += 1
    spans = []
    for item in attempts:
        number, outcome = item.get("attempt"), item.get("outcome")
        _require(type(number) is int and 1 <= number <= 3 and outcome in TRIAL_OUTCOMES)
        error = outcome == "infra-error"
        attrs = _agent_attributes(trial.sha256, TRIAL_OUTCOMES[outcome])
        attrs["agent_braid.terminal"] = "unobserved"
        if error:
            _require(item.get("infraSubclass") in ERROR_TYPES)
            attrs["error.type"] = ERROR_TYPES[item["infraSubclass"]]
        gaps = {"host", "agent.id", "agent.version"}
        report["unboundAttempts"] += 1
        start = _started_at(item.get("startedAt"))
        elapsed = _elapsed(item.get("elapsedSeconds"))
        if start is None:
            report["gaps"]["start_time"] += 1
            continue
        if elapsed is None:
            attrs["agent_braid.end_basis"] = "open"
            gaps.add("end_time")
        else:
            attrs["agent_braid.end_basis"] = "observed"
        spans.append(Span(_trace_id(trial.sha256), _span_id("invoke_agent", trial.sha256, number), None,
                          "invoke_agent " + AGENT_NAME, start, start + (elapsed or 0), error, attrs,
                          frozenset(gaps)))
    return spans


def convert(*, journal_attempts: Sequence[JournalAttempt] = (), evaluations: Sequence[Evaluation] = (),
            trials: Sequence[TrialRecord] = (), service_version: str) -> tuple[bytes, dict]:
    """Derive spans from records; return the OTLP JSON bytes and a counts-only report."""
    report: dict[str, Any] = {
        "spans": {"invoke_workflow": 0, "invoke_agent": 0, "execute_tool": 0},
        "gaps": dict.fromkeys(GAPS, 0), "boundAttempts": 0, "unboundAttempts": 0,
        "untimedToolEvents": 0, "notAttemptedCells": 0, "unmatchedCells": 0,
        "notAttemptedTrials": 0, "workflowsWithoutTimedAttempts": 0}
    _unique([a.attempt_id for a in journal_attempts])
    _unique([a.start_sha256 for a in journal_attempts])
    _unique([t.sha256 for t in trials])
    bindings = _bindings(journal_attempts, evaluations, report)
    spans: list[Span] = []
    children: dict[str, list[Span]] = {}
    for attempt in journal_attempts:
        binding = bindings.get(attempt.attempt_id)
        span = _journal_span(attempt, binding, report)
        if span is None:
            continue
        if binding is None:
            spans.append(span)
        else:
            children.setdefault(binding[0].registration_sha256, []).append(span)
    for evaluation in evaluations:
        source = evaluation.registration_sha256
        kids = children.get(source, [])
        if not kids:
            report["workflowsWithoutTimedAttempts"] += 1
            continue
        workflow_id = _span_id("invoke_workflow", source)
        spans.extend(replace(k, parent_id=workflow_id) for k in kids)
        attrs = {"gen_ai.operation.name": "invoke_workflow", "gen_ai.agent.name": AGENT_NAME,
                 "gen_ai.agent.id": "sha256:" + evaluation.profile_sha256,
                 "agent_braid.source_sha256": "sha256:" + source,
                 "agent_braid.not_attempted_count":
                     sum(1 for c in evaluation.cells if c.get("outcome") == "not-attempted"),
                 "agent_braid.execution_authorization": False}
        spans.append(Span(_trace_id(source), workflow_id, None, "invoke_workflow " + AGENT_NAME,
                          min(k.start for k in kids), max(k.end for k in kids), False, attrs,
                          frozenset({"agent.version"})))
    for trial in trials:
        spans.extend(_trial_spans(trial, report))
    final = []
    for span in spans:
        attrs = dict(span.attributes)
        for gap in span.gaps:
            report["gaps"][gap] += 1
        if span.gaps:
            attrs["agent_braid.conformance_gaps"] = sorted(span.gaps)
        report["spans"][attrs["gen_ai.operation.name"]] += 1
        final.append(replace(span, attributes=attrs))
    data, dropped = _serialize(final, service_version, None)
    report.update(droppedAttributes=dropped, executionAuthorization=False)
    return data, report
