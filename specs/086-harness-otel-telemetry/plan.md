# Implementation plan: SPEC-086 OTel GenAI harness telemetry

## Approach

- **Derive, do not instrument (OD-2).** A pure converter reads existing harness
  records and writes span files. Inputs: SPEC-048 journal records
  (`agent_braid/harness_journal.py`, `at` times, attempt start and end), observation
  records (`agent_braid/harness_observation.py`, tool events and loss counts),
  SPEC-049 evaluation and registry records (`agent_braid/harness_evaluation.py`,
  candidate hash, profile identity). Harbor trials (SPEC-084) reach the converter only
  after ATIF ingestion into these records. Not every required field exists in these
  records today (spec, Risks; T002 finding S86-006): observation events have no
  recorded times, the candidate hash is bound only through a SPEC-049 registration or
  evaluation, a reconciled end is a reconciliation time, and the profile identity is
  `profileSha256`. The mapping contract (T005) names, per span attribute, its verified
  source record and the conformance-gap behavior when the source is absent.
- **Output.** OTLP JSON (`resourceSpans`) with `schemaUrl` from the pin, resource
  `service.name = agent-braid` and `service.version`, and nothing else from the host.
  Trace and span ids are derived from record hashes, so a repeat conversion of the same
  source bytes under the same mapping version, pin and serializer metadata gives the
  same bytes, and a re-export carries the same ids. On a lost acknowledgement the
  batch stays pending and the retry carries the same ids; a batch is never resent after
  a success response, and a receiver may see a duplicate and drop it by id (REQ-006 as
  amended 2026-11-30, OQ-2). For an attempt that no SPEC-049 registration or
  evaluation binds, `gen_ai.agent.version` and `gen_ai.agent.id` get a flagged
  conformance gap and no substitute value, as OD-3 reads; H1 identity retention is
  reported over bound records, with the unbound count beside it (OQ-3). Whether a
  re-derivation under a new
  pin keeps or changes the ids, and how a receiver sees the old and new representation,
  is fixed in the mapping contract (T005) and tested (T010).
- **Closed values.** The allowlist controls values as well as keys: span names, resource
  fields, `gen_ai.tool.name` (allowlist or `other`), `error.type` and the host
  attribute of OD-3 take values from closed lists in the mapping contract; every other
  allowed value is a hash, a count or a recorded time.
- **Store (OD-1).** A private store beside the SPEC-047 store, not inside it: 0700
  directory, 0600 files, no links, no repository ancestor, size cap fixed in the
  contract, 30 UTC-day retention, explicit purge. Standard library only.
- **Export (OD-5).** A separate command drains local span files to an OTLP/HTTP JSON
  endpoint the operator names, within the loopback limit of REQ-014 (OD-5). No redirects, bounded body,
  pending batch kept on failure. `OTEL_*` variables are ignored. Loopback means a
  literal `127.0.0.1` or `[::1]` host (REQ-014); host names (including `localhost`)
  and IPv4-mapped IPv6 addresses are refused without name resolution, and no proxy
  is used. The owner confirmed this literal reading on 2026-11-30.
- **SPEC-047 mapping.** A table in the mapping contract maps store operations and
  outcomes to span attributes and daily cells to metric semantics (`calls` to a
  counter, `duration` bins to explicit-bucket histogram bounds). The store and batch
  v4 do not change. The "join by UTC day and operation" of REQ-007 is a vocabulary
  correspondence and a comparison of separately aggregated daily series; no cell is
  attributed to a span and no span to a cell. SPEC-047 interface outcomes (`ok`,
  `refused`, `error` and the others) stay distinct from attempt outcome classes and
  span status. The mapping contract fixes the UTC-day basis of a span and the handling
  of operations with no counterpart.
- **Dispatch.** The `trace` group is a top-level command, `agent-braid trace`, outside the
  SPEC-047 `observe` wrapper that `agent_braid/cli.py` applies to every harness subcommand
  (owner answer of 2026-12-01, "Comando de nivel superior (Recomendado)"; it was first
  planned as `agent-braid harness trace`, which would have changed the SPEC-049 pinned
  harness help). So no `harness-trace`
  operation is recorded and the closed vocabulary (`HARNESS_OPERATIONS`) is unchanged.
  Under OD-2 the explicit mode of REQ-005 is the operator running the offline
  derivation command of the `trace` group; no other harness command writes spans,
  including one run with the SPEC-047 `--telemetry local` flag or with `OTEL_*`
  variables set. REQ-005 says so as amended 2026-11-30 (OQ-6).
- **Audit.** `telemetry_audit.py` and the plugin `telemetry-audit` skill gain a
  read-only span section that reads bounded summary metadata (file counts per UTC
  day, drop counts, export state) from the private span store. The current
  `telemetry audit-logs` route calls `Store().report()`, which on an existing store
  takes a lock and commits the SPEC-047 retention deletes. The owner allowed on
  2026-11-30 (OQ-1) a narrow change to that route only: a read-only aggregate read
  without the retention pass, a structured refusal, and `executionAuthorization: false`
  on every audit result. The SPEC-047 store, batch v4, vocabulary and consent stay
  unchanged (REQ-007).

## Technical context

- Language and dependencies: Python standard library only (`http.client`, `http.server`
  in tests), no OpenTelemetry SDK and no gRPC (OD-5); tests use
  `unittest`.
