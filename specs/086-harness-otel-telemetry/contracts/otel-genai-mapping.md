# Mapping contract `agent-braid-otel-genai/v0.1`

**Status:** draft for SPEC-086 T005, unreleased. Normative for the T006 converter and
the T010 tests. Decided by [ADR 0047](../../../docs/adr/0047-harness-otel-genai-output-and-export.md)
(Proposed). Nothing here authorizes code, emission or export;
`executionAuthorization` stays false.

## 1. Pin and version

- Mapping version: `agent-braid-otel-genai/v0.1`.
- Convention pin: `otel-semconv-genai-v0.1.0`, as recorded in
  [`source-pins.json`](../source-pins.json): `open-telemetry/semantic-conventions-genai`
  tag v0.1.0, commit `d0e74ba6c48bcc4ded473b1828a8212f06b23753`, schema URL
  `https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev`, Apache-2.0.
- Every span file carries, as resource attributes, `agent_braid.otel.mapping_version`
  and `agent_braid.otel.pin`, and as `resourceSpans[].schemaUrl` the pinned schema URL.
- A reader refuses a file with one fixed reason code, checked in this order:
  `mapping_version_missing`, `mapping_version_unknown`, `pin_missing`, `pin_unknown`
  (a pin id, or a schema URL, other than the one above). No partial read.

## 2. Inputs (verified on develop, 2026-12-01)

| Source | Module | Fields the mapping reads |
|---|---|---|
| Journal (SPEC-048) | `agent_braid/harness_journal.py`, format `braid-harness-journal/v0.1` | `attemptId`, `kind` (`start`, `checkpoint`, `terminal`, `reconciled`), `at` (integer Unix seconds), `manifestSha256`, `state`, `outcome` (reconciled only), sha256 of the `start` record bytes |
| Observation (SPEC-048) | `agent_braid/harness_observation.py`, format `braid-harness-observation/v0.1` | `attemptId`, `events[].kind`, `terminal`, `loss` |
| Evaluation (SPEC-049) | `agent_braid/harness_evaluation.py` | registration `profileSha256`, `arms.<arm>.candidateSha256`; report `registrationSha256`, `rows[].attemptId`, `rows[].arm`, `rows[].outcome` |
| Trial record (SPEC-082) | `schemas/0.3.0-experimental/harness-trial-record.schema.json`, `agent_braid/harness_trials.py` | `trialId`, attempt `attempt` number, `outcome`, `infraSubclass`, `startedAt`, `elapsedSeconds`, sha256 of the trial record bytes |

No other field is read. Free-text, path, argument, message and artifact fields are
never read (REQ-004).

**Span source and precedence.** An agent span has exactly one source, its *anchor*:
the journal `start` record for a SPEC-048 attempt, or the pair (trial record, attempt
number) for a SPEC-082 attempt. `agent_braid.source_sha256` is the anchor's sha256
(the trial record sha256 for a trial attempt). A SPEC-082 trial attempt and a journal
attempt are never merged: they come from different producers (SPEC-084 and the
SPEC-048 laboratory) and each yields its own span. The workflow span's source is the
evaluation report (`registrationSha256`).

**Binding.** A journal attempt is bound when exactly one `rows[]` entry of a supplied
evaluation report has `attemptId` equal to its `attemptId`; then `gen_ai.agent.id`
comes from the report's registration `profileSha256` and `gen_ai.agent.version` from
`arms[rows[].arm].candidateSha256`. Zero matches: unbound (gaps `agent.id`,
`agent.version`). More than one match: the conversion refuses with
`binding_ambiguous`. SPEC-082 trial records carry no registration or candidate field,
so trial attempts are always unbound in v0.1.

## 3. Span model

| Span | `gen_ai.operation.name` | Span name | One per | Parent |
|---|---|---|---|---|
| Workflow | `invoke_workflow` | `invoke_workflow agent-braid-harness` | SPEC-049 evaluation report (`registrationSha256`) | none |
| Agent | `invoke_agent` | `invoke_agent agent-braid-harness` | journal attempt or SPEC-082 trial attempt | the workflow span when an evaluation binds the attempt, else none |
| Tool | `execute_tool` | `execute_tool <gen_ai.tool.name>` | tool event with a recorded start and end time | its agent span |

