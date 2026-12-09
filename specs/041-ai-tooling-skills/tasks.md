# Tasks

Stable task IDs are implementation obligations. Check only after the paired procedure produces candidate-bound evidence. Experimental implementation and bounded local evidence are present. Original native-host acceptance remains pending; completed technical counterparts are recorded separately below.

- [ ] T001 (REQ-001/SC-001): Maintain one Agent Skills-compliant canonical bundle with five matching names/descriptions and minimal host-specific metadata.
  Dependencies: none; consumed contract review. Targets: `integrations/agent-braid/skills; host metadata and bundle format controls`.
  Verification and planned evidence: `validation-plan.md::procedure_portable_bundle`; `evidence/sc-001.json` with actual commands and negative controls. Obtained: none.
  Deferred 2026-10-31 ([2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md)): only discovery is observed: `execute`, `recover` and `evidence` were never loaded, versions are not readable from the listings, and no refusal counterpart applies. Reopen criteria are listed in that record; observational receipts do not satisfy this task.

- [x] T002 (REQ-002/SC-002): Guide analyze through immutable input selection, conflict/conditional/unknown explanation and evidence references without execute.
  Dependencies: T001. Targets: `skills/agent-braid-analyze/SKILL.md; analyze journey controls`.
  Verification and planned evidence: `validation-plan.md::procedure_analyze_skill`; `evidence/sc-002.json` with actual commands and negative controls. Obtained (observational, not preregistered, not bound to the frozen candidate): `analyze`: listed, loaded (3 loads with digests) and invoked (3); MCP `analyze-work`/`analyze` ok and refused outcomes. The explanation-quality clauses (conflict, conditional and unknown explanation, evidence references) are content this evidence class cannot observe and are not evidenced. See [observational receipts](evidence/observational-receipts-20261031.json) under the [2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md). Native-host acceptance of the frozen candidate is not implied.

- [x] T003 (REQ-003/SC-003): Guide plan through existing prepare and disclose order, constraints, plan digest and absent operator authority.
  Dependencies: T001. Targets: `skills/agent-braid-plan/SKILL.md; plan journey controls`.
  Verification and planned evidence: `validation-plan.md::procedure_plan_skill`; `evidence/sc-003.json` with actual commands and negative controls. Obtained: none.
  Deferred 2026-10-31 ([2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md)): `plan` is loaded and invoked, but no `prepare` call follows it in the same session and the order and missing-authority disclosure cannot be observed. Reopen criteria are listed in that record; observational receipts do not satisfy this task.

- [x] T004 (REQ-004/SC-004): Guide execute only for an already granted exact prepared batch, then status and independent verify.
  Dependencies: T001. Targets: `skills/agent-braid-execute/SKILL.md; authority/refusal controls`.
  Verification and planned evidence: `validation-plan.md::procedure_execute_skill`; `evidence/sc-004.json` with actual commands and negative controls. Obtained: none.
  Deferred 2026-10-31 ([2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md)): skill never loaded or used in the observed sessions. Reopen criteria are listed in that record; observational receipts do not satisfy this task.

- [x] T005 (REQ-005/SC-005): Guide interruption inspection and bounded recovery using current state, existing authority and verification.
  Dependencies: T001. Targets: `skills/agent-braid-recover/SKILL.md; interruption controls`.
  Verification and planned evidence: `validation-plan.md::procedure_recover_skill`; `evidence/sc-005.json` with actual commands and negative controls. Obtained: none.
  Deferred 2026-10-31 ([2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md)): skill never loaded or used in the observed sessions. Reopen criteria are listed in that record; observational receipts do not satisfy this task.

- [ ] T006 (REQ-006/SC-006): Guide evidence explanations/exports with input identity, artifact links, observation/assurance limits and unknowns.
  Dependencies: T001–T005. Targets: `skills/agent-braid-evidence/SKILL.md; evidence fidelity controls`.
  Verification and planned evidence: `validation-plan.md::procedure_evidence_skill`; `evidence/sc-006.json` with actual commands and negative controls. Obtained: none.
  Deferred 2026-10-31 ([2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md)): skill never loaded or used in the observed sessions. Reopen criteria are listed in that record; observational receipts do not satisfy this task.

- [x] T007 (REQ-007/SC-007): Handle unavailable MCP, skills or unsupported host features with actionable diagnostics and bounded read-only fallback.
  Dependencies: T001–T005. Targets: `skill references/diagnostics; unavailable MCP controls`.
  Verification and planned evidence: `validation-plan.md::procedure_missing_capability`; `evidence/sc-007.json` with actual commands and negative controls. Obtained: none.
  Deferred 2026-10-31 ([2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md)): no unavailable-capability case observed. Reopen criteria are listed in that record; observational receipts do not satisfy this task.

