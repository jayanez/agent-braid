# SPEC-084: Validation plan

Status: draft; no procedure has obtained evidence. Each procedure records the
candidate commit, input hashes, command, exit, outcome and limits. A passing check
does not prove safety, fidelity or utility and is not approval.

| Procedure | Scenario | Method | Pass | Negative control / failure |
|---|---|---|---|---|
| procedure_001 | SC-001 | owner review record (T001) | ADR 0045 accepted, amended or rejected; OD-1 to OD-6 decided or deferred | review treated as a go for a job |
| procedure_002 | SC-001 | Codex read-only review, raw output kept (T002) | every finding triaged with a reason | findings dropped without a reason |
| procedure_003 | SC-003 | pin check on a job config (T003) | runtime version, Harbor and adapter versions with artifact digests, and image digests present and matching; floating tag refuses | a `latest` tag, or a missing or mismatched runtime, Harbor, adapter or image pin, accepted |
| procedure_004 | SC-002 | credential scan of every SC-002 surface that applies to the OD-3 route (T004) | auth works and no credential found | a synthetic token planted in any applicable surface is not detected, or the gate passes with a required surface unscanned |
| procedure_005 | SC-004 | quota stop check with stale, missing and over-cap readings (T005) | batch does not start; stop recorded | batch starts on a stale reading |
| procedure_006 | SC-006 | network probes per phase in the actual trial and verifier on the pinned runtime (T006) | permitted install and agent paths connect to a reachable control endpoint; off-allowlist and verifier connections denied and logged per phase | a probe connects, or the gate passes on missing or inconclusive enforcement evidence |
| procedure_007 | SC-002, SC-003, SC-004, SC-006 | feasibility record (T007) | each gate run cites its evidence; gates after a failed one are marked not run; any fail yields infeasible | P2 started after a failed gate |
| procedure_008 | SC-005, SC-011 | `tests/test_harness_harbor.py` (T008) | configs complete; config hash stable across run envelopes; candidate hash mismatch refuses; a launch without a recorded owner go that covers it refuses; `executionAuthorization` false | missing resource field accepted, or a launch without a covering owner go starts |
| procedure_009 | SC-007, SC-008 | `tests/test_harness_atif.py` on recorded fixtures (T009) | classes and SPEC-082 subclasses kept; hash matches; missing stays missing; every registered trial appears once, refused input with its reason | missing reward counted as 0 or as pass, or a refused trajectory drops its registered trial |
| procedure_010 | SC-005 | job plus rerun from exported config (T010) | identical config hash, digests, resources, model, effort, candidate; new run id and nonce per trial; fresh workspace and empty caches recorded | cached result reused, or a result carrying an earlier trial's nonce accepted |
| procedure_011 | SC-010 | three injected controls (T011) | each ends as an infra error with its reason code and SPEC-082 subclass; a prelaunch refusal is bound to its registered attempt | a control counted as agent failure |
| procedure_012 | SC-009 | registration hash before contributing data (T012) | hash recorded before the first contributing container or shadow trial; the rule defines trial counts, coverage, ties, infra errors, missing outcomes and `inconclusive` | rule edited after a result is seen, or a T010 trial counted |
| procedure_013 | SC-009 | shadow run and agreement rule (T013) | per-task agreement recorded; disagreement sets a block | block cleared without a matching explanation record, or a shadow session started on an expired or drifted SPEC-065 qualification |
| procedure_014 | SC-008, SC-011 | report review (T014) | verdicts cite SPEC-083 rules; no pointer or registry write | Harbor mean quoted as a verdict |
| procedure_015 | SC-003, SC-009, SC-011 | helper qualification carried from SPEC-050 T004 (T015): pinned helper `(path, sha256)` pairs in the re-qualified exec allow-list, one contained helper run after an owner go, §13 adoption record | every helper pinned by path and hash; the run stays inside containment with no network; `executionAuthorization` false | an unpinned or hash-mismatched helper runs, or a helper runs before the re-qualification or without an owner go |