At the pinned revision the workflow is an `invoke_agent`-kind internal span with
operation name `invoke_workflow` (v0.1.0 CHANGELOG); the converter follows that. Span
kind is `INTERNAL` for all three.

At the pin, the in-process `invoke_agent` span table lists `gen_ai.agent.name` but not
`gen_ai.agent.id` or `gen_ai.agent.version`, which the conventions define on the
remote and create-agent spans. v0.1 emits both on the agent and workflow spans as
registry attributes by decision (OD-3, ADR 0047); a T010 conformance check treats
them as recommended-elsewhere, not as a violation.

**Untimed events.** Observation events carry no recorded time today (T002 finding
S86-006), so v0.1 emits no `execute_tool` span from them. Each untimed `tool` event is
counted on its agent span in `agent_braid.tool.untimed_count`. Times are never
interpolated or taken from `observedAt`.

## 4. Attribute allowlist, sources and gaps

Only the keys below are serialized. Any other attribute, event, link or resource key is
dropped and counted in `agent_braid.otel.dropped_count` on the same span (or on the
resource for resource keys). No span event is emitted in v0.1.

### Resource

| Key | Value | Source |
|---|---|---|
| `service.name` | `agent-braid` (closed) | constant |
| `service.version` | the Agent Braid package version string | converter input argument |
| `agent_braid.otel.mapping_version` | `agent-braid-otel-genai/v0.1` (closed) | constant |
| `agent_braid.otel.pin` | `otel-semconv-genai-v0.1.0` (closed) | constant |
| `agent_braid.otel.dropped_count` | int | serializer |

No `host.*`, `process.*`, `os.*`, `user.*` or `telemetry.sdk.*` key.

### Span attributes

| Key | Spans | Value | Source | When the source is absent |
|---|---|---|---|---|
| `gen_ai.operation.name` | all | closed, §3 | span kind | never absent |
| `gen_ai.agent.name` | workflow, agent | `agent-braid-harness` (closed) | constant (OD-3) | never absent |
| `gen_ai.agent.id` | workflow, agent | `sha256:<hex>` of `profileSha256` | SPEC-049 registration binding the attempt | omitted; gap `agent.id` |
| `gen_ai.agent.version` | workflow, agent | `sha256:<hex>` of the candidate | `arms.*.candidateSha256` of the binding registration | omitted; gap `agent.version` (OQ-3, no substitute; `manifestSha256` is never used) |
| `gen_ai.tool.name` | tool | closed tool list, else `other` | none in v0.1 (no tool-name field exists) | `other` |
| `error.type` | agent | closed, §5 | SPEC-082 `infraSubclass` | omitted (not an infra error) |
| `agent_braid.host` | agent | `host_registry.IDENTIFIERS` value or `unknown` | `host_registry.normalize` of a recorded host field; none of the §2 records carries one today | `unknown`; gap `host` (always in v0.1) |
| `agent_braid.outcome` | agent | closed, §5 | §5 table | `unobserved` |
| `agent_braid.terminal` | agent | `completed`, `failed`, `interrupted`, `refused`, `unobserved` | journal end `state`, else observation `terminal` | `unobserved` |
| `agent_braid.end_basis` | agent | `observed`, `reconciled`, `open` | journal end record `kind` | `open` (no end time, span end = start, gap `end_time`) |
| `agent_braid.manifest_sha256` | agent | `sha256:<hex>` | journal `manifestSha256` | omitted |
| `agent_braid.source_sha256` | all | `sha256:<hex>` of the source record bytes | source record | never absent |
| `agent_braid.tool.untimed_count` | agent | int | observation events with `kind == tool` | 0 |
| `agent_braid.observation.loss_count` | agent | int: `len(missingSeq) + len(duplicateSeq) + malformedEvents + len(transportErrors)` (`terminalEvents` excluded) | observation `loss` | omitted |
| `agent_braid.not_attempted_count` | workflow | int | report cells with outcome `not-attempted` | 0 |
| `agent_braid.conformance_gaps` | all | sorted list of closed gap names | converter | empty list omitted |
| `agent_braid.otel.dropped_count` | all | int | serializer | 0 omitted |
| `agent_braid.execution_authorization` | all | `false` | constant (REQ-013) | never absent |

