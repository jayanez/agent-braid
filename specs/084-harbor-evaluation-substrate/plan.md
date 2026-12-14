# Implementation plan: SPEC-084 Harbor evaluation substrate with a macOS shadow

## Approach

- **This PR.** Spec, plan, tasks, validation plan and assurance record. ADR 0045 is
  already drafted (Proposed). No code, no install, no job.
- **Gates first.** After T002, the four feasibility gates (credential, runtime and
  pinning, cost, network policy) run as owner-started, one-command checks, each after
  its own owner go, in the order T003, T006 (network), T005 (quota), T004
  (credential) (owner, OQ-1, 2026-11-30). The T003 isolated install has the owner's go of 2026-11-30
  (decision 7 of `docs/development/FOUNDER_DECISIONS_20261130.md`), which decides
  neither OD-1 nor T001. Each gate records pass or fail. Any fail records the
  substrate as infeasible (OD-6) and the later phases do not start. A gate blocked by
  the provider terms records "blocked" instead (OD-6, amended 2026-12-13): not a
  failure, reversible when the terms or the credential route change, and the later
  phases do not start either.
- **Verified agent image before evidence.** Harbor 0.27.0 installs claude-code at trial
  time through an unpinned bootstrap.sh. A custom image with claude-code preinstalled and verified against the pinned release-manifest checksum is required before any Harbor result counts as evidence; no verdict may use trials with an unverified network install (owner, 2026-12-01, `evidence/owner-decisions-20261201.md`). T008 builds that image; T010 and every later
  job use it. codex, opencode and pi are out of scope until their OD-5 turn.
- **Thin adapter layer.** Agent Braid builds and exports Harbor job configs, checks
  pins before launch, and ingests ATIF trajectories. It does not fork or vendor
  Harbor. Harbor runs from an isolated environment chosen under OD-2.
- **Statistics stay in Agent Braid.** Ingested records feed SPEC-083 decision rules
  through the SPEC-083 input contract (its planned `agent_braid/harness_regression.py`).
  The Harbor mean is stored only as a labelled descriptive field.
- **Shadow last.** The macOS shadow runs the OD-4 subset under SPEC-065 containment
  through a separately reviewed shadow workload bridge that is not a SPEC-065 hash
  input (as `agent_braid/harness_t014_native.py` was for SPEC-049 T014); the frozen
  launch path is unchanged. That path passes no effort (SPEC-065 accepted limit,
  T012-07), and the launches qualified so far used read-only tools. The owner's answer
  to OQ-5 (2026-11-30, `evidence/t001-owner-review-part2.md`) folds effort passing and
  the tools the tasks need into the single SPEC-065 re-qualification of decision 8; an
  unmatched comparison is `blocked`. The subset and rule (3 trials per side,
  `inconclusive` blocks, OQ-3) are registered before the first contributing trial on
  either side.

## Technical context

- Language and modules: Python modules under `agent_braid/` and scripts under
  `scripts/`, as named in "Affected files for the later code phase"; tests under
  `tests/`, run by the repository's validation profiles
  ([VALIDATION_PROFILES.md](../../docs/development/VALIDATION_PROFILES.md)).
- Harbor 0.27.0 and its adapters `claude-code`, `codex`, `opencode` and `pi` are
  external black boxes, pinned by version and digest (REQ-003); no code is vendored.
- Operator host: macOS, with a container runtime chosen under OD-2; on macOS the
  runtime is a Linux VM (spec, Risks).
- Shadow containment: ADR 0035 and SPEC-065, reached through a separate bridge.
- Statistics and verdicts: SPEC-083; task corpus and infra controls: SPEC-082.

## Data models

Record kinds this feature defines, each in the Agent Braid evidence format with
`executionAuthorization: false` (REQ-011); codec pattern from
`agent_braid/harness_records.py`:

- Job config (canonical form, hashed) and run envelope (run id, timestamps, execution
  provenance; outside the hash), REQ-005.
- Feasibility record per gate (pass, fail or not run), REQ-002 to REQ-004 and REQ-006.
- Trial record mapped from an ATIF trajectory (trajectory hash, task id, trial,
  attempt, candidate hash, resources, outcome class), REQ-007.
- Registered agreement rule, shadow record, promotion block and owner-signed
  explanation record, REQ-009.
