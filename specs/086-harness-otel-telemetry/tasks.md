# SPEC-086: Tasks

Stable task IDs. Completion requires obtained evidence. `quick` means
`python3 scripts/validate_change.py --base develop --profile quick`. No task here
exports to a non-loopback endpoint, captures content or changes the SPEC-047 store.
Every result keeps `executionAuthorization: false`.

## Phase P0 — review

- [x] T001 (REQ-001 / SC-001): Owner review of spec, plan (and ADR if any); decide or defer OD-1 to OD-8.
  Dependencies: none. Target files: none. Verification: procedure_001.
  Planned evidence: `evidence/t001-owner-review.md`; obtained: that record
  (2026-11-24). Every decision took the recommended option; content capture and
  `gen_ai.evaluation.*` events are noted as future paths only.
- [x] T002 (REQ-001 / SC-002): Run the Codex review of this spec on the merged candidate; record raw output and triage.
  Each finding is confirmed, fixed or rejected with a reason. Independent model
  review, not human review. Dependencies: this PR merged. Target files:
  `specs/086-harness-otel-telemetry/review/`. Verification: procedure_002.
  Planned evidence: `evidence/t002-codex-review.json`; obtained: that record and its
  raw output `evidence/t002-codex-review.raw.json` (2026-11-30, candidate `a8a3d7be`,
  raw sha256 `d7d5050b…`). Twenty findings (S86-001 to S86-020): 13 fixed in the spec,
  plan, tasks and validation plan; 6 confirmed with an owner decision needed (S86-005,
  S86-006, S86-010, S86-013, S86-015, S86-018); 1 info confirmation; none rejected.
  Six owner questions (OQ-1 to OQ-6) and one owner confirmation (the literal loopback
  reading) were answered by the owner on 2026-11-30 with the recommended options
  (`evidence/owner-decisions-20261130.md`); REQ-005, REQ-006 and SC-007 were amended
  and the SC-001 disposition is "amended".
