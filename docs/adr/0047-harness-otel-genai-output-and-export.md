# ADR 0047: OpenTelemetry GenAI output contract and loopback export for harness records

- **Status:** Accepted — on 2026-12-17 by the founder at the SPEC-086 T015 adoption
  decision (answer "Adopción completa (Recomendado)";
  [record](../../specs/086-harness-otel-telemetry/evidence/t015-adoption-20261217.json)),
  after the registered H1 measurement held on 20 real bound attempts
  ([measurement](../../specs/086-harness-otel-telemetry/evidence/h1-real-measurement-20261217.json); infrastructure-error separation was not exercised (no infrastructure errors in these records); the registered thresholds cover identity, outcome class and content fields only).
  Drafted on 2026-12-01 for SPEC-086 T003. Acceptance covers what was measured (metadata
  mapping on those records, one machine, Claude Haiku) and authorizes no default,
  activation, release or adoption-track move; `executionAuthorization` stays false.
- **Date:** 2026-12-01
- **Deciders:** Juan Antonio Yáñez García (founder)
- **Constitutional articles:** 0, 5, 13, 14, 15, 19, 20, 23, 24
- **Specification:** [SPEC-086](../../specs/086-harness-otel-telemetry/spec.md)
- **Owner decisions it records:** OD-1 to OD-7 of the
  [T001 review](../../specs/086-harness-otel-telemetry/evidence/t001-owner-review.md)
  (2026-11-24) and OQ-1 to OQ-6 plus the loopback confirmation of the
  [T002 answers](../../specs/086-harness-otel-telemetry/evidence/owner-decisions-20261130.md)
  (2026-11-30).
- **Relation to other ADRs:** none superseded. Harbor trials of
  [ADR 0045](0045-hybrid-harness-evaluation-substrate.md) reach spans only through
  ingested Agent Braid records.

## Context

Harness runs and evaluations leave hash-bound records: SPEC-048 journal and
observation records, SPEC-049 evaluation and registry records. None maps to a standard
trace format, and the harness candidate hash is not a standard attribute. The SPEC-047
telemetry store keeps only closed daily aggregates and, by contract, no event rows,
hashes or sub-day times, so it cannot hold traces.

The OpenTelemetry GenAI semantic conventions define `invoke_agent`, `execute_tool` and
workflow spans with a `gen_ai.*` vocabulary. They are in status Development and live in
their own repository (`open-telemetry/semantic-conventions-genai`), so any mapping to
them must be pinned and is expected to change.

The adoption track AT-2026-004 ("OpenTelemetry evidence transport",
`research/adoption/2026-09-initial-triage.json`) is at `watch`. Its capability delta
describes ingesting spans and its `nextDecision` is a monthly radar review of
convention and privacy stability. This spec does the opposite direction: it derives
spans from Agent Braid records and offers them to the operator (egress, not ingest).

## Decision

1. **Output contract.** Agent Braid derives OTLP JSON (`resourceSpans`) from existing
   harness records under a versioned mapping contract, `agent-braid-otel-genai/v0.1`
   (`specs/086-harness-otel-telemetry/contracts/otel-genai-mapping.md`, T005). The
   contract is pinned to one revision of the semantic-conventions-genai repository
   (commit, date, schema URL and license in `source-pins.json`, T004). Every span file
   carries the pin and the mapping version; a file with an unknown or missing pin or
   version is refused with a fixed reason code. A newer revision is adopted only by a
   reviewed change with a mapping diff and a new mapping version; the old pin stays
   readable and receives no new writes.
2. **Span model.** One `invoke_agent` span per harness attempt or trial, one
   `execute_tool` child span per tool event that has recorded times, and one parent
   `invoke_workflow` span per evaluation run. Identity (OD-3):
   `gen_ai.agent.name = agent-braid-harness`, `gen_ai.agent.id` = the SPEC-049 profile
   identity, `gen_ai.agent.version` = `sha256:<hex>` of the candidate; the host goes in
   its own closed-value attribute. Agent Braid fields use the `agent_braid.`
   namespace. Times are never invented. A required attribute missing from the record,
   including the identity of an attempt that no SPEC-049 registration or evaluation
   binds, is a flagged conformance gap with no substitute value (OQ-3).