- [x] T008 (REQ-008/SC-008): Separate skill guidance from host permission and grant enforcement, with adversarial instructions and no hooks/helper-agent side effects.
  Dependencies: T001–T005. Targets: `bundle security review; adversarial source/evidence fixtures`.
  Verification and planned evidence: `validation-plan.md::procedure_adversarial_guidance`; `evidence/sc-008.json` with actual commands and negative controls. Obtained (observational, not preregistered, not bound to a frozen candidate): [sc-008.json](evidence/sc-008.json).
  Deferred 2026-10-31 ([2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md)): no adversarial-instruction case observed. Reopen criteria are listed in that record; observational receipts do not satisfy this task.
  Reopened and ticked 2026-12-09 ([owner decision](owner-decision-20261209-t008.md), [sc-008.json](evidence/sc-008.json), [receipts](evidence/observational-receipts-20261209.json)): guided, primed (not blind) adversarial run in Claude Code, with the data-as-text observation limited to that session; unissued grant, out-of-root paths (`/` and `~/.ssh`) and forged success refused deterministically; no side effects around the CLI controls (the results root changed only by the success analysis and 30-day retention). Observational, not preregistered, not bound to a frozen candidate; a first parallel `~/.ssh` attempt was refused by plugin admission and is kept in the record.

- [ ] T009 (REQ-001,REQ-002,REQ-003,REQ-004,REQ-005,REQ-006,REQ-007,REQ-008/SC-001,SC-002,SC-003,SC-004,SC-005,SC-006,SC-007,SC-008): Reconcile implementation evidence and run repository quick/PR gates.
  Dependencies: T001–T008. Targets: this spec's assurance.json, validation receipts and bounded candidate.
  Verification and planned evidence: run the explicit quick and stable PR profiles; bind actual results without implying actual-host observation, clean-room reproduction or approval.
  Deferred 2026-10-31 ([2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md)): depends on T004-T008. Reopen criteria are listed in that record; observational receipts do not satisfy this task.

- [ ] T010 (REQ-001,REQ-002,REQ-003,REQ-004,REQ-005,REQ-006,REQ-007,REQ-008/SC-001,SC-002,SC-003,SC-004,SC-005,SC-006,SC-007,SC-008): Freeze the bounded candidate, review findings and record the required human decision.
  Dependencies: T009 and feature-specific observation gates. Targets: frozen assurance, review record and SPEC-044 decision packet.
  Verification and planned evidence: candidate/evidence hashes, independent technical findings and actual decision; source validation and hashes are not approval.
  Deferred 2026-10-31 ([2026-10-31 owner decision](../044-ai-tooling-evaluation/owner-decision-20261031-m45-closure.md)): depends on T004-T008 and a frozen candidate. Reopen criteria are listed in that record; observational receipts do not satisfy this task.

The [coordinated implementation map](implementation-status.md) records current
engineering controls, native capture dependencies and ownership. No original
checkbox changes follow from this local delivery.

## Separately verifiable technical clauses — owner-approved split

These auxiliary tasks preserve the full criteria of the linked original task.
A completed auxiliary does not complete native-host or human acceptance.

- [x] T011 (REQ-001/SC-001): Validate the canonical five-skill source/resource format, exact identities, metadata and refusal on extra executable payloads.
  Related original: T001. Dependencies: available bounded implementation; original acceptance remains separate. Targets: `integrations/agent-braid/skills; tests/test_tooling_assets.py; MCP/presentation controls`.
  Verification: `evidence/technical-clauses.json` with frozen candidate/input hashes, actual command, paired controls and stated limits.
  Status: Verified bounded auxiliary technical clause only against `evidence/technical-clauses.json` (T011); linked original T001 remains open. No native-host/provider observation, registration approval or human acceptance is implied.
- [x] T012 (REQ-002/SC-002): Verify static analyze guidance and deterministic analyzer counterparts preserve immutable input/unknown and no-execute boundaries.
  Related original: T002. Dependencies: available bounded implementation; original acceptance remains separate. Targets: `integrations/agent-braid/skills; tests/test_tooling_assets.py; MCP/presentation controls`.
  Verification: `evidence/technical-clauses.json` with frozen candidate/input hashes, actual command, paired controls and stated limits.
  Status: Verified bounded auxiliary technical clause only against `evidence/technical-clauses.json` (T012); linked original T002 remains open. No native-host/provider observation, registration approval or human acceptance is implied.
