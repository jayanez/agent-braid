# SPEC-092: Tasks

Stable task IDs. Completion requires obtained evidence. `quick` means
`python3 scripts/validate_change.py --base develop --profile quick`. No task here
activates, qualifies or wires a native hook, touches a SPEC-065 environment-hash input,
or uses the network. Every result keeps `executionAuthorization: false`.

## Phase P0 — review

- [x] T001 (REQ-001 / SC-001): Owner review of spec, plan, research and tasks; decide or defer OD-1 to OD-5.
  Dependencies: none. Target files: none. Verification: procedure_001.
  Planned evidence: `evidence/t001-owner-review.md`; obtained: that record
  (2026-12-13), with the OD-5 addendum. All five decisions took the recommended option.

## Phase P1 — upstream deltas

- [x] T002 (REQ-002 / SC-002 REQ-003 / SC-003): U1 all-failed search → `inconclusive` /
  `no-scored-candidate` with a `proposerFailed` count; U2 `SearchContext.retry_feedback`
  and search result format v0.2. Dependencies: T001 (OD-2), OD-5. Target files:
  `agent_braid/harness_search.py`, `tests/test_harness_search.py`. Verification:
  procedure_002, procedure_003. Planned evidence: `evidence/t002.json`; obtained:
  `evidence/t002.json` (2026-12-13).
  Obtained 2026-12-13: `tests.test_harness_search` 65 tests OK (10 new); the 85 prior
  search and refinement tests passed unchanged. Three mutation controls each fail 1 test.
