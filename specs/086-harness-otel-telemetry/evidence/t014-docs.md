# SPEC-086 T014: documentation of emission, store, purge, export and audit

Date: 2026-12-13. Task: T014 (REQ-005 / SC-006, REQ-010 / SC-011). Verification:
procedure_006 (documentation part). `executionAuthorization: false`. Base commit:
`5d20247d` (develop).

## What changed

| File | SHA-256 after |
|---|---|
| `docs/tooling/TELEMETRY.md` | `3ff41f71df7d6cb23d2a08301dfd4171dd6bdf214e4a5f7f4532ab430ea88eee` |
| `docs/tooling/HARNESSING.md` | `5f1b59e253b5ef27aa48d07801520e1c689c527cc1837c625cc08e2b45edc147` |

- `TELEMETRY.md`: new section "Harness spans (SPEC-086, experimental, unreleased)" before
  "Evidence boundary": emission (the offline `trace derive` command is the only writer and
  the explicit local mode; `--telemetry local`, `OTEL_*` and skills do not enable it), what
  spans carry and never carry, the private store (path, 0700/0600, bounds, 30 UTC days),
  `trace status` and `trace purge`, export (literal loopback only, no redirect, pending kept
  and same-id retry), the statement that exported spans cannot be recalled, and the audit
  span section.
- `HARNESSING.md`: new section "Span derivation and export (SPEC-086, experimental)" before
  "Limits and what is not provided", with the command group, outcome rules, conformance gaps
  and the same non-recall statement, linked to the TELEMETRY section.
- Both state that adoption is pending (T015) and claim none.

## Checks

Each documented behavior was read against the merged code, not the spec:

- store path `otel-spans` beside the telemetry directory, retention and bounds:
  `agent_braid/harness_otel_store.py` (`default_directory`, `RETENTION_DAYS`, `MAX_*`);
- command names and flags: `add_parser` in the same module; export limits:
  `agent_braid/harness_otel_export.py`; audit fields: `span_section` in
  `agent_braid/telemetry_audit.py` (T009 evidence);
- no `execute_tool` span in v0.1 and untimed counting: `harness_otel.py` and the mapping
  contract, section 3.

Commands (2026-12-13, linux, Python 3.13):

- `python3 -m unittest tests.test_harness_otel tests.test_harness_otel_export tests.test_harness_otel_store tests.test_har_otel_h1 tests.test_har_otel_loopback`: exit 0, 83 tests, 1 skipped.
- `python3 scripts/validate_spec_kit.py`: exit 0, "Spec Kit structural gates passed; semantic/human review remains separate."

## Limits

- Documentation only; no code changed. Statements describe the code as merged and are not a
  claim of adoption, release or privacy.
- No docs-specific test exists; the check above is a reading against code plus the structural
  validator, not proof the text stays true.
- Neither file is hash-bound by a frozen assurance record (checked: `specs/*/assurance.json`
  list them only as references, with no hash pair).
- Exported spans in a receiver cannot be recalled; this is stated in both files.