- Platform: POSIX only for the span store, which takes an `fcntl` lock and fails closed
  elsewhere.
- The converter module `agent_braid/harness_otel.py` is pure: it takes records and the
  package version as arguments and reads no file, network, environment or clock.
- The store module `agent_braid/harness_otel_store.py` owns the private store,
  retention, purge, the derivation inputs and the `trace` parser.
- The export module `agent_braid/harness_otel_export.py` owns the OTLP/HTTP JSON send to
  a literal loopback endpoint.
- Compatibility: the SPEC-047 store, batch v4, vocabulary and consent are unchanged
  (REQ-007); the SPEC-049 pinned harness help is unchanged (the `trace` group is top
  level); the OTel GenAI conventions are pinned at `otel-semconv-genai-v0.1.0` and have
  status Development.
- Validation commands: `python3 -m unittest tests.test_harness_otel
  tests.test_harness_otel_export tests.test_harness_otel_store` and
  `python3 scripts/validate_spec_kit.py`; the profile commands are under "Validation
  profile" below.

## Constitutional check

| Article | Obligation | How the plan meets it |
|---|---|---|
| 0 | No claim beyond evidence | H1 is a hypothesis; a negative fixture result closes the spec (REQ-011) |
| 5, 15 | Effects are explicit | Only the export command has a network effect; it is named, opt-in and loopback-only |
| 13, 14 | Evidence, not verdicts | Spans carry outcome classes and hashes for replay; no score or verdict (REQ-008) |
| 19 | Real, measurable problem | No standard trace of harness runs today; H1 measures retention and redaction |
| 20 | Analysis and execution separate | `executionAuthorization: false`; spans grant nothing |
| 23, 24 | Semantics before production | Mapping contract and ADR precede code (T003 to T005) |

No MUST conflict found. One deliberate difference from SPEC-047: spans hold per-event
times and hashes. They therefore live outside the SPEC-047 store and need their own
consent decision (OD-1, OD-7).

## Affected files for the later code phase (named, not edited)

- New: `agent_braid/harness_otel.py` (converter and allowlist serializer),
  `agent_braid/harness_otel_store.py` (private store, retention, purge),
  `agent_braid/harness_otel_export.py` (OTLP/HTTP JSON export).
- Changed: `agent_braid/cli.py` (the top-level `trace` group, outside the SPEC-047
  wrapper; parser and commands live in `agent_braid/harness_otel_store.py`),
  `agent_braid/telemetry_audit.py`,
  `integrations/agent-braid/plugin/telemetry-audit/SKILL.md`.
- Changed only in its `telemetry audit-logs` route (owner answer OQ-1, 2026-11-30):
  `agent_braid/tooling_telemetry_cli.py`.
- Unchanged by rule: `agent_braid/tooling_telemetry.py`,
  `specs/047-local-technical-telemetry/data-contract.md`, and the SPEC-065 frozen
  harness files.
- Tests: `tests/test_harness_otel.py`, `tests/test_harness_otel_store.py`,
  `tests/test_harness_otel_export.py`, `tests/test_telemetry_audit.py` (extended).
- Docs: `docs/tooling/TELEMETRY.md`, `docs/tooling/HARNESSING.md`, a new ADR (OD-7),
  and the AT-2026-004 entry in `research/adoption/2026-09-initial-triage.json`.
- Spec folder (later): `contracts/otel-genai-mapping.md`, `source-pins.json`.

## Phases

1. **P0 review.** T001 owner review, T002 Codex review, T003 ADR draft.
2. **P1 contract.** T004 pin, T005 mapping contract with the allowlist.
3. **P2 implementation.** T006 converter, T007 store and consent, T008 export,
   T009 audit, T010 tests with mutation controls, T011 noninterference. P2 starts
   only after T002 is triaged, the T003 ADR draft and the T005 contract exist, and the
   owner has recorded an authorization of code (spec, Status).
4. **P3 measurement and decision.** T012 H1 fixture check, T013 loopback receipt,
   T014 docs, T015 adoption decision.

## Amendment 2026-12-16 (T018): lab launch path

The T017 driver runs only through a root launcher sibling of the SPEC-048 T008 launcher (same helpers, lock, lab paths
and pins; new: the H1 driver, the pinned commit, an `export` mode). The commit is attested by the install chain, as for
T008. Readings are agent-read (SPEC-049 T014 `DropReader`). Redacted records move from the lab account to
`/Users/Shared/braid-h1-lab/records-<attempt>/` and, through `scripts/har_otel_h1_import.py`, to
`evidence/real-records-<yyyymmdd>/` (owner decision G-B2). The registered criterion and `har_otel_h1.py` are unchanged.

## Validation profile

- Drafting: `python3 -m scripts.validate_spec_kit`.
- Code phase: targeted tests, then `quick`
  (`python3 scripts/validate_change.py --base develop --profile quick`).
  Telemetry and plugin skill paths may escalate to the full suite.
- PR: the CI `validate` aggregate is the `pr`-profile evidence. A passing profile is
  not human review or approval.

## Rollback

- Documentation phase: revert the PR.
- Code phase: emission is off by default; removing the `trace` group and the store
  leaves SPEC-047 untouched. Purge deletes local span files. Exported spans in a
  backend are the operator's and cannot be recalled. The docs must say so.
- Convention change: keep the old pin readable, refuse new writes under it, and ship
  a new mapping version.