- [x] T003 (REQ-004 / SC-004): U3 provenance refresh for `1cfe254..6868817`.
  Dependencies: T002 (same files' headers). Target files:
  `specs/048-harness-variant-laboratory/research-evidence/source-identity.json`,
  `specs/048-harness-variant-laboratory/upstream-adaptation.md`, the header lines of
  `agent_braid/harness_search.py` and `agent_braid/harness_refinement.py` (not
  `harness_manifest.py`). Verification: procedure_004. Planned evidence: `evidence/t003.json`;
  obtained: `evidence/t003.json` (2026-12-13).
  Obtained 2026-12-13: `reviewedThrough` holds 11 dispositions (4 adopted, 5 already covered,
  1 not applicable, 1 deferred); search and refinement tests (95) and the Spec Kit validator pass.
- [x] T004 (REQ-005 / SC-005): U4 per-attempt isolation environment in the Codex
  adapter: `attempt_env`, `AttemptEnvRegistry`, `check_attempt_dir`, `ENV_ALLOWED`.
  Dependencies: T001, OD-5. Target files: `agent_braid/harness_host_codex.py`,
  `tests/test_harness_host_codex.py`. Verification: procedure_005. Planned evidence:
  `evidence/t004.json`; obtained: `evidence/t004.json` (2026-12-13).
  Obtained 2026-12-13: `tests.test_harness_host_codex` 71 tests OK (7 new); 135 across the
  four Codex-related modules. Four mutation controls each fail 1 to 5 tests.

## Phase P2 — guard policies

- [x] T005 (REQ-006 / SC-006 REQ-007 / SC-007 REQ-016 / SC-016): G1 integrity guard and
  G2 hidden-Unicode detection in `agent_braid/harness_integrity.py`. Dependencies: T001
  (OD-3). Target files: `agent_braid/harness_integrity.py`, `tests/test_harness_integrity.py`.
  Verification: procedure_006, procedure_007, procedure_016. Planned evidence:
  `evidence/t005.json`; obtained: that record (2026-12-13).
  Obtained 2026-12-13: G1, G2 and the C6 adapter in `harness_integrity.py`; 23 tests pass, 61 of 61 mutation controls killed.
  Not obtained: native wiring or qualification; Bash write forms outside the contract are undetected.
- [x] T006 (REQ-008 / SC-008): G3 fact-forcing pre-mutation gate policy.
  Dependencies: T005. Target files: `agent_braid/harness_integrity.py`,
  `tests/test_harness_integrity.py`. Verification: procedure_008. Planned evidence:
  `evidence/t006.json`; obtained: that record (2026-12-13).
  Obtained 2026-12-13: `FactGate` in `harness_integrity.py`; 35 tests pass, 25 of 25 mutation controls killed.
  Not obtained: the registered accuracy trial (T007); fact truth is not verified.
- [x] T007 (REQ-008 / SC-008): Register the G3 offline decision-accuracy trial on a
  labelled synthetic event corpus by hash before running it; run it and record the
  result, negative included. Dependencies: T006. Target files:
  `tests/fixtures/spec092-gate-corpus.json`, `evidence/t007-registration.json`,
  `evidence/t007-trial.json`. Verification: procedure_008. Planned evidence: those
  files; obtained: those records (2026-12-13).
  Obtained 2026-12-13: registered corpus (72 events, SHA-256 in the registration, commit 6f32bca2) before the run; trial 72/72 correct, 0 misses.
  Not obtained: independent labelling (the gate's author wrote the labels) or any outcome claim.
- [x] T008 (REQ-009 / SC-009): G4 stop-turn output-form check with loop guard.
  Dependencies: T005. Target files: `agent_braid/harness_integrity.py`,
  `tests/test_harness_integrity.py`. Verification: procedure_009. Planned evidence:
  `evidence/t008.json`; obtained: that record (2026-12-13).
  Obtained 2026-12-13: `stop_check` and caller-held `StopState`; 52 tests pass, 20 of 20 mutation controls killed.
  Not obtained: native wiring or qualification; the check judges form, not truth.

## Phase P3 — context and lints

- [x] T009 (REQ-010 / SC-010 REQ-011 / SC-011): G5 deterministic skill admission and
  G6 context-threshold checkpoints in a new module (not `harness_context.py`).
  Dependencies: T001, OD-5. Target files: `agent_braid/harness_skill_admission.py`,
  `tests/test_harness_skill_admission.py`,
  `tests/fixtures/spec092-skill-admission.json`. Verification: procedure_010,
  procedure_011. Planned evidence: `evidence/t009.json`; obtained: that record.
  Obtained 2026-12-13: 27 tests; the pinned corpus (24 cases, SHA-256 recorded) reproduces 12 admitted and 12 abstained
  byte-identically, each threshold fires once, the proposal stores `quarantined`; 11 of 12 mutation controls killed, 1 equivalent.
- [x] T010 (REQ-012 / SC-012 REQ-016 / SC-016): G7 agent-config security lint and hook
  fingerprint folded into `toolSetSha256` (no `harness_lifecycle` or
  `harness_promotion` change). Dependencies: T001, OD-5. Target files:
  `agent_braid/harness_config_lint.py`, `tests/test_harness_config_lint.py`. Verification: procedure_012, procedure_016.
  Planned evidence: `evidence/t010.json`; obtained: that record.
  Obtained 2026-12-13: 25 tests; each rule, bound and symlink case reported or refused, no secret bytes or hash in any output,
  a changed hook folded into `toolSetSha256` reported as `stale-tool` by `check_drift`; 17 of 17 mutation controls killed.
- [x] T011 (REQ-013 / SC-013): G8 skill gate lint over the plugin and portable skills.
  Dependencies: T001, OD-5. Target files: `tests/test_skill_gate_lint.py`. Verification:
  procedure_013. Planned evidence: `evidence/t011.json`; obtained: that record.
  Obtained 2026-12-13: 11 tests; shipped skills pass with no exception list after the G8 contract amendment ('issue' as authority,
  'ignore', per-item negation; skills unchanged); planted ungated line fails, negated passes; 6 of 6 mutation controls killed.

## Phase P4 — validation and report

- [x] T012 (REQ-014 / SC-014 REQ-015 / SC-015 REQ-017 / SC-017): Portfolio validation:
  integration test, mutation controls, boundary checks (the 9 SPEC-065 and MDRV-04
  files, plugin hooks, C6 admission `blocked`), import and license checks, THIRD_PARTY.md entries,
  capability report with gaps, HARNESSING.md section. Dependencies: T002–T011. Target
  files: `tests/test_harness_spec092_portfolio.py`, `capability-report.md`,
  `docs/development/THIRD_PARTY.md`, `docs/tooling/HARNESSING.md`. Verification:
  procedure_014, procedure_015, procedure_017, then `quick`. Planned evidence:
  `evidence/t012.json`; obtained: that record (2026-12-13).
  Obtained 2026-12-13: 15 portfolio tests; one offline chain over U1, U2, U4, G1 to G8 (G1, G3, G4 through a C6 hook set), boundary,
  import and secret checks pass; 11 of 11 in-process controls detected; `capability-report.md` lists the gaps. 484 tests in 12 targeted modules OK.

## Unblocking map

| Task | Needs |
|---|---|
| T002, T004, T005, T009–T011 | T001, OD-5 |
| T003 | T002 |
| T006, T008 | T005 |
| T007 | T006 |
| T012 | T002–T011 |