Closed gap names: `agent.id`, `agent.version`, `host`, `end_time`, `start_time`.
Closed tool list in v0.1: empty. Observation tool events carry no standard tool-name
field, so every tool name is `other` until a reviewed mapping version adds names.
Times: span start is the journal `start` record `at` (or SPEC-082 `startedAt`); end is
the journal end record `at` (or `startedAt + elapsedSeconds`). `at` is integer Unix
seconds, times 10^9. `startedAt` is the schema's `YYYY-MM-DDTHH:MM:SSZ` UTC string,
parsed exactly to Unix seconds, times 10^9. `elapsedSeconds` is converted with
`round(Fraction(str(value)) * 10**9)` (half to even); a `null` `elapsedSeconds` means
no end: `end_basis` `open`, end = start, gap `end_time`. Missing start: no span,
the attempt is counted as a `start_time` gap in the conversion report.

No `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.*`, any
`gen_ai.input.*`, `gen_ai.output.*`, `gen_ai.system_instructions`,
`gen_ai.tool.definitions`, `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result` or
`gen_ai.evaluation.*` key is emitted in v0.1. Missing provider fields are a known
conformance gap of offline fixtures (spec, Risks).

## 5. Outcome classes and span status

A task failure is not a span error. Only an infrastructure error sets status ERROR.
Spans carry no score and no verdict.

| Source value | `agent_braid.outcome` | Status | `error.type` |
|---|---|---|---|
| SPEC-049 `correct` | `correct` | UNSET | — |
| SPEC-049 `incorrect` | `incorrect` | UNSET | — |
| SPEC-049 `ungraded` | `ungraded` | UNSET | — |
| SPEC-049 `not-completed` | `not-completed` | UNSET | — |
| SPEC-049 `not-attempted` | `not-attempted` (no agent span; counted on the workflow span) | — | — |
| SPEC-082 attempt `pass` | `correct` | UNSET | — |
| SPEC-082 attempt `fail` | `incorrect` | UNSET | — |
| SPEC-082 `infra-error` / `setup` | `infra-error` | ERROR | `agent_braid.infra.setup` |
| SPEC-082 `infra-error` / `provider` | `infra-error` | ERROR | `agent_braid.infra.provider` |
| SPEC-082 `infra-error` / `quota-stop` | `infra-error` | ERROR | `agent_braid.infra.quota_stop` |
| SPEC-082 `infra-error` / `runtime-crash` | `infra-error` | ERROR | `agent_braid.infra.runtime_crash` |
| SPEC-082 `infra-error` / `verifier-crash` | `infra-error` | ERROR | `agent_braid.infra.verifier_crash` |
| SPEC-082 `infra-error` / `config-drift` | `infra-error` | ERROR | `agent_braid.infra.config_drift` |
| SPEC-082 trial `not-attempted` | `not-attempted` (no agent span) | — | — |
| Journal `reconciled`, outcome `unknown` (SPEC-083 "interrupted") | `unobserved` | UNSET | — |
| no outcome in any source | `unobserved` | UNSET | — |

Closed `agent_braid.outcome` values: `correct`, `incorrect`, `ungraded`,
`not-completed`, `not-attempted`, `infra-error`, `unobserved`. The SPEC-083 missing
outcomes (ungraded, not attempted, interrupted) stay distinct classes; the span never
resolves them into a failure or a success. Status description is never set.

**Precedence for `agent_braid.outcome`.** For a SPEC-082 attempt: its own `outcome`
and `infraSubclass` only. For a journal attempt: the bound evaluation cell `outcome`
when bound; otherwise `unobserved` (a journal `terminal` state or a reconciled
`unknown` is not an outcome; it goes to `agent_braid.terminal`). A reconciled
record's outcome `unknown` never overrides a cell outcome; the two stay in their own
attributes.