- Owner go record (config hash, scope, maximum runs), REQ-011.

Evolution: the adapter modules and record formats are additive (see Rollback); SPEC-065
artifacts are unchanged. Versioning of the new formats is decided in T008 and T009.

## Constitution check

| Article | Obligation | How the plan meets it |
|---|---|---|
| 0 | Negative or inconclusive results are valid | Infeasible gates and shadow disagreement are recorded outcomes (H1, H2) |
| 4–7 | Effects declared and bounded | Phase network policy, pinned resources, no secret in images, EUR 0 |
| 12 | Isolation failures are systems problems | Containers per trial; negative controls fail closed as infra errors |
| 13, 14 | Evidence, not verdicts | Harbor mean is never a verdict; SPEC-083 rules decide |
| 15 | Tools carry effect semantics | Each job config declares phases, network and resources before launch |
| 19 | Real, measurable problem | Gates and the rerun check measure feasibility before any claim |
| 20 | Analysis and execution are separate | `executionAuthorization` false; each job needs an owner go |
| 24 | Semantics before production | Spec and review precede code and any install |

No MUST conflict found.

## Affected files for the later code phase (named, not edited here)

- New: `agent_braid/harness_harbor.py` (job config build, pin check, export).
- New: `agent_braid/harness_atif.py` (ATIF ingestion into evidence records).
- New: `scripts/har_harbor_gates.py` (one-command feasibility gates).
- New: `scripts/har_harbor_job.py` (owner-started job runner and rerun).
- New: `tests/test_harness_harbor.py`, `tests/test_harness_atif.py`.
- Read, not changed: `agent_braid/harness_quota.py` (quota stops),
  `agent_braid/harness_records.py` (codec pattern for new record formats),
  `agent_braid/harness_evaluation.py` (the SPEC-049 evaluator; it accepts only SPEC-049
  arm rows and is not the consumer of Harbor records).
- Frozen, untouched: `agent_braid/harness_containment_macos.py`,
  `agent_braid/harness_lab.py`, `agent_braid/harness_host_claude.py`,
  `agent_braid/harness_transport_claude.py` and the SPEC-065 launchers.
- Placeholder: a shadow workload bridge outside the SPEC-065 hash inputs, shaped by
  the OQ-5 answer (effort and tools through the SPEC-065 re-qualification).
- Deferred to the SPEC-065 re-qualification pull request (decision 8), not before: an
  account field in the quota record (OQ-2) and effort and tool passing on the native
  path (OQ-5). Both touch SPEC-065 environment-hash inputs.
- Documentation at the end: `docs/tooling/HARNESSING.md`. ADR 0045 is Accepted
  (2026-11-30, amended with A1 to A3).

## Phases

1. **P0 review.** T001 owner review and ADR 0045 decision; T002 Codex review.
2. **P1 gates.** Runtime and pinning, network policy, cost, credential, in that
   order (OQ-1). Stop on any failed gate.
3. **P2 adapter.** Job config builder with pin check, ATIF ingestion, tests with
   recorded fixtures (no network).
4. **P3 first job.** One small job on one host (OD-5), rerun from its exported
   config, negative controls.
5. **P4 shadow.** Register the OD-4 subset and agreement rule, run the shadow, apply
   the rule.
6. **P5 report.** Feasibility and agreement report; documentation update only if the
   substrate is feasible.

## Validation profile

- This PR touches only `specs/084-harbor-evaluation-substrate/`. The assurance
  record is a sensitive path, so `quick` escalates per
  [VALIDATION_PROFILES.md](../../docs/development/VALIDATION_PROFILES.md). Run
  `python3 -m scripts.validate_spec_kit`; the CI `validate` aggregate is the `pr`
  evidence.
- Exit criteria for this PR: `python3 -m scripts.validate_spec_kit` passes and
  `python3 -m scripts.check_spec_references specs/084-harbor-evaluation-substrate`
  reports 0 errors.
- Later code: targeted tests and `quick` while iterating; CI `pr` on the candidate.
  Gate checks and jobs are real-use evidence, captured separately from any profile.

## Rollback

- This PR: revert the spec folder.
- Later: the adapter modules are additive. Removing them and the isolated Harbor
  environment restores the current laboratory path. No stored state other than
  evidence records, which stay as history. SPEC-065 artifacts are unchanged.