3. **Metadata only, allowlist serializer (OD-4).** The serializer is allowlist-based
   for keys and values: span names, resource fields, tool names (allowlist or
   `other`), `error.type` and the host attribute take values from closed lists; every
   other allowed value is a hash, a count or a recorded time. Anything else is dropped
   and counted. No prompt, message, instruction, tool definition, argument, result,
   path, user, host or repository name, and no opt-in content attribute of the
   conventions, is emitted in v0.1.
4. **Outcomes, not verdicts (OD-6).** Spans carry `agent_braid.*` outcome classes only:
   no score, no verdict and no `gen_ai.evaluation.*` event. A task failure is not a span
   error. An infrastructure error (the SPEC-082 subclasses) sets span status ERROR with
   one closed `error.type` per subclass; a missing outcome is `unobserved`, never `ok`.
5. **Offline derivation is the only emitter (OD-2).** A pure converter (no file,
   network or clock access) derives spans from records; ids derive from record hashes,
   so a repeat conversion is byte-identical. The operator running the offline
   derivation command of the `harness trace` group is the explicit local mode and its
   consent (REQ-005 as amended). No other harness command writes spans, including one
   run with the SPEC-047 `--telemetry local` flag or with `OTEL_*` variables set;
   skills never enable emission. The `trace` group is dispatched outside the SPEC-047
   `observe` wrapper, so the SPEC-047 operation vocabulary is unchanged.
6. **Store location (OD-1).** Spans go to a private local store beside, not inside, the
   SPEC-047 store: outside any repository, 0700 directory, 0600 files, no links, a size
   cap fixed in the contract, 30 UTC-day retention and an explicit purge. The SPEC-047
   store, batch v4, vocabulary and consent rules do not change; spans and daily cells
   are compared only as separately aggregated series by UTC day and operation.
7. **Egress path (OD-5).** Export is a separate operator command that reads local span
   files and sends OTLP/HTTP JSON with the standard library. In v0.1 it sends only to a
   literal `127.0.0.1` or `[::1]` endpoint: host names (including `localhost`),
   IPv4-mapped addresses, name resolution and proxies are refused before a connection
   opens; redirects are not followed; the request body is bounded. Export never runs
   during a harness run. A failed or unacknowledged batch stays pending; a retry
   carries the same span ids, a batch is never resent after a success response, and a
   receiver may drop a duplicate by id (OQ-2). This is the only network effect of
   SPEC-086. No host exporter (Claude Code, Codex) is configured and no host OTLP is
   ingested; SPEC-061 owns viewer ingest.
8. **Audit.** `telemetry-audit` and `telemetry audit-logs` report span mode, span files
   per UTC day, drop counts and export state, read-only. The `audit-logs` route gets
   only the narrow change the owner allowed (OQ-1): a read without the retention pass,
   a structured refusal and `executionAuthorization: false` on every result.
9. **No authority.** Every span carries `agent_braid.execution_authorization = false`
   and every command result keeps `executionAuthorization: false`. No span, backend
   dashboard or score becomes a verdict, promotion or grant.
10. **Adoption track AT-2026-004 (OD-7, OQ-4).** This ADR is the record REQ-011 asks
    for. The track stays at `watch` until the T015 decision. At T015, and only then,
    the owner decides between `adopted` with the limits of this ADR and keeping
    `watch` ("not adopted"). The same update amends the track's capability delta from
    ingest to this egress path (owner answer OQ-4, 2026-11-30). This ADR also
    proposes, for the owner to confirm at T015, replacing the track's `nextDecision`
    (a monthly radar review of convention and privacy stability) with this reasoning:
    convention instability is handled by the pin and the mapping version (item 1), and
    privacy by the metadata-only allowlist, the private store and loopback-only export
    (items 3, 6 and 7), so adoption is gated on T011 and the owner's overhead decision,
    the T012 fixture result (H1), the T013 loopback receipt, and the owner's decision
    and release (OD-8) at T015, not on a radar cadence. If the owner keeps `watch` or
    H1 fails, export stays unreleased and SPEC-086 closes as "not adopted", which is a
    valid result.