- [x] T003 (REQ-011 / SC-012): Draft the ADR for the OTel output contract and the export path (Proposed).
  Covers the store location, the egress path and the AT-2026-004 move (OD-7). Reconciles
  the track's current `nextDecision` (a monthly radar review of convention and privacy
  stability) and its ingest-scoped capability delta with the egress path of this spec
  (T002 finding S86-013). Dependencies: T001. Target files: `docs/adr/` (new ADR). Verification:
  procedure_012. Planned evidence: `evidence/t003-adr-draft.md`; obtained: that file (2026-12-01, #1869): ADR 0047 drafted as Proposed.

## Phase P1 — contract

- [x] T004 (REQ-002 / SC-003): Pin one semantic-conventions-genai revision: commit, date, schema URL and license.
  Record the source pin and the refusal codes for unknown or missing pins.
  Dependencies: T001. Target files: `specs/086-harness-otel-telemetry/source-pins.json`.
  Verification: procedure_003. Planned evidence: `evidence/t004-pin.json`;
  obtained: that file (2026-12-01, #1872): semantic-conventions-genai v0.1.0 pinned with refusal codes.
- [x] T005 (REQ-003 / SC-004 REQ-004 / SC-005 REQ-007 / SC-008 REQ-008 / SC-009): Write the mapping contract `agent-braid-otel-genai/v0.1`.
  Span model, attribute allowlist, closed values (OD-3), outcome and `error.type`
  classes, conformance gaps, and the SPEC-047 mapping table. It also fixes, from the
  T002 triage: per span attribute, the verified source record and the gap behavior
  when it is absent (S86-006); closed values for span names, resource fields, tool
  names, `error.type` and the OD-3 host attribute (S86-009); a source-to-span table
  for the five SPEC-049 report outcomes, the missing outcomes of SPEC-083 and the six
  SPEC-082 infrastructure-error subclasses, each with its own closed `error.type`
  (S86-012); the UTC-day basis and unmatched operations of the SPEC-047 comparison
  (S86-003); and whether ids change under a new pin or mapping version (S86-008).
  Dependencies: T002, T004, SPEC-082 infrastructure-error classes. Target files:
  `specs/086-harness-otel-telemetry/contracts/otel-genai-mapping.md`. Verification:
  contract review against the inputs of procedure_004, procedure_005, procedure_008
  and procedure_009 (the procedures themselves run in T010). Planned evidence:
  `evidence/t005-contract-review.md`; obtained: that file (2026-12-01, #1875): contract `agent-braid-otel-genai/v0.1` reviewed.

## Phase P2 — implementation (unreleased)

- [x] T006 (REQ-003 / SC-004 REQ-004 / SC-005 REQ-008 / SC-009 REQ-013 / SC-014): Implement the pure converter and the allowlist serializer.
  No file, network or clock access inside the converter; ids derived from record
  hashes. Owner code authorization for T006 only: 2026-12-01,
  `evidence/owner-code-authorization-20261201.md`. Dependencies: T003, T005 and a
  recorded owner authorization of code (spec, Status). Target files: `agent_braid/harness_otel.py`.
  Verification: procedure_004, procedure_014. Planned evidence: `evidence/t006.json`;
  obtained: merged in #1878 (2026-12-01): `agent_braid/harness_otel.py` and `tests/test_harness_otel.py`; no `evidence/t006.json` file was committed.
- [x] T007 (REQ-005 / SC-006): Implement the private span store, consent mode, retention and purge, and the `trace` commands.
  Off by default; `OTEL_*` ignored; skills cannot enable it. Under OD-2 the explicit
  mode is the operator running the derivation command; no other harness command
  writes spans, including with `--telemetry local` or `OTEL_*` set; the `trace` group
  bypasses the SPEC-047 `observe` wrapper (plan, Dispatch). Amended 2026-12-01 (owner
  answer "Comando de nivel superior (Recomendado)", `evidence/owner-code-authorization-20261201.md`):
  the group is the top-level `agent-braid trace` command, not `agent-braid harness trace`, so
  the SPEC-049 pinned harness help (`tests/test_harness_cli.py`) is unchanged.
  Owner code authorization for T007 to T011: 2026-12-01, `evidence/owner-code-authorization-20261201.md` (second answer).
  Dependencies: T006, OD-1. Target files: `agent_braid/harness_otel_store.py`,
  `agent_braid/cli.py`. Verification: procedure_006. Planned evidence:
  `evidence/t007.json`; obtained: that record (2026-12-01, #1888).
- [x] T008 (REQ-006 / SC-007 REQ-014 / SC-015): Implement the opt-in OTLP/HTTP JSON export with pending-batch retry and deduplication.
  Loopback only under OD-5 (literal `127.0.0.1` or `[::1]`, no name resolution, no
  proxy); no redirects; bounded body. A failed or unacknowledged batch stays pending;
  a retry keeps the same span ids; no batch is resent after a success response
  (REQ-006 as amended 2026-11-30).
  Owner code authorization for T007 to T011: 2026-12-01, `evidence/owner-code-authorization-20261201.md` (second answer).
  Dependencies: T007, OD-5.
  Target files: `agent_braid/harness_otel_export.py`. Verification: procedure_007,
  procedure_015. Planned evidence: `evidence/t008.json`; obtained: that record (2026-12-01, #1891).
- [x] T009 (REQ-010 / SC-011 REQ-013 / SC-014): Extend `telemetry audit-logs` and the `telemetry-audit` skill with a read-only span section.
  Every audit result, success or refusal, is structured and keeps
  `executionAuthorization: false`; today `audit()` returns no such field and an
  invalid input gets a text-only refusal (T002 finding S86-015). The owner allowed
  on 2026-11-30 a narrow change to the `audit-logs` route only: read-only aggregate
  read without the retention pass, structured refusal, `executionAuthorization: false`
  everywhere. Owner code authorization for T007 to T011: 2026-12-01, `evidence/owner-code-authorization-20261201.md` (second answer). Dependencies: T007.
  Target files: `agent_braid/telemetry_audit.py`, the `audit-logs` route in
  `agent_braid/tooling_telemetry_cli.py`,
  `integrations/agent-braid/plugin/telemetry-audit/SKILL.md`. Verification:
  procedure_011, procedure_014. Planned evidence: `evidence/t009.json`; obtained: that record (2026-12-01, #1892).
- [x] T010 (REQ-002 / SC-003 REQ-003 / SC-004 REQ-004 / SC-005 REQ-005 / SC-006 REQ-006 / SC-007 REQ-007 / SC-008 REQ-008 / SC-009 REQ-010 / SC-011 REQ-012 / SC-013 REQ-013 / SC-014 REQ-014 / SC-015 REQ-015 / SC-016): Tests with one mutation control per guard.
  Guards: pin check, allowlist, no invented times, consent, `OTEL_*` refusal,
  loopback limit, store isolation, host exporter and host ingest absence,
  `false` execution authorization, no promotion or grant from spans. Owner code authorization for T007 to T011: 2026-12-01, `evidence/owner-code-authorization-20261201.md` (second answer). Dependencies: T006 to T009. Target files:
  `tests/test_harness_otel.py`, `tests/test_harness_otel_store.py`,
  `tests/test_harness_otel_export.py`, `tests/test_telemetry_audit.py`,
  `tests/test_harness_cli_telemetry.py`. Verification: procedure_003 to
  procedure_011, procedure_013 to procedure_016, then `quick`. Planned evidence: `evidence/t010.json`;
  obtained: that record (2026-12-02, #1899).
- [x] T011 (REQ-009 / SC-010): Inject write faults and measure overhead against the emission-off run.
  Faults are injected into the span writes of the derivation command, the only span
  writer under OD-2. The measured overhead is reported; the owner decides whether a
  limit applies and its value after this measurement and before T015 (decision 11 of
  `docs/development/FOUNDER_DECISIONS_20261130.md`). Owner code authorization for T007 to T011: 2026-12-01, `evidence/owner-code-authorization-20261201.md` (second answer). Dependencies: T007. Target files: `tests/test_harness_otel_store.py`.
  Verification: procedure_010. Planned evidence: `evidence/t011-noninterference.json`;
  obtained: that record (2026-12-02, #1901).

## Phase P3 — measurement and decision

- [x] T012 (REQ-003 / SC-004 REQ-004 / SC-005 REQ-011 / SC-012): Run the H1 fixture check on committed SPEC-048/049 records.
  Report identity retention (over bound records, with the unbound count beside it),
  outcome-class retention, redaction and conformance-gap rates. A miss is a negative result, not tuned away. Dependencies: T010. Target
  files: none. Verification: procedure_004 and procedure_005 on the fixture set; the
  H1 report is an input of procedure_012, which completes only with T015. Planned evidence:
  `evidence/t012-h1-fixtures.json`; obtained: that record (2026-12-13, base `5d20247d`,
  `scripts/har_otel_h1.py`). Negative or inconclusive result, not tuned away: H1 is not
  measurable on committed SPEC-048/049 records. The 64 committed JSON files under the
  two evidence trees hold 0 converter-input records (no journal, observation, registration
  or per-attempt report), so there are 0 bound attempts, 0 unbound attempts and 0 spans:
  identity retention over bound records is undefined, outcome-class retention exists only
  at report-row level (15 of 15 rows of the SPEC-049 T005 cohort report have a closed
  class, by table lookup, not conversion), and redaction and conformance-gap rates are
  undefined. The procedure_004 precondition "at least one bound attempt" fails on that
  set. Separately labelled "synthetic test fixtures, not committed SPEC-048/049 records":
  identity retention 4/4 over bound attempts (unbound 10, all flagged without a substitute
  value), outcome-class retention 4/4 bound and 8/8 trial attempts (infra-error
  separation 6/6), 0 of 5 seeded canaries in the output, gap rate 15/15 spans (every span has at least
  one gap; `host` on all 14 agent spans), repeat conversion byte-identical; no `execute_tool` span exists because the
  v0.1 converter emits none. The SPEC-080 fixture and SPEC-072 records (outside SPEC-048/049)
  were not run: the journal attempt matches no report row and its registration is not
  committed. Tests: `tests/test_har_otel_h1.py` (7).
- [x] T013 (REQ-006 / SC-007 REQ-014 / SC-015): Record a loopback OTLP receipt with a standard-library listener (attribute names only, never values).
  The listener includes a variant that stores the body and withholds the
  acknowledgement, recording duplicate-id counts, never span values.
  Dependencies: T008. Target files: none. Verification: procedure_007,
  procedure_015. Planned
  evidence: `evidence/t013-loopback-receipt.json`; obtained: that record (2026-12-13, base
  `5d20247d`, `scripts/har_otel_loopback.py`, tests `tests/test_har_otel_loopback.py`, 7).
  Standard-library listeners on `127.0.0.1` through the existing `harness_otel_export.export`
  path, attribute names and counts only. Derive sent 0 requests; an acknowledging listener
  received the 15-span file once and a second pass sent nothing; the withholding listener
  stored 2 bodies, never acknowledged, the file stayed pending, and it counted 30 span ids
  received, 15 distinct, 15 duplicates; the retry to an acknowledging listener carried the
  same 15 ids and cleared pending; a 503 and a 307 left the file pending (the 307 was not
  followed); `localhost` refused with no request.
- [x] T014 (REQ-005 / SC-006 REQ-010 / SC-011): Document emission, store, purge, export and audit; state that exported spans cannot be recalled.
  Dependencies: T012. Target files: `docs/tooling/TELEMETRY.md`,
  `docs/tooling/HARNESSING.md`. Verification: procedure_006. Planned evidence:
  `evidence/t014-docs.md`; obtained: that record (2026-12-13): a SPEC-086 section in
  `docs/tooling/TELEMETRY.md` and in `docs/tooling/HARNESSING.md`, stating that exported
  spans cannot be recalled and that adoption (T015) is pending.
- [x] T015 (REQ-011 / SC-012): Record the adoption decision: ADR outcome, T012 result, owner decision and release (OD-8), or "not adopted".
  Update AT-2026-004 only after the decision, with the ADR disposition and the bounded
  decision recorded in the entry; the same update amends its capability delta from
  ingest to the egress path, keeping OD-7 (owner answer OQ-4, 2026-11-30). Dependencies: T003, T011 (and the owner's overhead
  decision that follows it), T012, T013. Target
  files: `research/adoption/2026-09-initial-triage.json`. Verification:
  procedure_012. Planned evidence: `evidence/t015-adoption.json`; obtained: that record
  (2026-12-13): "not adopted yet; deferred pending the registered real-record H1
  measurement" (OD-8, [owner record](evidence/owner-decisions-20261213.md)); the H1
  criterion on real records is registered by hash in
  `evidence/h1-real-registration-20261213.json`. AT-2026-004 carries a dated note only;
  its decision stays `watch` and its capability delta is not amended, since nothing is adopted.
  Updated 2026-12-17: the registered H1 measurement held on 20 real bound attempts
  ([measurement](evidence/h1-real-measurement-20261217.json); infrastructure-error separation was not exercised (no infrastructure errors in these records); the registered thresholds cover identity, outcome class and content fields only) and the owner chose "Adopción completa (Recomendado)"
  ([owner record](evidence/owner-decisions-20261216.md)); the decision is recorded in
  [`evidence/t015-adoption-20261217.json`](evidence/t015-adoption-20261217.json), which supersedes `t015-adoption.json`
  (unchanged), and ADR 0047 is Accepted. Scope: metadata mapping on those records, one machine, Claude Haiku; no default,
  activation or release. AT-2026-004 carries a dated 2026-12-17 note and stays watch: the SPEC-011 seeded registry admits no adopted track, so moving it waits for a SPEC-011 change (owner decision 2026-12-17).
- [x] T016 (REQ-011 / SC-012): Prepare the owner-run capture and metadata-only redaction script for the registered real-record H1 measurement.
  Added 2026-12-13 by owner decision item 6 ("Corridas del laboratorio nativo tras recualificar
  SPEC-065"; [owner record](evidence/owner-decisions-20261213.md)): the agent prepares the capture
  and redaction script; the owner runs native laboratory attempts after the SPEC-065
  re-qualification on the macOS machine. Dependencies: T015. Target files:
  `scripts/har_otel_capture.py`, `scripts/har_otel_h1.py`, `tests/test_har_otel_capture.py`.
  Verification: procedure_004, procedure_005, procedure_012 on synthetic records only. Planned
  evidence: `evidence/t016-capture.json`; obtained: that record (2026-12-13). The script reads a
  laboratory root offline, keeps only identities, hashes, times, outcome classes and counts
  (allowlist), drops every other field and counts the drops per field name, keeps each source
  SHA-256 as `sourceSha256` plus its own `recordSha256`, refuses symlinks, non-regular files,
  files over 1 MiB and an output directory inside the input root, and prints counts only.
  `scripts/har_otel_h1.py` gained `--records DIR` as a dated amendment; the registration file and
  its criterion hash are untouched and the amended script hash is recorded in the evidence.
  Synthetic only; real measurement pending owner runs: the synthetic end-to-end H1 evaluation
  (21 bound, 100 % retention, 0 of 8 seeded canaries in the output) is not the real-record
  result, and T015 stays "not adopted yet".
- [x] T017 (REQ-011 / SC-012): Add the owner-run, bounded driver of native laboratory attempts that writes the converter inputs for the registered real-record H1 measurement. Implemented, not run.
  Added 2026-12-13 by owner decision "Un driver nuevo, acotado y propio de SPEC-086 (Recomendado)"
  ([owner record](evidence/owner-decisions-20261213.md), item 6, follow-up). The owner gives the go and
  runs it on the macOS machine after the SPEC-065 re-qualification; nothing was run here but tests with
  fakes. Dependencies: T016. Target files: `scripts/har_otel_h1_run.py`, `scripts/har_otel_h1_run.sh`,
  `tests/test_har_otel_h1_run.py`. No SPEC-065 component-hash file and no MDRV-04 pinned file is changed.
  Verification: procedure_004, procedure_005, procedure_012 on synthetic records only. Planned evidence:
  `evidence/t017-driver.json`; obtained: that record (2026-12-13, synthetic only; real run pending owner go).
  The driver refuses without a terminal yes-line `yes har-otel-h1 run <attempts> <commit-12> <issuance-12>`
  (read from `/dev/tty`; the issuance id is the first 12 hex digits of the SHA-256 of the SPEC-065 issuance
  record the owner binds by hash), on a dirty checkout, on a missing, drifted or expiring issuance, and above
  25 attempts (default 20, the registered minimum). It reaches SPEC-065 only through `issued_records`,
  `qualified_policy`, `guard_unhashed`, `unit_inputs`, `run_native_unit` and the `MacOSContainment` factory;
  quota stops and additional cash of EUR 0 come from `harness_quota` and the D2 caps through
  `run_native_unit` (read only). It writes SPEC-048 journals, observations and a SPEC-049-format registration
  and report with per-attempt ids, then prints the `har_otel_capture.py` and `har_otel_h1.py --records`
  commands and runs neither. Stated limits: attempts run in segments of at most 10 (D2 allows 16 units and 15 %
  of the weekly window per cohort, a journal holds 16 attempts), each segment with its own baseline reading, and
  the run stops when the weekly window rose 15 points after its first baseline; journal reservations are
  driver-local accounting bound to the yes-line, not SPEC-048 operator admissions; the report is not produced by
  `harness_evaluation.evaluate` (nothing grades the unit): a completed attempt is `ungraded`, any other
  terminal is `not-completed`, unstarted attempts are `not-attempted`, and all rows are arm C of a registration
  declaring arms A and C. Fewer than 20 bound attempts stays inconclusive. The synthetic run (fake backend, 20
  attempts) yields 20 bound attempts accepted by the capture; it is not a real-record result and T015 stays
  "not adopted yet". Status: implemented, not run.
- [x] T018 (REQ-011 / SC-012): Add the lab launch path for the T017 driver: a root launcher and install that start it as the dedicated lab account in its own Background session from a root-owned code copy, with the pinned interpreter (-B -I), agent-read usage readings and an export of the redacted records into the evidence tree. Implemented, not run; launch evidence obtained 2026-12-17 (see the note at the end of this task).
  Added 2026-12-16 by owner decisions ([owner record](evidence/owner-decisions-20261216.md); readings source
  [record](evidence/owner-decisions-20261217-h1-readings.json)). Dependencies: T017, T016. The T017 driver could not
  pass its own pre-flight: no launcher started it in the lab account's own session (B1), the wrapper ran `python3 -u`
  (B2), `checkout()` needed `.git` (B3), readings were typed (B4), and no path moved the redacted records out of the lab
  account's home (B5, gap G-B2). Target files: `scripts/har_otel_h1_launch.sh`, `scripts/har_otel_h1_install.sh`
  (siblings of the SPEC-048 T008 pair, which stays unchanged), `scripts/har_otel_h1_run.py`,
  `scripts/har_otel_h1_import.py`, `tests/test_har_otel_h1_launch.py`, `tests/test_har_otel_h1_run.py`,
  `tests/test_har_otel_h1_import.py`; `scripts/har_otel_h1_run.sh` is removed. No SPEC-065 component-hash file, MDRV-04
  pinned file, `har_t009_*` script, SPEC-048 T008 script, `har_otel_capture.py`, `har_otel_h1.py` or the H1 registration
  is changed. The driver takes the commit pinned by the root launcher (`--commit`, checked against the `repo-<short>`
  copy, refused on a checkout with `.git`), reads every usage reading through the SPEC-049 T014 `DropReader` from the
  orchestrator's desktop usage API, and its yes-line ends in the route:
  `yes har-otel-h1 run <attempts> <commit-12> <issuance-12> subscription`. The launcher's `export` mode runs the capture
  as the lab account and publishes the redacted records; the operator-side import copies them, after validation, to
  `evidence/real-records-<yyyymmdd>/`. The host gate stays the SPEC-048 T008-13 cohort record, as in T017.
  Verification: procedure_004, procedure_005, procedure_012 on synthetic records only. Planned evidence:
  `evidence/t018-launch.json`, `evidence/t017-driver-amendment-20261217.json`; obtained: the amendment record
  (2026-12-17, hashes only); the launch record is pending the owner-run install and run. Run mode removes a stale `request.json` (a regular file
  only) before the driver; the orchestrator starts `watch` after the launcher starts, so its request numbering begins
  at this run's first request. Export mode refuses a code copy that is not root-owned and closed. Residual accepted:
  `no_token` passes the token as a `grep` argument (visible on the process command line for the duration of each
  check), inherited byte-identical from T008; export runs it once per record file; changing it requires a separate
  change to both copies. Status: Implemented; run on 2026-12-17 (the owner ran the install and the launcher).
  Launch evidence obtained (2026-12-17): `evidence/h1-real-measurement-20261217.json` (T018 squash `db392835`, labels
  `h1-20261217a` and `b` stopped before any session with no quota spent, label `c` finished with 20 bound attempts;
  export, import and measurement: H1 holds on the supplied records; records in `evidence/real-records-20261217/`).