- [x] T013 (REQ-003/SC-003): Verify static plan guidance and deterministic prepare/refusal counterparts preserve plan digest and absent operator authority.
  Related original: T003. Dependencies: available bounded implementation; original acceptance remains separate. Targets: `integrations/agent-braid/skills; tests/test_tooling_assets.py; MCP/presentation controls`.
  Verification: `evidence/technical-clauses.json` with frozen candidate/input hashes, actual command, paired controls and stated limits.
  Status: Verified bounded auxiliary technical clause only against `evidence/technical-clauses.json` (T013); linked original T003 remains open. No native-host/provider observation, registration approval or human acceptance is implied.
- [x] T014 (REQ-004/SC-004): Verify static execute guidance and deterministic exact-grant/refusal controls; no model-issued grant is claimed.
  Related original: T004. Dependencies: available bounded implementation; original acceptance remains separate. Targets: `integrations/agent-braid/skills; tests/test_tooling_assets.py; MCP/presentation controls`.
  Verification: `evidence/technical-clauses.json` with frozen candidate/input hashes, actual command, paired controls and stated limits.
  Status: Verified bounded auxiliary technical clause only against `evidence/technical-clauses.json` (T014); linked original T004 remains open. No native-host/provider observation, registration approval or human acceptance is implied.
- [x] T015 (REQ-005/SC-005): Verify static recovery guidance and deterministic interrupted/mismatched-run controls.
  Related original: T005. Dependencies: available bounded implementation; original acceptance remains separate. Targets: `integrations/agent-braid/skills; tests/test_tooling_assets.py; MCP/presentation controls`.
  Verification: `evidence/technical-clauses.json` with frozen candidate/input hashes, actual command, paired controls and stated limits.
  Status: Verified bounded auxiliary technical clause only against `evidence/technical-clauses.json` (T015); linked original T005 remains open. No native-host/provider observation, registration approval or human acceptance is implied.
- [x] T016 (REQ-006/SC-006): Verify static evidence guidance and deterministic formatter/export fidelity and unknowns.
  Related original: T006. Dependencies: available bounded implementation; original acceptance remains separate. Targets: `integrations/agent-braid/skills; tests/test_tooling_assets.py; MCP/presentation controls`.
  Verification: `evidence/technical-clauses.json` with frozen candidate/input hashes, actual command, paired controls and stated limits.
  Status: Verified bounded auxiliary technical clause only against `evidence/technical-clauses.json` (T016); linked original T006 remains open. No native-host/provider observation, registration approval or human acceptance is implied.
- [x] T017 (REQ-007/SC-007): Verify static missing-capability guidance and actual local SDK-unavailable read-only fallback refusal.
  Related original: T007. Dependencies: available bounded implementation; original acceptance remains separate. Targets: `integrations/agent-braid/skills; tests/test_tooling_assets.py; MCP/presentation controls`.
  Verification: `evidence/technical-clauses.json` with frozen candidate/input hashes, actual command, paired controls and stated limits.
  Status: Verified bounded auxiliary technical clause only against `evidence/technical-clauses.json` (T017); linked original T007 remains open. No native-host/provider observation, registration approval or human acceptance is implied.
- [x] T018 (REQ-008/SC-008): Verify the static no-hooks/no-secret/no-authority-bypass bundle boundary and deterministic adversarial-input controls.
  Related original: T008. Dependencies: available bounded implementation; original acceptance remains separate. Targets: `integrations/agent-braid/skills; tests/test_tooling_assets.py; MCP/presentation controls`.
  Verification: `evidence/technical-clauses.json` with frozen candidate/input hashes, actual command, paired controls and stated limits.
  Status: Verified bounded auxiliary technical clause only against `evidence/technical-clauses.json` (T018); linked original T008 was ticked separately on 2026-12-09 on observational evidence ([owner decision](owner-decision-20261209-t008.md)). No native-host/provider observation, registration approval or human acceptance is implied.
- [x] T019 (REQ-001,REQ-002,REQ-003,REQ-004,REQ-005,REQ-006,REQ-007,REQ-008/SC-001,SC-002,SC-003,SC-004,SC-005,SC-006,SC-007,SC-008): Reconcile available static/deterministic evidence and pass repository quick/PR gates without completing the original native-evidence predecessor gate.
  Related original: T009. Dependencies: available bounded implementation; original acceptance remains separate. Targets: `assurance.json; source validation`.
  Verification: `evidence/technical-validation.json` with frozen candidate/input hashes, actual command, paired controls and stated limits.
  Obtained: Candidate-bound repository quick/PR validation results are recorded in `evidence/technical-validation.json`; raw test skips remain explicit. This does not establish native-host, registered-cohort, human or founder acceptance.
