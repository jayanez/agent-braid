# SPEC-085: Tasks

Stable task IDs. Completion requires obtained evidence. `quick` means
`.venv-speckit/bin/python -m scripts.validate_change --base develop --profile quick`.
No task here moves a real label, activates a profile or grants execution before T001
records the owner decisions. `executionAuthorization` is false throughout.

## Phase P0 — review

- [x] T001 (REQ-001 / SC-001): Owner review of spec, plan (and ADR if any); decide or defer OD-1 to OD-7 in a dated record.
  Dependencies: none. Target files: `specs/085-harness-promotion-pointers/evidence/`.
  Verification: procedure_001. Planned evidence: `evidence/t001-owner-review.md`;
  obtained: that record (2026-11-24). Every decision took the recommended option;
  OD-3 adds that each interaction states when, where and how to run the owner script.
  REQ-005 now requires the bound regression acknowledgement from SPEC-083 S83-005.
- [x] T002 (REQ-001 / SC-001): Run the Codex review of this spec on the merged candidate; record raw output and triage each finding (confirmed, fixed, rejected with reason).
  Dependencies: this PR merged. Target files: `specs/085-harness-promotion-pointers/review/`,
  `specs/085-harness-promotion-pointers/evidence/`.
  Verification: procedure_010. Planned evidence: `evidence/t002-codex-review.json`
  and its raw output; obtained: both (owner run 2026-11-30 on `a8a3d7be`, packet
  `review/codex-t002-20261130.md`, raw `evidence/t002-codex-review.raw.json`, sha256
  `ccaedcfc…`). 21 findings (S85-001 to S85-021): 11 fixed in plan, tasks, validation
  plan and the spec's purpose and open questions; 10 confirmed, of which 7 wait for an
  owner decision (`ownerQuestions` OQ-1 to OQ-7, partly fixed where no decision was
  needed), 2 are info and 1 sits in the T001 record; none rejected; one rule awaits
  owner confirmation (`ownerConfirmations` OC-1); no REQ or SC text changed. The
  owner answered OQ-1 to OQ-7 and confirmed OC-1 on 2026-11-30 with the recommended
  options (`evidence/owner-decisions-20261130.md`), which amended REQ-006, SC-006,
  SC-008, REQ-009 and SC-009.
  Independent model review, not human review.

## Phase P1 — format and module (unpublished)