## Alternatives considered

- **Instrument the harness CLI live (OD-2 b).** Gives spans without a separate command
  but puts code on the hot path and makes `OTEL_*` handling a leak risk. Rejected.
- **Spans inside the SPEC-047 store (OD-1 c).** One store, but it breaks its contract
  (no hashes, rows or sub-day times). Rejected. Spans beside each run's evidence
  (OD-1 b) scatter private data across repositories. Rejected.
- **Any endpoint behind a flag, or the OTel SDK with gRPC (OD-5 b, c).** Wider reach
  and less code, but a remote egress path and a new dependency. Rejected for v0.1; a
  wider endpoint needs a new decision and an amendment of this ADR.
- **`gen_ai.evaluation.*` events with scores (OD-6 b).** A score in a backend reads as
  a verdict. Rejected; a future path would need its own specification and would carry
  a SPEC-083 verdict with its bounded claim text.
- **Keep `watch` and write no ADR.** Leaves REQ-011 without its record. The ADR is
  drafted now and stays Proposed until T015.

## Consequences

- **Positive:**
  - Harness attempts become readable in standard OTel tooling with the candidate hash
    as `gen_ai.agent.version`.
  - Infrastructure errors are visible apart from task failures.
  - SPEC-047 is untouched.
- **Negative:**
  - The conventions are status Development; each upstream change needs a reviewed
    mapping diff and a new mapping version.
  - Current records lack some required fields (untimed observation events, unbound
    candidate hashes, reconciliation times instead of observed ends); these become
    counted conformance gaps, and backends may drop spans that lack them.
- **Security and privacy:**
  - Spans hold per-event times, model names and candidate hashes, which identify more
    than daily aggregates. The allowlist, the private store and loopback-only export
    reduce this risk; they do not remove it.
  - Spans exported to a backend are the operator's and cannot be recalled; the docs
    must say so (T014).
- **Compatibility:** SPEC-047 store, batch v4, vocabulary and consent unchanged; no new
  SPEC-047 metric; no host exporter configuration.

## Validation

SPEC-086 plans: the pin refusal check (procedure_003), byte-identical conversion of
committed fixture records (procedure_004), the redaction allowlist with a mutation
control (procedure_005), consent and store bounds (procedure_006), loopback export with
pending retry and a withheld acknowledgement (procedure_007, procedure_015), SPEC-047
byte identity (procedure_008), outcome classes (procedure_009), noninterference and
overhead (procedure_010, the owner decides any limit after it), the read-only audit
(procedure_011), the H1 fixture check (T012) and the adoption decision (procedure_012,
T015). None has run.

## References

- [SPEC-086](../../specs/086-harness-otel-telemetry/spec.md),
  [plan](../../specs/086-harness-otel-telemetry/plan.md),
  [T002 triage](../../specs/086-harness-otel-telemetry/evidence/t002-codex-review.json)
  (finding S86-013).
- [SPEC-047](../../specs/047-local-technical-telemetry/spec.md) and its
  [data contract](../../specs/047-local-technical-telemetry/data-contract.md).
- [SPEC-082](../../specs/082-harness-task-qa-infra-controls/spec.md) infrastructure-error
  classes; [SPEC-083](../../specs/083-capability-regression-evals/spec.md) evaluation
  classes.
- [AT-2026-004](../../research/adoption/2026-09-initial-triage.json);
  [adoption pathline](../../research/adoption/ADOPTION_PATHLINE.md).
- [OTel GenAI agent spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-agent-spans.md).
