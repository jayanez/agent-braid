# SPEC-084: Tasks

Stable task IDs. Completion requires obtained evidence. `quick` means
`python3 scripts/validate_change.py --base develop --profile quick`. No task here
installs Harbor, a runtime or an image, or runs a job, before its owner go is
recorded. One go covers one task and names its config hash, scope and maximum number
of runs (owner, OQ-7, 2026-11-30). `executionAuthorization` stays false throughout.

## Phase P0 — review

- [x] T001 (REQ-001 / SC-001): Owner review of spec, plan (and ADR if any); decide or defer OD-1..OD-6, and accept, amend or reject ADR 0045.
  Dependencies: none. Target files: none (review record only).
  Verification: procedure_001.
  Planned evidence: `evidence/t001-owner-review.md`; obtained:
  `evidence/t001-owner-review.md` (part 1, 2026-11-24) and
  `evidence/t001-owner-review-part2.md` (part 2, 2026-11-30: OD-1 amends ADR 0045 with
  A1 to A3 and accepts it; OQ-1 to OQ-7 of the T002 triage answered).
  Progress (2026-11-24): part 1 of that record decides OD-2 to OD-6, all with the
  recommended option (Docker Desktop already installed; host-side credential proxy,
  else a read-only mount; one shadow task per stratum; `claude-code` first; a failed
  gate is `infeasible`). OD-1 (ADR 0045) waited for the T002 triage and was decided on
  2026-11-30 in part 2.
- [x] T002 (REQ-001 / SC-001): Run the Codex review of this spec on the merged candidate; record raw output and triage
  each finding (confirmed, fixed, rejected with reason). Independent model review,
  not human review. Dependencies: this PR merged. Target files: none.
  Verification: procedure_002.
  Planned evidence: `evidence/review/t002-codex.json`; obtained: that record and its raw
  output `evidence/review/t002-codex.raw.json` (owner run 2026-11-30, packet
  `review/codex-t002-20261130.md` pinned at `a8a3d7be`, raw sha256 `5ff5b7f6…`).
  25 findings (16 high, 8 medium, 1 info): 15 fixed in spec, plan, tasks and
  validation plan; 10 confirmed (one info; nine need an owner decision, listed under
  `ownerQuestions`, six of them with a partial documentation fix); none rejected.
  ADR 0045 is not edited: the record's `adr0045` section proposes amendments. OD-1
  was decided on 2026-11-30 (T001 part 2), which answers every `ownerQuestions` entry.

## Phase P1 — feasibility gates