## 6. Identifiers

- `traceId` = first 16 bytes of `sha256("agent-braid-otel-genai/v0.1|otel-semconv-genai-v0.1.0|trace|" + root)`,
  where `root` is the workflow's `registrationSha256`, or the agent span's source
  record sha256 when no evaluation binds it.
- `spanId` = first 8 bytes of `sha256("agent-braid-otel-genai/v0.1|otel-semconv-genai-v0.1.0|" + span kind + "|" + source sha256 [+ "|" + n])`, where `n` is the SPEC-082 attempt number
  (1 to 3) for a trial attempt; journal and workflow spans add nothing.
- An all-zero id is replaced by incrementing a one-byte suffix appended to the hash
  input until non-zero (deterministic).
- **Under a new pin or mapping version** the ids change, because both are hash inputs
  (T002 finding S86-008). A receiver sees the new representation as new traces, not as
  updates; old files keep their old pin, stay readable, are not rewritten, and are
  never re-exported under the new ids. A re-derivation under the same mapping version
  and pin gives the same ids and bytes.

## 7. Serialization

OTLP JSON (`resourceSpans` / `scopeSpans` / `spans`), scope name `agent-braid.harness`
with no scope version. Keys in OTLP field order; attributes sorted by key; spans sorted
by (`traceId`, start time, `spanId`); times as decimal-string `timeUnixNano`; UTF-8,
no trailing whitespace, one final newline. The converter takes records and the package
version as arguments and reads no file, network, environment or clock.

## 8. SPEC-047 correspondence (REQ-007)

The SPEC-047 store, batch v4, vocabulary and consent are unchanged; spans never carry a
SPEC-047 operation or outcome and the store never receives a span id, hash or sub-day
time.

| SPEC-047 | OTel semantics | Span-side counterpart |
|---|---|---|
| `calls` / `all` cell per (surface, operation, outcome, UTC day) | monotonic Sum (counter), delta temporality, one point per UTC day | none |
| `duration` bins `le-1ms` … `le-10000ms`, `gt-10000ms` | explicit-bucket Histogram, bounds `[1, 10, 100, 1000, 10000]` ms | none |
| interface outcome `ok`, `refused`, `error`, `cancelled`, `unknown` | metric attribute | none; distinct from `agent_braid.outcome` and span status |
| harness operations (`HARNESS_OPERATIONS`, ten values) | metric attribute | none |

**Day basis.** A span belongs to the UTC calendar day of its start time. **Comparison.**
"Join by UTC day and operation" is only a side-by-side of separately aggregated
series: agent spans per UTC day beside SPEC-047 harness calls per UTC day. No v0.1 span
has a SPEC-047 operation, so every harness operation is reported as unmatched; no cell
is attributed to a span and no span to a cell. The top-level `agent-braid trace` group itself records
no SPEC-047 operation (plan, Dispatch).

## 9. Conversion report

Beside the span file the converter returns counts only: spans per kind, gaps per gap
name, dropped attributes, untimed tool events, attempts without a start time, attempts
bound and unbound to a registration (H1 identity retention is reported over bound
records with the unbound count beside it, OQ-3), evaluation cells that are
`not-attempted` and cells that match no supplied attempt, trials with no attempt, and
`executionAuthorization: false`.

**Malformed input refuses, never guesses.** An absent time is a gap; a present but
malformed value (a non-integer `at`, a `startedAt` not in the schema format, an
`elapsedSeconds` that is not `null` or a finite non-negative number, an end before its
start, an end record whose `kind` is not `terminal` or `reconciled`, a terminal state
off the §4 list, a malformed `loss` or `events`, a non-hex hash, an unknown arm,
outcome or subclass) refuses the whole conversion with `invalid_record`. Duplicate
attempt ids, journal anchors, trial ids or trial attempt numbers refuse with
`duplicate_id`. A journal attempt bound to a `not-attempted` cell refuses with
`invalid_record`.