- [x] T003 (REQ-002 / SC-002 REQ-004 / SC-004): Write the `braid-harness-pointers/v0.1` journal format: record fields, hash chain, bounds and fixed reason codes.
  Dependencies: T001 (OD-1, OD-6); T002. Target files:
  `specs/085-harness-promotion-pointers/contracts/pointer-journal.md`.
  Verification: procedure_002 and procedure_004. Planned evidence: `evidence/t003-format.json`;
  obtained: `evidence/t003-format.json` (2026-12-01, #1870): the `braid-harness-pointers/v0.1` journal format.
- [x] T004 (REQ-002 / SC-002 REQ-003 / SC-003 REQ-004 / SC-004): Implement replay, owner-only moves and the extend-only atomic save.
  Dependencies: T003. Target files: `agent_braid/harness_pointers.py`,
  `tests/test_harness_pointers.py`. `agent_braid/harness_promotion.py` unchanged.
  Verification: procedure_002, procedure_003 and procedure_004, then `quick`. Planned evidence:
  `evidence/t004-module.json`; obtained: `evidence/t004-module.json` (2026-12-01, #1874): replay and owner-only moves; 16 tests passed.
- [x] T005 (REQ-005 / SC-005 REQ-006 / SC-006): Implement the evidence gates for `candidate` and `adopted` against SPEC-083 verdicts and T013 decisions.
  Dependencies: T004; SPEC-083 verdict format approved; T001 (OD-5).
  The `adopted` gate follows REQ-006 as amended 2026-11-30 (same-scope decision,
  required strata, no revoked evidence); the corpus hash is read from the SPEC-082
  corpus record in the repository, never from the caller.
  Target files: `agent_braid/harness_pointers.py`, `tests/test_harness_pointers.py`.
  Verification: procedure_005 and procedure_006, then `quick`. Planned evidence:
  `evidence/t005-gates.json`; obtained: `evidence/t005-gates.json` (2026-12-01, #1879): evidence gates for candidate and adopted; 28 tests passed.
- [x] T006 (REQ-007 / SC-007): Implement rollback as a repoint with revocation checks per OD-4.
  Dependencies: T004; T001 (OD-4). Target files: `agent_braid/harness_pointers.py`,
  `tests/test_harness_pointers.py`. Verification: procedure_007, then `quick`.
  Planned evidence: `evidence/t006-rollback.json`; obtained: `evidence/t006-rollback.json` (2026-12-01, #1877): rollback as a repoint; 21 tests passed.
- [x] T007 (REQ-003 / SC-003 REQ-009 / SC-009 REQ-010 / SC-010): Add negative controls: agent and automatic-policy actors refused, no caller moves a label from an evaluation result, a move writes only the journal.
  Dependencies: T005 T006. Target files: `tests/test_harness_pointers.py`.
  One mutation control per guard. Verification: procedure_003 and the module-level
  controls of procedure_009 (its end-to-end run through the owner script belongs to T009). Planned evidence:
  `evidence/t007-controls.json`; obtained: `evidence/t007-controls.json` (2026-12-01, #1880): negative controls; 32 tests passed.

## Phase P2 — surfaces

- [x] T008 (REQ-008 / SC-008): Extend `harness registry-status` with a read-only pointer view and divergence report.
  The view marks each pointer's evidence fresh or stale against the current `adopted`
  and corpus hashes; the divergence rule is as confirmed (OC-1); with `--telemetry
  local` it writes only the user-local telemetry store (SC-008 as amended).
  Dependencies: T004. Target files: `agent_braid/harness_cli.py`,
  `tests/test_harness_cli.py`. Verification: procedure_008, then `quick`.
  Planned evidence: `evidence/t008-cli-view.json`; obtained: `evidence/t008-cli-view.json`
  (2026-12-13): `registry-status --pointers [--corpus-manifest]`, read-only; 47 tests passed (7 new).
- [x] T009 (REQ-003 / SC-003 REQ-005 / SC-005 REQ-009 / SC-009 REQ-011 / SC-011 REQ-012 / SC-012 REQ-014 / SC-014 REQ-015 / SC-015): Add the owner-run move script outside the plugin launch (OD-3 (a)) or record the OD-3 alternative.
  Dependencies: T005 T006 T008; T001 (OD-2, OD-3). The script creates the branch,
  commits the journal, pushes and opens the pull request; it reads the typed count
  (the count standing after the SPEC-083 confirmation trials, initial count shown
  alongside) only from the controlling terminal and refuses a non-interactive run.
  It also adds the required CI check that the base journal is a prefix of the head
  journal, exactly one record is appended chained to the base tip, and the gates are
  re-evaluated against the base. Target files:
  `scripts/har_pointer_move.py`, `tests/test_har_pointer_move.py`, the CI check.
  Verification: procedure_003 (output before the first write), procedure_004 (merge
  boundary check), procedure_005 (acknowledgement prompt) and procedure_009. Planned evidence: `evidence/t009-script.json`;
  obtained: `evidence/t009-script.json` (2026-12-13): `scripts/har_pointer_move.py`,
  `scripts/har_pointer_check.py` and a no-op CI step; 24 tests passed. The real `/dev/tty`,
  push and pull request were not exercised (an owner run is pending).
- [x] T010 (REQ-008 / SC-008 REQ-013 / SC-013): Add the pointer view to the SPEC-080 `harness` skill text; no write instruction.
  Dependencies: T008; SPEC-080 approved. Target files:
  `integrations/agent-braid/plugin/harness/SKILL.md` (planned by SPEC-080).
  Verification: procedure_008. Planned evidence: `evidence/t010-skill.json`;
  obtained: `evidence/t010-skill.json` (2026-12-13): pointer view added as flags of
  `registry-status`; 27 skill tests passed (3 new).

## Phase P3 — rehearsal and release

- [x] T011 (REQ-004 / SC-004 REQ-007 / SC-007 REQ-009 / SC-009): Rehearse on synthetic fixtures: move, rollback, forged record, concurrent write; record outcomes.
  Dependencies: T007 T008 T009. Target files:
  `specs/085-harness-promotion-pointers/evidence/`. Verification: procedure_011.
  Planned evidence: `evidence/t011-rehearsal.json`; obtained: `evidence/t011-rehearsal.json` (2026-12-13): move,
  rollback, forged record and concurrent write observed. Synthetic
  fixtures only; no real label is moved.
- [x] T012 (REQ-001 / SC-001 REQ-008 / SC-008): Record the release decision under OD-7, or a no-release outcome; update `docs/tooling/HARNESSING.md` only if released.
  Dependencies: T002 T011; T010 when the release includes the skill view; owner acceptance of the candidate. Target files:
  `docs/tooling/HARNESSING.md`. Verification: procedure_012. Planned evidence:
  `evidence/t012-release.json`; obtained: `evidence/t012-release.json` (2026-12-13): OD-7
  decided "ship in the next alpha" by the owner
  ([record](evidence/owner-decisions-20261213.md)); a decision, not a release.
  HARNESSING.md says the view is to ship in the next alpha, not yet released.