- [x] T003 (REQ-003 / SC-003): Runtime and pinning gate: check Docker or Podman per OD-2, pin Harbor, adapter
  versions and image digests; refuse floating tags and missing or mismatched pins.
  Scope (owner, 2026-12-01): only claude-code and the base image are pinned; codex, opencode
  and pi are out of scope until their OD-5 turn and a job config naming them is refused;
  claude-code's bootstrap.sh stays unpinned, only its binary checksum is verified.
  Dependencies: T001 (OD-2), T002, owner go for the isolated install (given 2026-11-30,
  decision 7 of `docs/development/FOUNDER_DECISIONS_20261130.md`; it decides neither
  OD-1 nor T001). Target files: `scripts/har_harbor_gates.py`.
  Verification: procedure_003.
  Planned evidence: `evidence/t003-runtime-pinning.json`; obtained: that file (2026-12-01, #1896): status passed.
- [ ] T004 (REQ-002 / SC-002): Credential gate: authenticate inside one trial container by the OD-3 method; scan
  every SC-002 surface for credential material.
  Dependencies: T003, T006 and T005 passed (owner, OQ-1, 2026-11-30), T001 (OD-3), a recorded provider-terms check for the chosen
  OD-3 route made before any authentication attempt, and an owner go for the credential
  use. Target files: `scripts/har_harbor_gates.py`.
  Verification: procedure_004.
  Planned evidence: `evidence/t004-credential.json`; obtained: none.
- [ ] T005 (REQ-004 / SC-004): Cost gate: EUR 0 route check and quota stops before and after each trial, reusing the
  D2 stop conditions; each container trial is one D2 unit whose readings are bound to
  the account the container's credential uses (OQ-2). The quota record's account field
  lands in the SPEC-065 re-qualification pull request (decision 8), not before, because
  `agent_braid/harness_quota.py` is a SPEC-065 environment-hash input.
  Dependencies: T003, T006 passed (OQ-1), an owner go for this task. Target files: `scripts/har_harbor_gates.py`
  (reads `agent_braid/harness_quota.py`). Verification: procedure_005.
  Planned evidence: `evidence/t005-cost.json`; obtained: none.
  Dated line 2026-12-23 (decision S084-3, `evidence/delegated-decisions-20261222.md`; a delegated
  decision of a model agent, not an owner act): not run; moved to Deferred with its issue #1579
  open. If the spec reopens, T006 runs first and then this task, each with its own owner go naming
  the config hash, the scope and at most one run (OQ-7), on the inputs current at that time. The
  `configSha256` values of today do not count as a pass. This task may use the gate-level `{account,
  reading}` envelope that the owner chose on 2026-12-02. Its box is ticked only on obtained run
  evidence. The account field of the quota record lands only in a SPEC-065 re-qualification whose
  trigger is SPEC-084. The readings are typed by the owner; an agent may not produce them. This box
  stays unticked.
- [ ] T006 (REQ-006 / SC-006): Network policy gate: install public, run allowlist per REQ-006 (the host-side proxy alone under OD-3 (a)),
  verifier no-network; check enforcement inside the runtime VM on macOS against a
  reachable control endpoint; missing or inconclusive enforcement evidence fails the gate.
  Runs before T005 and T004 and needs no credential (OQ-1).
  Dependencies: T003, an owner go for this task. Target files: `scripts/har_harbor_gates.py`.
  Verification: procedure_006.
  Planned evidence: `evidence/t006-network.json`; obtained: none.
  Dated line 2026-12-23 (decision S084-3, `evidence/delegated-decisions-20261222.md`; a delegated
  decision of a model agent, not an owner act): not run; moved to Deferred with its issue #1580
  open. If the spec reopens, this task runs first and then T005, each with its own owner go naming
  the config hash, the scope and at most one run (OQ-7), on the inputs current at that time. The
  `configSha256` values of today do not count as a pass. This box stays unticked.
- [x] T007 (REQ-002 / SC-002 REQ-003 / SC-003 REQ-004 / SC-004 REQ-006 / SC-006): Record the gate outcome: feasible, infeasible with the failing gate, or blocked (OD-6, amended 2026-12-13).
  A failed gate stops P2 to P5: it closes this task with its evidence and the
  remaining gates marked not run, and that infeasible record is the final result
  (OD-6); no later phase runs. Dependencies: T003, then T006, T005 and T004 in that
  order (OQ-1) unless an earlier gate failed or was blocked.
  Target files: none. Verification: procedure_007.
  Planned evidence: `evidence/t007-feasibility.json`; obtained: that file (2026-12-13):
  outcome blocked (not infeasible); T004 not run (blocked by provider terms, `evidence/t004-outcome.json`);
  P2 to P5 not run. Closed under option (c) of `evidence/owner-decisions-20261202c.md`
  (`evidence/owner-decisions-20261213.md`). T004 stays unticked and reopens with the terms.
  Correction 2026-12-22: T006 and T005 were never run; `evidence/t007-feasibility.json` (dated 2026-12-13,
  added by #1961) wrongly said passed and is corrected; the owner record of 2026-12-13 did not say so.
  Open owner question: ADR 0045 point 4 records the substrate as infeasible when gate evidence is missing, and the owner
  reading of 2026-12-02 (`owner-decisions-20261202d.md`, Limits) covers only a gate blocked by provider terms. Whether the two unrun gates fall under that reading (outcome stays
  blocked) or under point 4 (outcome infeasible) is for the owner. Until the owner answers, the outcome
  recorded by the owner on 2026-12-13 stays as recorded, no feasible claim may be made, and a feasible
  outcome needs T006, then T005, then T004 passed on then-current inputs.

## Phase P2 — adapter

- [ ] T008 (REQ-005 / SC-005 REQ-011 / SC-011): Job config builder: one container per trial, `-k`, resources, model, effort,
  fresh run id, SPEC-082 task ids, candidate hash check inside the container, export.
  The job config builder builds the trial image: a custom image with claude-code preinstalled and verified against the pinned release-manifest checksum is required before any Harbor result counts as evidence; no verdict may use trials with an unverified network install (owner, 2026-12-01, `evidence/owner-decisions-20261201.md`).
  Dependencies: T007 feasible. Target files: `agent_braid/harness_harbor.py`,
  `tests/test_harness_harbor.py`. Verification: procedure_008, then `quick`.
  Planned evidence: `evidence/t008-adapter.json`; obtained: none.
- [ ] T009 (REQ-007 / SC-007 REQ-008 / SC-008): ATIF ingestion: hash trajectories, map outcome classes (pass, fail, infra error,
  missing) with the SPEC-082 infra-error subclass of each infra error and each control
  reason fixed before data, keep every registered trial (refused input keeps its slot),
  keep the Harbor mean as a labelled descriptive field only.
  Dependencies: T007 feasible. Target files: `agent_braid/harness_atif.py`,
  `tests/test_harness_atif.py`. Verification: procedure_009, then `quick`.
  Planned evidence: `evidence/t009-atif.json`; obtained: none.

## Phase P3 — first job

- [ ] T010 (REQ-005 / SC-005): Run one small job on the first OD-5 host after an owner go; rerun it from its
  exported config. A smoke run: its trials are not part of the shadow agreement data or
  of a registered SPEC-083 comparison. Dependencies: T008 T009, SPEC-082 corpus available.
  Its trials use the T008 image: a custom image with claude-code preinstalled and verified against the pinned release-manifest checksum is required before any Harbor result counts as evidence; no verdict may use trials with an unverified network install (owner, 2026-12-01, `evidence/owner-decisions-20261201.md`).
  Target files: `scripts/har_harbor_job.py`. Verification: procedure_010.
  Planned evidence: `evidence/t010-job.json`, `evidence/t010-rerun.json`; obtained: none.
  Handoff 2026-12-23 (SPEC-082 T016, a delegated decision of a model agent, not an owner act): the
  SPEC-082 corpus manifest is `frozen` with SHA-256
  `abb4660ad734132096b3f438c2737c4e42013c53db31ce407f95ddf5ab905d37`
  (`specs/082-harness-task-qa-infra-controls/evidence/t016-freeze.json`). Zero tasks are eligible
  for gate use. This handoff starts no job and changes no dependency of this task.
- [ ] T011 (REQ-010 / SC-010): Negative controls: blocked network, missing credential, stale image, one trial
  each; each must end as an infra error with its reason code. Dependencies: T010.
  Target files: `scripts/har_harbor_job.py`. Verification: procedure_011.
  Planned evidence: `evidence/t011-controls.json`; obtained: none.

## Phase P4 — macOS shadow

- [ ] T012 (REQ-009 / SC-009): Register the shadow subset and agreement rule (OD-4) by hash before any shadow
  data and before the first contributing container trial. The rule states, per side,
  the planned trial count and minimum usable coverage, the treatment of ties, infra
  errors and missing outcomes, and an `inconclusive` state with its promotion
  consequence. Values (owner, OQ-3, 2026-11-30): 3 trials per task per side; a tie or a
  missing outcome is `inconclusive` and blocks promotion like a disagreement; a
  comparison with unmatched task, model or effort is `blocked` (OQ-5). Only a dated
  owner-signed record bound to task, candidate and evidence clears a block (OQ-4).
  Dependencies: T001 (OD-4, OQ-3 to OQ-5), T010. Target files: none (registration record).
  Verification: procedure_012.
  Planned evidence: `evidence/t012-shadow-registration.json`; obtained: none.
- [ ] T013 (REQ-009 / SC-009): Run the shadow subset on the real host under SPEC-065 containment after an owner go;
  apply the rule; record agreement, or disagreement with a promotion block.
  Dependencies: T012; both SPEC-065 records (qualification and host qualification)
  issued by the founder, unexpired, with trusted hashes that match, and an environment
  hash (OS build, Claude Code version and hash, module hashes, session kind) that
  matches the current host; the NC-11 pre-session check before every session. The
  2026-11-17 issuance lapses on 2026-12-17; one re-qualification is planned when T012
  is ready (decision 8 of `docs/development/FOUNDER_DECISIONS_20261130.md`).
  Shadow fidelity (OQ-5): effort passing and the tools the tasks need on the native path
  are folded into that single re-qualification and land in its pull request, not before
  (`agent_braid/harness_host_claude.py` is a SPEC-065 environment-hash input); until then
  an unmatched comparison is `blocked`.
  Target files: a separately reviewed shadow workload bridge outside the SPEC-065 hash
  inputs (a placeholder in the plan); the frozen launch path is unchanged. Verification: procedure_013.
  Planned evidence: `evidence/t013-shadow.json`; obtained: none.

## Phase P5 — report

- [ ] T014 (REQ-008 / SC-008 REQ-011 / SC-011): Feasibility and agreement report: gate results, job and rerun, controls,
  shadow outcome, limits; verdicts only via SPEC-083. Update
  `docs/tooling/HARNESSING.md` only if feasible. Dependencies: T011 T013.
  Target files: `docs/tooling/HARNESSING.md`. Verification: procedure_014.
  Planned evidence: `evidence/t014-report.json`; obtained: none.

## Phase P7 — carried from SPEC-050 T004

- [ ] T015 (REQ-003 / SC-003 REQ-009 / SC-009 REQ-011 / SC-011): Qualify deterministic helpers natively: pin helper hashes, run one contained helper on the macOS shadow or in a Harbor container, and adopt SPEC-050 `contracts/interface.md` §13.
  Carried from SPEC-050 T004, closed offline-only on 2026-11-23
  (`../050-braid-harness-adaptation/evidence/t004.json`). Refs: REQ-003 / SC-003 (pinned
  helper `(path, sha256)` pairs, nothing floating), REQ-009 / SC-009 (a helper run on the
  macOS host under ADR 0035 containment), REQ-011 / SC-011 (`executionAuthorization` false,
  owner go before the run). Dependencies: the SPEC-084 feasibility gates (T003 to T007,
  feasible), SPEC-050 T004, SPEC-049 T014, and a SPEC-065 re-qualification that adds the pinned helpers to
  the exec allow-list. Target files: none in this spec (helper pins, run record and §13
  adoption record). The separate SPEC-065 re-qualification, under its own review,
  supplies the helper pins to the qualified policy (today `qualified_policy` in
  `agent_braid/harness_hosts_native.py` adds none), issues new records under
  `specs/065-native-claude-containment/evidence/qualification/` without altering the
  historical ones, and only then fills `QUALIFIED_HELPERS` in
  `agent_braid/harness_tools.py`. Only a run inside SPEC-065 containment adopts §13; a
  Harbor container run is supplemental evidence (owner, OQ-6, 2026-11-30). Verification: procedure_015.
  Planned evidence: `evidence/t015.json`; obtained: none.
