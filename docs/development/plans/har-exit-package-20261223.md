<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# HAR closure and exit from research alpha: package (2026-12-23)

**Prepared, not declared.** Recommendation: **not ready; keep the label research alpha.** The evaluation found 0 of 13 rows met.

This is step 7 of the [closure order](har-closure-order-20261222.md) and item AXM-P of the [matrix](alpha-exit-matrix-20261222.md). It was written by a model agent (Claude Opus 5.6) under the owner's
[delegation of 2026-12-22](har-owner-delegation-20261222.md). It is not an approval, a review by a person, a release or a public claim. It
changes no label, version, tag or release. Closing a task or a milestone is tracking, not approval. Only the founder can declare or
decline the exit. `executionAuthorization` stays false.

It describes `develop` after the HAR.4 closing pull request (#2033), the two HAR.3 pull requests (#2034 and #2035) and the documentation
change of step 6 (#2036; this package merges after it). The GitHub operations of #2033 to #2035 ran on 2026-12-23. At 15:02Z GitHub showed HAR.4 (#37) closed with 0 open and 66
closed issues, HAR.3 (#23) closed with 0 and 41, and Deferred (#24) open with 94 and 34. The tracking audit of each of the three
milestones has no pending operation.

| Part | File | SHA-256 |
|---|---|---|
| Matrix, frozen | [alpha-exit-matrix-20261222.md](alpha-exit-matrix-20261222.md) | `e4a93be4afb947764f92ff2d6bf0283402ada90466b2354a29b1276e0b1385fa` |
| Freeze record | [alpha-exit-matrix-20261222-freeze.md](alpha-exit-matrix-20261222-freeze.md) | `428fc39f94a5309e5cb7178c60460b68d8de809db7794d3d86a3fe691743cd7a` |
| Addendum | [alpha-exit-matrix-20261222-addendum.md](alpha-exit-matrix-20261222-addendum.md) | `8cac7c5daf8ba183f23e05d416ca1dd50bc5b14a19a7d1d3ba46d583380e388e` |
| Evaluation of the 13 rows | [alpha-exit-evaluation-20261223.md](alpha-exit-evaluation-20261223.md) | `33204e17bdbb22ef86b83f7c21167914c0004c5486f42fd0f1da4c89242f7702` |
| Draft release record | [release-validation-record-DRAFT-not-declared-20261223.json](release-validation-record-DRAFT-not-declared-20261223.json) | `fbe7318e53d1cc88e6bddafbfb15b516d4b8f0a6bde0ba133e13f0f38a7221fd` |
| Draft compatibility statement | [section 5](#5-draft-compatibility-statement) of this file | – |
| Whole-product security review | not present: it must be made at a candidate commit, and there is none | – |

The addendum can grow; its hash is the one of this pull request.

## 1. Every HAR task and its end state

"HAR" means the milestones HAR.3 (#23) and HAR.4 (#37), as in the matrix. HAR.1 (SPEC-048, 15 of 15 tasks; SPEC-065, 16 of 16) and HAR.2
(SPEC-049, 14 of 14) were closed by the owner before this plan; see [STATUS](../../STATUS.md#evidence-boundaries-by-milestone).

- **Done**: the box is ticked in `tasks.md`. Most of this work is offline or synthetic. Done does not mean approved, qualified or
  activated.
- **Negative**: done, and the measured target was missed.
- **Inconclusive**: no HAR.3 or HAR.4 task ended this way.
- **Blocked**: a named act or an outside condition stops it. These tasks also moved to Deferred.
- **Moved**: not done, parked in Deferred with its issue open.

| Spec | Milestone | Tasks | Done | Negative | Inconclusive | Blocked | Moved |
|---|---|---|---|---|---|---|---|
| SPEC-050 capability portfolio | HAR.3; spec and T012 now in Deferred | 12 | 11 | 0 | 0 | 0 | 1 |
| SPEC-067 assurance profiles | HAR.3; parent closed | 13 | 13 | 0 | 0 | 0 | 0 |
| SPEC-080 read-only harness skill | HAR.3; spec and open tasks now in Deferred | 23 | 15 | 1 | 0 | 1 | 6 |
| SPEC-082 task QA and corpus | HAR.4; spec and open tasks now in Deferred | 16 | 12 | 0 | 0 | 0 | 4 |
| SPEC-083 capability and regression evaluations | HAR.4; spec and open tasks now in Deferred | 10 | 7 | 0 | 0 | 2 | 1 |
| SPEC-084 Harbor substrate | HAR.4; spec and open tasks now in Deferred | 15 | 4 | 0 | 0 | 1 | 10 |
| SPEC-085 promotion pointers | HAR.4; parent open in Deferred | 12 | 12 | 0 | 0 | 0 | 0 |
| SPEC-086 OTel GenAI telemetry | HAR.4; parent open in Deferred | 18 | 18 | 0 | 0 | 0 | 0 |
| SPEC-092 integrity guards | HAR.4; parent closed | 12 | 12 | 0 | 0 | 0 | 0 |
| **Total** | | **131** | **104** | **1** | **0** | **4** | **22** |

What did not come out of HAR.3 and HAR.4:

- The harness skill (SPEC-080) is not released, and cycle 2 measured nothing.
- SPEC-083 does not meet its exit criteria: no registration is sealed, no trial exists and there is no verdict. That was its central
  deliverable.
- No Harbor container, adapter, shadow run or report exists (SPEC-084).
- No SPEC-082 task is `qa-passed` (0 of 20), so H1 is not met. This is a feasibility result: the exploit agent had no venue.
- The parents of SPEC-085 and SPEC-086 stay open, because their evidence check failed although every task is ticked.

### SPEC-050: capability portfolio

| Task | End state | Note | Evidence |
|---|---|---|---|
| T001 | done | Contract frozen as an offline design | [interface.md](../../../specs/050-braid-harness-adaptation/contracts/interface.md) |
| T002 | done | – | [#1271](https://github.com/jayanez/agent-braid/pull/1271), recorded in [tasks.md](../../../specs/050-braid-harness-adaptation/tasks.md), line 9 |
| T003 | done | – | [#1273](https://github.com/jayanez/agent-braid/pull/1273), recorded in [tasks.md](../../../specs/050-braid-harness-adaptation/tasks.md), line 12 |
| T004 | done | Offline only; the native part is carried as SPEC-084 T015 | [t004.json](../../../specs/050-braid-harness-adaptation/evidence/t004.json) |
| T005 | done | – | [#1277](https://github.com/jayanez/agent-braid/pull/1277), recorded in [tasks.md](../../../specs/050-braid-harness-adaptation/tasks.md), line 21 |
| T006 | done | – | [#1278](https://github.com/jayanez/agent-braid/pull/1278), recorded in [tasks.md](../../../specs/050-braid-harness-adaptation/tasks.md), line 24 |
| T007 | done | Offline only; native concurrency was not delivered | [#1293](https://github.com/jayanez/agent-braid/pull/1293), recorded in [tasks.md](../../../specs/050-braid-harness-adaptation/tasks.md), line 27 |
| T008 | done | – | [#1275](https://github.com/jayanez/agent-braid/pull/1275), recorded in [tasks.md](../../../specs/050-braid-harness-adaptation/tasks.md), line 30 |
| T009 | done | The policy engine is disabled by default | [t009.json](../../../specs/050-braid-harness-adaptation/evidence/t009.json) |
| T010 | done | Advisory only | [t010.json](../../../specs/050-braid-harness-adaptation/evidence/t010.json) |
| T011 | done | – | [t011.json](../../../specs/050-braid-harness-adaptation/evidence/t011.json) |
| T012 | moved | Partially obtained; the human gates and the delta review are not obtained | [t012-disposition-20261223.json](../../../specs/050-braid-harness-adaptation/evidence/t012-disposition-20261223.json) |

### SPEC-067: assurance profiles

| Task | End state | Note | Evidence |
|---|---|---|---|
| T001 | done | – | [founder-decisions-20261102.json](../../../specs/067-assurance-profiles/evidence/founder-decisions-20261102.json) |
| T002 | done | – | [t002.json](../../../specs/067-assurance-profiles/evidence/t002.json) |
| T003 | done | – | [t003.json](../../../specs/067-assurance-profiles/evidence/t003.json) |
| T004 | done | – | [t004.json](../../../specs/067-assurance-profiles/evidence/t004.json) |
| T005 | done | – | [t005.json](../../../specs/067-assurance-profiles/evidence/t005.json) |
| T006 | done | – | [t006.json](../../../specs/067-assurance-profiles/evidence/t006.json) |
| T007 | done | – | [t007.json](../../../specs/067-assurance-profiles/evidence/t007.json) |
| T008 | done | – | [t008.json](../../../specs/067-assurance-profiles/evidence/t008.json) |
| T009 | done | H1 is registered and was never run | [t009.json](../../../specs/067-assurance-profiles/evidence/t009.json) |
| T010 | done | ADR 0036 | [0036-assurance-profiles.md](../../adr/0036-assurance-profiles.md) |
| T011 | done | Owner approval of 2026-11-22 with documented limits | [owner-review-2b48a5d6.json](../../../specs/067-assurance-profiles/reviews/owner-review-2b48a5d6.json) |
| T012 | done | After the approval, which does not cover this code | [t012.json](../../../specs/067-assurance-profiles/evidence/t012.json) |
| T013 | done | After the approval, which does not cover this code | [t013.json](../../../specs/067-assurance-profiles/evidence/t013.json) |

### SPEC-080: read-only harness skill

| Task | End state | Note | Evidence |
|---|---|---|---|
| T001 | done | – | [t001-owner-review.md](../../../specs/080-harness-skill-every-host/evidence/t001-owner-review.md) |
| T002 | done | – | [codex-t002-20261123.json](../../../specs/080-harness-skill-every-host/evidence/review/codex-t002-20261123.json) |
| T003 | done | – | [t003.json](../../../specs/080-harness-skill-every-host/evidence/t003.json) |
| T004 | done | – | [t004.json](../../../specs/080-harness-skill-every-host/evidence/t004.json) |
| T005 | done | – | [t005.json](../../../specs/080-harness-skill-every-host/evidence/t005.json) |
| T006 | done | – | [t006.json](../../../specs/080-harness-skill-every-host/evidence/t006.json) |
| T007 | done | – | [t007-opencode-schema.json](../../../specs/080-harness-skill-every-host/evidence/t007-opencode-schema.json) |
| T008 | done | – | [t008.json](../../../specs/080-harness-skill-every-host/evidence/t008.json) |
| T009 | done | – | [heldout-set.json](../../../specs/080-harness-skill-every-host/evidence/heldout-set.json) |
| T010 | negative | Target not met on any host: OpenCode 6 of 30 valid first attempts; safety stops on Claude Code and Codex | [t010-verdict-20261219.md](../../../specs/080-harness-skill-every-host/evidence/t010-verdict-20261219.md) |
| T011 | done | – | [t011.json](../../../specs/080-harness-skill-every-host/evidence/t011.json) |
| T012 | moved | Nothing recorded; no release decision exists | [t021-stop-20261223.json](../../../specs/080-harness-skill-every-host/evidence/t021-stop-20261223.json) |
| T013 | moved | Not run, because T012 has no record | [t021-stop-20261223.json](../../../specs/080-harness-skill-every-host/evidence/t021-stop-20261223.json) |
| T014 | done | – | [t014.json](../../../specs/080-harness-skill-every-host/evidence/t014.json) |
| T015 | moved | Not run; alpha.10 is not published | [t021-stop-20261223.json](../../../specs/080-harness-skill-every-host/evidence/t021-stop-20261223.json) |
| T016 | done | – | [owner-decisions-20261219c-p6-cycle2.md](../../../specs/080-harness-skill-every-host/evidence/owner-decisions-20261219c-p6-cycle2.md) |
| T017 | done | – | [t017.json](../../../specs/080-harness-skill-every-host/evidence/t017.json) |
| T018 | moved | Skill rewritten; "held-out leakage check not possible: no set" | [t018.json](../../../specs/080-harness-skill-every-host/evidence/t018.json) |
| T019 | done | – | [dev-set-freeze.json](../../../specs/080-harness-skill-every-host/evidence/dev/dev-set-freeze.json) |
| T020 | done | Driver frozen | [t020.json](../../../specs/080-harness-skill-every-host/evidence/t020.json) |
| T021 | blocked | Blocked on the Codex cap (case B); 0 sessions; not a result about the skill. Moved with the spec | [t021-stop-20261223.json](../../../specs/080-harness-skill-every-host/evidence/t021-stop-20261223.json) |
| T022 | moved | Not run; no held-out set exists | [t021-stop-20261223.json](../../../specs/080-harness-skill-every-host/evidence/t021-stop-20261223.json) |
| T023 | moved | Not run; no probe and no measured run | [t021-stop-20261223.json](../../../specs/080-harness-skill-every-host/evidence/t021-stop-20261223.json) |

### SPEC-082: task QA and corpus

| Task | End state | Note | Evidence |
|---|---|---|---|
| T001 | done | – | [t001-owner-review.md](../../../specs/082-harness-task-qa-infra-controls/evidence/t001-owner-review.md) |
| T002 | done | – | [codex-t002-20261123.json](../../../specs/082-harness-task-qa-infra-controls/evidence/review/codex-t002-20261123.json) |
| T003 | done | – | [t003.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t003.json) |
| T004 | done | – | [t004.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t004.json) |
| T005 | done | – | [t005-inventory.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t005-inventory.json) |
| T006 | done | – | [t006-partition.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t006-partition.json) |
| T007 | done | – | [t007-private-split.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t007-private-split.json) |
| T008 | moved | Public scope done (28 of 30 tasks built, 2 rejected as not expressible); the 7 private tasks are not built | [t008-tasks.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t008-tasks.json) |
| T009 | done | Public scope | [t009-oracle.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t009-oracle.json) |
| T010 | done | Public scope; the 27 tasks stay `qa-incomplete` | [t010-probes.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t010-probes.json) |
| T011 | done | Recorded as the task allows: the exploit agent did not run, because no venue exists. Not an exploit check | [t011-exploit-agent.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t011-exploit-agent.json) |
| T012 | moved | Public scope done (27 tasks); the private reviews do not exist | [t012-reviews.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t012-reviews.json) |
| T013 | moved | Public scope done (28 rows, every cutoff "not stated"); private rows and model cutoffs are missing | [t013-contamination.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t013-contamination.json) |
| T014 | done | – | [t014.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t014.json) |
| T015 | done | – | [t015-controls.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t015-controls.json) |
| T016 | moved | Freeze recorded by a delegated decision; the tick awaits the owner on the dependency reading | [t016-freeze.json](../../../specs/082-harness-task-qa-infra-controls/evidence/t016-freeze.json) |

### SPEC-083: capability and regression evaluations

| Task | End state | Note | Evidence |
|---|---|---|---|
| T001 | done | – | [t001-owner-review.md](../../../specs/083-capability-regression-evals/evidence/t001-owner-review.md) |
| T002 | done | – | [codex-t002-20261123.json](../../../specs/083-capability-regression-evals/evidence/review/codex-t002-20261123.json) |
| T003 | done | – | [t003-contract.json](../../../specs/083-capability-regression-evals/evidence/t003-contract.json) |
| T004 | done | – | [t004-fixtures.json](../../../specs/083-capability-regression-evals/evidence/t004-fixtures.json) |
| T005 | done | – | [t005.json](../../../specs/083-capability-regression-evals/evidence/t005.json) |
| T006 | done | – | [t006.json](../../../specs/083-capability-regression-evals/evidence/t006.json) |
| T007 | done | – | [t007.json](../../../specs/083-capability-regression-evals/evidence/t007.json) |
| T008 | moved | Not done by owner decision of 2026-12-01 | [t008-not-done-20261201.md](../../../specs/083-capability-regression-evals/evidence/t008-not-done-20261201.md) |
| T009 | blocked | Blocked on owner act (seal and ledger entry). Moved with the spec | [delegated-decisions-20261222.md](../../../specs/083-capability-regression-evals/evidence/delegated-decisions-20261222.md#s083-d5-t009-is-not-sealed) |
| T010 | blocked | No admissible trial source and no sealed registration; no verdict. Moved with the spec | [t010-not-run-20261222.md](../../../specs/083-capability-regression-evals/evidence/t010-not-run-20261222.md) |

### SPEC-084: Harbor substrate

| Task | End state | Note | Evidence |
|---|---|---|---|
| T001 | done | – | [t001-owner-review.md](../../../specs/084-harbor-evaluation-substrate/evidence/t001-owner-review.md) |
| T002 | done | – | [t002-codex.json](../../../specs/084-harbor-evaluation-substrate/evidence/review/t002-codex.json) |
| T003 | done | The one gate that passed (runtime and pinning) | [t003-runtime-pinning.json](../../../specs/084-harbor-evaluation-substrate/evidence/t003-runtime-pinning.json) |
| T004 | blocked | Blocked by provider terms; no authentication was tried. Moved with the spec | [t004-terms-check-20261222.md](../../../specs/084-harbor-evaluation-substrate/evidence/t004-terms-check-20261222.md) |
| T005 | moved | Never run; the record is a plan | [t005-cost.json](../../../specs/084-harbor-evaluation-substrate/evidence/t005-cost.json) |
| T006 | moved | Never run; the record is a plan | [t006-network.json](../../../specs/084-harbor-evaluation-substrate/evidence/t006-network.json) |
| T007 | done | Recorded outcome: blocked. Owner act of 2026-12-13; the record was corrected on 2026-12-22 | [t007-feasibility.json](../../../specs/084-harbor-evaluation-substrate/evidence/t007-feasibility.json) |
| T008 | moved | Not started: job config builder | [delegated-decisions-20261222.md](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md#s084-4-spec-084-moves-to-deferred) |
| T009 | moved | Not started: ATIF ingestion | [delegated-decisions-20261222.md](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md#s084-4-spec-084-moves-to-deferred) |
| T010 | moved | Not started: first job | [delegated-decisions-20261222.md](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md#s084-4-spec-084-moves-to-deferred) |
| T011 | moved | Not started: negative controls | [delegated-decisions-20261222.md](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md#s084-4-spec-084-moves-to-deferred) |
| T012 | moved | Not started: shadow registration | [delegated-decisions-20261222.md](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md#s084-4-spec-084-moves-to-deferred) |
| T013 | moved | Not started: shadow run | [delegated-decisions-20261222.md](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md#s084-4-spec-084-moves-to-deferred) |
| T014 | moved | Not started: report | [delegated-decisions-20261222.md](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md#s084-4-spec-084-moves-to-deferred) |
| T015 | moved | Not started: native helpers, with the native part of SPEC-050 T004 | [delegated-decisions-20261222.md](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md#s084-4-spec-084-moves-to-deferred) |

### SPEC-085: promotion pointers

| Task | End state | Note | Evidence |
|---|---|---|---|
| T001 | done | – | [t001-owner-review.md](../../../specs/085-harness-promotion-pointers/evidence/t001-owner-review.md) |
| T002 | done | – | [t002-codex-review.json](../../../specs/085-harness-promotion-pointers/evidence/t002-codex-review.json) |
| T003 | done | – | [t003-format.json](../../../specs/085-harness-promotion-pointers/evidence/t003-format.json) |
| T004 | done | – | [t004-module.json](../../../specs/085-harness-promotion-pointers/evidence/t004-module.json) |
| T005 | done | – | [t005-gates.json](../../../specs/085-harness-promotion-pointers/evidence/t005-gates.json) |
| T006 | done | – | [t006-rollback.json](../../../specs/085-harness-promotion-pointers/evidence/t006-rollback.json) |
| T007 | done | – | [t007-controls.json](../../../specs/085-harness-promotion-pointers/evidence/t007-controls.json) |
| T008 | done | – | [t008-cli-view.json](../../../specs/085-harness-promotion-pointers/evidence/t008-cli-view.json) |
| T009 | done | – | [t009-script.json](../../../specs/085-harness-promotion-pointers/evidence/t009-script.json) |
| T010 | done | – | [t010-skill.json](../../../specs/085-harness-promotion-pointers/evidence/t010-skill.json) |
| T011 | done | Synthetic fixtures only | [t011-rehearsal.json](../../../specs/085-harness-promotion-pointers/evidence/t011-rehearsal.json) |
| T012 | done | Owner decision: ship in the next alpha. Nothing is released | [t012-release.json](../../../specs/085-harness-promotion-pointers/evidence/t012-release.json) |

### SPEC-086: OTel GenAI telemetry

| Task | End state | Note | Evidence |
|---|---|---|---|
| T001 | done | – | [t001-owner-review.md](../../../specs/086-harness-otel-telemetry/evidence/t001-owner-review.md) |
| T002 | done | – | [t002-codex-review.json](../../../specs/086-harness-otel-telemetry/evidence/t002-codex-review.json) |
| T003 | done | – | [t003-adr-draft.md](../../../specs/086-harness-otel-telemetry/evidence/t003-adr-draft.md) |
| T004 | done | – | [t004-pin.json](../../../specs/086-harness-otel-telemetry/evidence/t004-pin.json) |
| T005 | done | – | [t005-contract-review.md](../../../specs/086-harness-otel-telemetry/evidence/t005-contract-review.md) |
| T006 | done | The planned `t006.json` was never committed; procedure_009 has no record | [t010.json](../../../specs/086-harness-otel-telemetry/evidence/t010.json) |
| T007 | done | – | [t007.json](../../../specs/086-harness-otel-telemetry/evidence/t007.json) |
| T008 | done | – | [t008.json](../../../specs/086-harness-otel-telemetry/evidence/t008.json) |
| T009 | done | – | [t009.json](../../../specs/086-harness-otel-telemetry/evidence/t009.json) |
| T010 | done | Its local `quick` step was not run | [t010.json](../../../specs/086-harness-otel-telemetry/evidence/t010.json) |
| T011 | done | – | [t011-noninterference.json](../../../specs/086-harness-otel-telemetry/evidence/t011-noninterference.json) |
| T012 | done | No timed `execute_tool` span could be shown (procedure_004) | [t012-h1-fixtures.json](../../../specs/086-harness-otel-telemetry/evidence/t012-h1-fixtures.json) |
| T013 | done | – | [t013-loopback-receipt.json](../../../specs/086-harness-otel-telemetry/evidence/t013-loopback-receipt.json) |
| T014 | done | – | [t014-docs.md](../../../specs/086-harness-otel-telemetry/evidence/t014-docs.md) |
| T015 | done | Owner adopted the mapping on 2026-12-17 | [t015-adoption-20261217.json](../../../specs/086-harness-otel-telemetry/evidence/t015-adoption-20261217.json) |
| T016 | done | – | [t016-capture.json](../../../specs/086-harness-otel-telemetry/evidence/t016-capture.json) |
| T017 | done | – | [t017-driver.json](../../../specs/086-harness-otel-telemetry/evidence/t017-driver.json) |
| T018 | done | The planned `t018-launch.json` does not exist; the launch evidence is in the measurement | [h1-real-measurement-20261217.json](../../../specs/086-harness-otel-telemetry/evidence/h1-real-measurement-20261217.json) |

### SPEC-092: integrity guards

| Task | End state | Note | Evidence |
|---|---|---|---|
| T001 | done | – | [t001-owner-review.md](../../../specs/092-harness-integrity-guards/evidence/t001-owner-review.md) |
| T002 | done | – | [t002.json](../../../specs/092-harness-integrity-guards/evidence/t002.json) |
| T003 | done | – | [t003.json](../../../specs/092-harness-integrity-guards/evidence/t003.json) |
| T004 | done | – | [t004.json](../../../specs/092-harness-integrity-guards/evidence/t004.json) |
| T005 | done | – | [t005.json](../../../specs/092-harness-integrity-guards/evidence/t005.json) |
| T006 | done | – | [t006.json](../../../specs/092-harness-integrity-guards/evidence/t006.json) |
| T007 | done | 72 of 72 correct on a synthetic corpus that the author labelled | [t007-trial.json](../../../specs/092-harness-integrity-guards/evidence/t007-trial.json) |
| T008 | done | – | [t008.json](../../../specs/092-harness-integrity-guards/evidence/t008.json) |
| T009 | done | – | [t009.json](../../../specs/092-harness-integrity-guards/evidence/t009.json) |
| T010 | done | – | [t010.json](../../../specs/092-harness-integrity-guards/evidence/t010.json) |
| T011 | done | – | [t011.json](../../../specs/092-harness-integrity-guards/evidence/t011.json) |
| T012 | done | – | [t012.json](../../../specs/092-harness-integrity-guards/evidence/t012.json) |

## 2. Delegated decisions, by impact

All of these were made by a model agent (Claude Fable 5.2) under the delegation, most with a second model agent that tried to refute them.
None is an owner decision. The full text, the reasons and the undo of each one are in its record.

### High impact: hard to undo, or they set what the owner now has to decide

| Decision | What it did | How to undo it |
|---|---|---|
| O6, [closure order](har-closure-order-20261222.md) | Created ten missing public task issues | Close each one with a comment that cites the record. Only the owner can delete an issue; the numbers are permanent |
| S080-D27, with S080-D20, S080-D21 and S080-D24, [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | Froze the cycle 2 driver, with declared limits on how it accounts Codex cost | No undo under this delegation. Only an owner decision on a re-freeze |
| S080-D26, with S080-D2 and S080-D25, [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | T021 did not start: the T023 reserve of USD 10.23 is above the ceiling of USD 9.00 | A later dated record under one of the two reopen conditions ([section 6](#6-owner-only-not-obtained)) |
| CLOSE-5-order and HAR4-close-scope, [closure order](har-closure-order-20261222.md) | Close HAR.4 and HAR.3 with their actual scope | Remove the title from `closed_milestones`, restore the description, apply, and reopen the milestone on GitHub |
| S084-4, S08x-O4, S050-carry and S080-D8, in the [SPEC-084 record](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md), the [SPEC-082 record](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md), the [SPEC-050 record](../../../specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md) and the [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | Move five specs whole to Deferred with their open tasks | Revert the tracking change, reopen the closed milestone (closure order, CLOSE-5-order), move the issues back by hand and run the guarded apply. Comments stay as history |
| HAR.4 parents, [HAR.4 parents record](../../../specs/086-harness-otel-telemetry/evidence/delegated-decisions-20261223.md) | SPEC-085 and SPEC-086 not closed and moved to Deferred; SPEC-092 closed | SPEC-092: set its state to `open` and apply. The other two: when the reopen condition holds, set the milestone back and the state to `closed`, and remove the pins |
| S082-D3 and S08x-D4, [SPEC-082 record](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) | Froze the public corpus manifest by a delegated act, where the schema names the owner | Revert the single freeze commit and remove the two dated lines. Nothing depends on the new hash until SPEC-083 T009 is sealed |
| S080-D1, [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | Replaced the owner's yes per batch with conditions that a program checks. No batch used them | Revert the amendment; the yes per batch of 2026-12-19 is then in force again |
| AXM-00 to AXM-13, AXM-V and AXM-P, [matrix](alpha-exit-matrix-20261222.md) | Drafted and froze the exit matrix | Supersede the file before adoption. After adoption only a founder record changes it |

### Medium impact: they settle a state or a rule, and a pull request undoes them

| Decision | What it did | How to undo it |
|---|---|---|
| S084-2, [SPEC-084 record](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md) | Corrected the T007 record, which said that two gates had passed. The outcome stays blocked | Revert the pull request; the earlier text stays in history |
| S084-1 and S084-3, [SPEC-084 record](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md) | T004 stays blocked by provider terms; T005 and T006 are not run | Revert the two terms files. For the gates: return the spec to an active milestone, get the owner's go and run |
| S050-T012 and S050-O5, [SPEC-050 record](../../../specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md) | T012 stays open; the delta model review is not run | Revert the refresh and disposition pull requests. Nothing ran, so there is nothing else to undo |
| S083-D5 and S083-D7, [SPEC-083 record](../../../specs/083-capability-regression-evals/evidence/delegated-decisions-20261222.md) | T009 is not sealed; T010 ends without trials | Delete the pre-seal sheet, the not-run record and the dated lines, and undo the move. Nothing was sealed or spent |
| S082-D1 and S082-D2, [SPEC-082 record](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) | Split the public and the private scope; add no adjudication | Undo the move and delete the dated lines. The adjudication record was not touched |
| S080-D5 and S080-D6, [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | Release rule for alpha.10 and the publication gate P-079. Not used: nothing was published | A new dated note or owner record. The driver parts follow the freeze above |
| S080-D3, S080-D7, S080-D13 and S080-D18, [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | End states for each way cycle 2 can stop | A later dated owner record supersedes a state |
| S080-D11, [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | One neutral paragraph in the CLI docstring before the freeze | Revert that pull request before any T021 authorization; the publication block of S080-D5 then applies |
| SPEC-067 parent, step 5 of the [closure order](har-closure-order-20261222.md) | Closed #879 on the existing owner approval | Set its state to `open` and apply |

### Low impact: instrument rules that no session has used, and housekeeping

| Decision | What it did | How to undo it |
|---|---|---|
| S080-D4, S080-D10, S080-D16 and S080-D19, [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | Rules for the independent prompt author and the prompt validator | The driver and the brief are frozen: a new brief or a driver change is an owner decision |
| S080-D9, S080-D12, S080-D14, S080-D15 and S080-D17, [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | Checks and classes of the launcher | The driver is frozen: only an owner decision on a re-freeze, or a dated owner record |
| S080-D22 and S080-D23, [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | Conditions to price Codex lower. They do not hold | Nothing to undo: the higher price is in force |
| S083-D6, [SPEC-083 record](../../../specs/083-capability-regression-evals/evidence/delegated-decisions-20261222.md) | The list of claims in [section 12](#12-claims-that-stay-forbidden) | Remove the `forbiddenClaims` blocks |
| S08x-D8, [SPEC-082 record](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) | Dated lines and comments for stale records | Reopen #1555 to #1557, undo the move of #1571 and remove the dated lines |

## 3. Actual spend and sessions

| Item | Limit | Used |
|---|---|---|
| OpenCode development sessions | 120 | 0 |
| Claude Code development sessions | 60 | 0 |
| Codex development sessions | 60 | 0 |
| Codex spend for SPEC-080 T021 and T023 | EUR 10 | EUR 0 |
| Author, probe and measured sessions (T022 and T023) | set in the [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | 0 |
| Uses of the private SPEC-083 split | 5 | 0 |

Source: the [T021 stop record](../../../specs/080-harness-skill-every-host/evidence/t021-stop-20261223.json) and the empty
[ledger](../../../specs/080-harness-skill-every-host/evidence/dev/ledger.json).

These figures cover this plan only. SPEC-080 T010 (cycle 1, measured on 2026-12-19) ran earlier: Codex with an OpenAI API key under an
owner limit of EUR 25, and Claude Code and OpenCode with a subscription token
([verdict](../../../specs/080-harness-skill-every-host/evidence/t010-verdict-20261219.md#run-identity)). Its cost is not stated here. The model agents that wrote and reviewed these records are not host sessions, and
their quota use was not measured.

## 4. Draft release record

[release-validation-record-DRAFT-not-declared-20261223.json](release-validation-record-DRAFT-not-declared-20261223.json) is the draft that AXM-P
item 3 asks for. It is outside `docs/releases/records`, names no candidate and declares no release. The check is a read-only function call,
because the script's own run reads only `docs/releases/records`:

```bash
python3 -c "import json; from scripts.validate_release_records import validate_record; print(validate_record(json.load(open('docs/development/plans/release-validation-record-DRAFT-not-declared-20261223.json'))))"
```

Result on 2026-12-23: `[]`, no failure. This is a check of form only. AXM-01 stays "not evaluable", because the row asks for the check at a
candidate commit.

| Item of `GOVERNANCE.md:41-46` | Place | State |
|---|---|---|
| Supported semantic and schema versions | [section 5](#5-draft-compatibility-statement) and the second `limits` entry | draft, not approved |
| Assurance levels implemented | third `limits` entry | not present |
| Known unsound or incomplete analyses | fourth `limits` entry | not present |
| Benchmark commit and environment | fifth `limits` entry | not present |
| Security-relevant changes | sixth `limits` entry | not present |
| Migration steps for breaking changes | seventh `limits` entry | not present |

An entry that says "not listed" or "not written" is a named place, not the item. The count is 0 of 6 items ready.

## 5. Draft compatibility statement

**Draft by an agent. Not approved, not a promise, and not to be cited before the founder approves it (AXM-10).** It lists what the
code has today.

| Surface | Versions today | Where |
|---|---|---|
| MCP tools of the plugin | `plugin-status`, `workspaces`, `analyze-work`, `analyze` and `prepare`. With the runtime enabled by the operator, also `status`, `execute`, `recover` and `verify` | `agent_braid/plugin_mcp.py:408`, `agent_braid/tooling_mcp.py:360-363` |
| `analyze-work` request | Kinds `aim`, `git` and `units`; envelope `0.1.0-alpha`, AIM records `0.2.0-draft`, units request `0.1.0-alpha`. Requests that alpha.7 accepts stay accepted | [request contract](../../../specs/069-aim-request-authoring/contracts/analyze-work-request.md), `docs/adr/0038-analyze-work-request-contract.md:70-72` |
| Workspace registry | Writes `agent-braid-plugin-registry/v0.2`; reads and migrates `v0.1` | `agent_braid/plugin_registry.py:17-18` |
| CLI | The top-level commands that `agent-braid --help` prints. No subset is marked as stable today | `agent_braid/cli.py` |

Open for the founder:

- **Notice period.** The proposal of AXM-10 is at least 180 days and at least one published release, whichever is longer. The agent sets no
  figure.
- **CLI scope.** Which commands the statement covers. Many are experimental.
- **Prompt aliases.** The SPEC-060 decision is due on 2027-04-25; until then the statement has to carry it as open.
- **Migration notes.** They need a candidate.

## 6. Owner-only, not obtained

No agent did, simulated or assumed any of these. "Owner" and "founder" follow the record that names the act.

### 6.1 The two questions that come first

**SPEC-084: is the substrate blocked or infeasible (ADR 0045 point 4)?** T005 and T006 were never run. ADR 0045 records the substrate as
infeasible when gate evidence is missing. The owner's reading of 2026-12-02 covers only a gate that provider terms block. The matrix
has this as item 40. The options:

- *Blocked stays.* The owner reads the two unrun gates as part of the same halt. SPEC-084 stays parked and can reopen.
- *Infeasible.* ADR 0045 point 4 applies as written. The evaluation stays on the laboratory path, and the parked tasks get
  cancellation records that the owner adopts.

**SPEC-050: the carried text**, word for word from S050-carry in the [SPEC-050 record](../../../specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md):

> SPEC-050 T012 (portfolio validation), task open, not approved. Recorded: offline portfolio refresh, pr result, GPT-6
> review of 2026-11-24 (accepted by the owner as the first half of D5). Not run: the delta model review; no host outside
> the laboratory machine was available to the agent. Open, owner-only: (a) D6 human usability observation, 20-30 guided minutes by a person,
> schedulable when alpha.10 with the SPEC-080 harness skill is published; if alpha.10 is not published it has no venue;
> (b) human review and founder approval of the portfolio (OQ-4); (c) a host for the delta model review, or the founder's
> reading of what counts as outside the laboratory host; (d) the founder's answer to OQ-3, whether the 2026-11-24 review
> meets D5 as amended; the Luna review was never obtained and owner decision 14 (re-send to Luna) is not fulfilled; (e) the
> founder's re-check of the SPEC-048 statement that Codex is absent; (f) whether owner decision 11 of 2026-12-13
> allows dated additions to the frozen reports and task list. None of this is approval.

### 6.2 Acts that reopen or finish a HAR spec

| Spec | Act | Record |
|---|---|---|
| SPEC-080 T021, first reopen act | A dated owner record, from the provider's side, that shows 30-minute cache writes (S080-D25). The conditions of S080-D23 and S080-D24 must then hold | [stop record](../../../specs/080-harness-skill-every-host/evidence/t021-stop-20261223.json) |
| SPEC-080 T021, second reopen act | A higher Codex cap in a dated record, together with a decision on a driver re-freeze | same |
| SPEC-080 T021, not a reopen act | A hard spend limit on the provider's side. It would only allow a new dated decision (S080-D26) | [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) |
| SPEC-080 build | The default build packages an unreleased harness skill. No build of `develop` is published until the owner decides | [STATUS, parked work](../../STATUS.md#parked-work-and-reopen-triggers) |
| SPEC-079 T009 and T010 | Classify the prompts with 0 of 3; then record the outcomes and release the tool change only after a passing real-session shadow check. Gate P-079 for alpha.10 waits for both | [SPEC-079 tasks](../../../specs/079-kind-choice-tool-fix/tasks.md) |
| SPEC-082 T008, T012 and T013 | The seven private tasks (build, checks, reviews, contamination rows) and the knowledge cutoffs of the models. New commitments go into a new manifest version. Any later disagreement is adjudicated only by the owner (REQ-008) | [SPEC-082 record](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) |
| SPEC-082 T016 | Confirm, or not, the reading that "T009–T015" is met when each of them has a recorded end state. The tick waits for it | [SPEC-082 record](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) |
| SPEC-082 OQ-1 | Whether `private-holdout` is added to `harness_verification.py` | [spec](../../../specs/082-harness-task-qa-infra-controls/spec.md) |
| SPEC-083 T009 | Seal the first registration and write its entry in the private ledger. It spends one of five uses; the agent recommends to seal only when a venue can run trials | [SPEC-083 record](../../../specs/083-capability-regression-evals/evidence/delegated-decisions-20261222.md) |
| SPEC-083 REQ-011 | Which text wins for a stopped run: the requirement or the contract. Also, the format has no field for the subset reports | [not-run record](../../../specs/083-capability-regression-evals/evidence/t010-not-run-20261222.md) |
| SPEC-083 trial source | Reopens when SPEC-084 T007 is unblocked, or when a laboratory bridge is admitted after 2027-01-14 with a new SPEC-065 qualification | [STATUS, parked work](../../STATUS.md#parked-work-and-reopen-triggers) |
| SPEC-084 T004 | Send, change or drop the [question about the provider terms](../../../specs/084-harbor-evaluation-substrate/evidence/t004-terms-question-draft-20261222.md). It is a draft and was not sent | [SPEC-084 record](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md) |
| SPEC-084 reopening | A new owner decision after a terms check that permits the route, or after the route changes; then T006, T005 and T004 in that order, each with its own owner go. T013 and T015 also need a SPEC-065 re-qualification by the founder | [STATUS, parked work](../../STATUS.md#parked-work-and-reopen-triggers) |
| SPEC-085 procedure_003 | Decide on record which repository texts count as a request for a pointer move, or have each listed text state when, where and the exact command. The search read `HARNESSING.md` before step 6 ([section 7](#7-known-stale-text)) | [search record](../../../specs/085-harness-promotion-pointers/evidence/procedure-003-requests-20261223.json) |
| SPEC-085 owner rehearsal | Run the pointer move once on a real terminal, with a real push and a real pull request. None of the three was exercised. No procedure asks for it, and it is not the reason the parent is open | [evidence index](../../../specs/085-harness-promotion-pointers/evidence/evidence-index-20261223.md) |
| SPEC-086 procedure_004 | Authorize code for timed tool events with a synthetic timed fixture, or amend the procedure in a dated record | [HAR.4 parents record](../../../specs/086-harness-otel-telemetry/evidence/delegated-decisions-20261223.md) |
| SPEC-086 procedures 008 and 009 | A record of the fixed v4 batch comparison with emission on and off, or a dated record that names the test that covers it; and a record of procedure_009. Both are needed with the act above | [HAR.4 parents record](../../../specs/086-harness-otel-telemetry/evidence/delegated-decisions-20261223.md) |
| SPEC-086 OD-8 | Name which alpha carries emission and which carries export | [spec](../../../specs/086-harness-otel-telemetry/spec.md) |

SPEC-083 T008 stays not done by the owner's decision of 2026-12-01. Nothing is asked again.

### 6.3 People, review and approval

- **D6 observation.** A real person uses the shipped harness skill for 20 to 30 guided minutes. It has no venue while alpha.10 is not
  published.
- **Luna review.** It was never obtained. Owner decision 14 of 2026-12-13, to send the packet again, is not fulfilled.
- **Portfolio.** Human review and founder approval (OQ-4), and the founder's answer to OQ-3.
- **Owner decision 11 of 2026-12-13.** Whether it allows dated additions to the frozen reports and task list, and a separate decision for
  items 14, 20 and 21 of the matrix.
- **SPEC-050 open questions.** OQ-11 to OQ-18 are open
  ([disposition](../../../specs/050-braid-harness-adaptation/evidence/t012-disposition-20261223.json)).
- **SPEC-067.** The approval of 2026-11-22 does not cover the code of T012 and T013. A review of that code is the owner's.
- **Human review of the specs.** `human_review` is `pending` in the `assurance.json` of SPEC-050, SPEC-080, SPEC-082 to SPEC-086 and
  SPEC-092. Closing their tasks, parents or milestones records no review.

### 6.4 Dates and qualifications

| Date | Act | Who |
|---|---|---|
| **2026-12-31** | SPEC-066 T406: mandatory review of the `advise` go. The packet date 2026-11-30 and the live date 2026-12-02 are past with no recorded decision. The mode stays `shadow`. **Wrong; see [section 14](#14-dated-correction-2026-12-24)** | owner |
| 2027-01-14T14:51:03Z | The SPEC-065 issuance lapses, as the founder decided on 2026-12-22. A re-qualification needs its own founder decision, a dated sheet and the owner's native steps | founder |
| 2027-04-25 | SPEC-060 T011: remove or extend the prompt aliases | owner (the spec names the founder as owner) |
| 2027-04-25 | SPEC-084 T004: read the provider terms again. An agent can read; only the owner can reopen | owner for the reopening |

### 6.5 Exit from alpha

The list of the evaluator is in the [evaluation](alpha-exit-evaluation-20261223.md#reserved-for-the-owner-or-founder): adopt or change the matrix,
waive a row, approve the release record and the compatibility statement, accept the security review, publish a candidate tag, authorize a
new measured run at the candidate, record SPEC-089 T001, and write the two GitHub texts.

## 7. Known stale text

These statements are known to be old or wrong and were not edited. The reason is given for each.

| Text | What is old | Why it stays |
|---|---|---|
| SPEC-067 `spec.md`, lines 9, 328, 348, 349, 361 and 368, and `validation-plan.md`, line 3 | T012 and T013 as open; procedures as not run | Owner decision 11; an edit of the spec would void the bound approval |
| SPEC-050 `spec.md`, `tasks.md` and `capability-report.md`; SPEC-048 `capability-coverage.md` | Tasks as pending; later work as missing | Owner decision 11 and S050-T012 |
| SPEC-082 `spec.md`, SPEC-049 `spec.md` and SPEC-048 `program.md` | Status text | Evidence records hold the hash of their bytes |
| `ARCHITECTURE.md:21` | ADR 0045 as Proposed, nothing implemented | Assurance records of other specs hold its hash |
| `docs/adr/0045-hybrid-harness-evaluation-substrate.md:114` and `docs/adr/0034-system-one-shadow-advisory-boundary.md:123-124` | "None has run"; old T406 dates | An edit under `docs/adr` needs the founder |
| `README.md`, native backend sentence; `agent_braid/harness_cli.py:14` and `:82` | Wait for the SPEC-049 T007 decision | Inputs of the frozen SPEC-080 CLI source digest |
| `validation-plan.md` of SPEC-085, SPEC-086 and SPEC-092, status lines | Few or no procedures with evidence | Named in the evidence check; not edited in the closing chain |
| SPEC-092 `capability-report.md` and `evidence/t012.json` | `quick` not run; five SPEC-065 files unchanged | Dated evidence; the [evidence index](../../../specs/092-harness-integrity-guards/evidence/evidence-index-20261223.md) corrects it |
| Line 3 of the `spec.md` of SPEC-050, SPEC-080 and SPEC-082 to SPEC-086 | Milestone HAR.3 or HAR.4 | Found late; item 51 of the addendum |
| `docs/STATUS.md`, rows outside HAR, and the other open items of the matrix list | See section 4.1 of the matrix and the addendum | Outside the HAR closure; AXM-02 stays not met |
| GitHub release body of alpha.9, and the repository description | "candidate, not published"; no OpenCode | Owner writes |

Two evidence records hold the hash of a file that the documentation change of step 6 edited. They are dated evidence and were not
edited. Each describes the bytes before step 6. No test compares these hashes. Noted on 2026-12-23:

| Record | File | Hash in the record | Hash after step 6 |
|---|---|---|---|
| [procedure-003-requests-20261223.json](../../../specs/085-harness-promotion-pointers/evidence/procedure-003-requests-20261223.json) | `docs/tooling/HARNESSING.md` | `4f37ddd9e4dee04e2ec7d3c63fac79dc966e45d394f6195494cf8d8217b45477` | `6520afd3d2b3b3d201da29a9fcb51e5fc0a27ab0ec404d8691e64fae85a733bc` |
| [t014-docs.md](../../../specs/086-harness-otel-telemetry/evidence/t014-docs.md) | `docs/tooling/TELEMETRY.md` | `3ff41f71df7d6cb23d2a08301dfd4171dd6bdf214e4a5f7f4532ab430ea88eee` | `78d9b21437ba4437f075ac421b1d0927aea4e8f562ed8bc99743c645f1121af0` |

- The two `HARNESSING.md` texts that the SPEC-085 record lists did not change. They moved from lines 113-115 and 162-163 to lines 134-136
  and 183-184. The full search was not run again.
- `t014-docs.md` also holds a hash of `HARNESSING.md` that was already old before step 6.

## 8. Row evaluation

The [evaluation](alpha-exit-evaluation-20261223.md) has the reason, evidence and missing parts of each row, with citations.

| Result | Rows |
|---|---|
| Met (0) | none |
| Not met (6) | AXM-02, AXM-06, AXM-10, AXM-11, AXM-12, AXM-13 |
| Not evaluable, counts as not met (7) | AXM-01, AXM-03, AXM-04, AXM-05, AXM-07, AXM-08, AXM-09 |

Under the date limit of AXM-06, all 13 rows of a package prepared before the two fixes read "not evaluable"; that is the label of
record. The split above is the evaluator's. The outcome does not change: 0 of 13 met.

No candidate can exist before 2027-01-14T14:51:03Z, because AXM-06 ties it to two fixes in files that are frozen until then. AXM-08 and the clone
check of AXM-09 also need a published candidate tag. Publishing one is a separate founder decision.

## 9. Edit list for a declared exit (not applied)

| Location | Label today |
|---|---|
| `README.md:14` | maturity badge and its alternative text |
| `README.md:481-482` | contract and package versions |
| `pyproject.toml:7`, `pyproject.toml:14` | package version and classifier |
| `agent_braid/__init__.py:4`, `scripts/verify_installed_tooling_v2.py:27` | package version |
| `scripts/build_native_plugin.py:27` | plugin version |
| `docs/STATUS.md:269` | "Research alpha." |
| `docs/STATUS.md:25-26` | plugin and package versions |
| `docs/tooling/PLUGIN_PACKAGE_README.md:11` | "research-alpha engineering package" |
| `SECURITY.md:5` | production readiness not established |
| `docs/tooling/README.md:6`, `docs/tooling/README.md:72` | "experimental source candidate", "experimental candidate" |
| `ARCHITECTURE.md:3-5`, `ARCHITECTURE.md:19` | experimental wording |
| GitHub repository description | "Experimental MCP/skills tooling", "remain gated" |

The places are those of AXM-P item 5, with the line numbers of this pull request. "Research alpha." in STATUS moved from line 235 to 269.

## 10. Side effects of those edits

Computed again when an edit is proposed. What a first search shows today:

- **Version tests.** `tests/test_spec060_release.py`, `tests/test_plugin_package.py` and `tests/test_plugin_update_rollback.py` pin the package or
  plugin version, and one of them pins a sentence of `README.md`.
- **Evidence that holds the current hash.** `pyproject.toml`: SPEC-072 and SPEC-075 records. `docs/tooling/NATIVE_PLUGINS.md`,
  `docs/tooling/PLUGIN_PACKAGE_README.md` and `scripts/build_native_plugin.py`: `t005.json` of SPEC-080. `verify_installed_tooling_v2.py`: two SPEC-060
  records. `SECURITY.md`: System One records. `README.md`: no file holds its current hash. Whether a check enforces each binding was
  not tested.
- **Assurance authorities.** An edit of `ARCHITECTURE.md` moves the authority hash of the current assurance records.
- **SPEC-080.** `README.md` and all of `agent_braid/` are inputs of the CLI source digest. An edit changes the pair that cycle 2 would
  measure.

## 11. Founder decision sheet

One dated answer. The agent recommends option 3, because no row is met.

1. **Declare** the exit. Under the matrix this needs 13 of 13 rows at one candidate commit, or a waiver by a dated founder
   record that names each row and the reason. No candidate exists today (section 8). A waiver cannot cover a requirement that the constitution or `GOVERNANCE.md` states as an obligation, unless the
   amendment procedure is followed. A waived row keeps its label, and the prepared outcome is then "not ready under the rule; N rows waived by the founder" (AXM-V, item 8).
2. **Decline** the exit, for any reason.
3. **Not ready: keep research alpha** (recommended). Unmet rows: all 13, as section 8 lists them.

If option 3 is chosen, the first owner or founder steps are: decide the T406 review by 2026-12-31 (done on 2026-12-24, section 14); answer the two questions of
section 6.1; choose one of the SPEC-080 reopen acts or none; then, after 2027-01-14, let the two security fixes merge so that a candidate can
exist. These steps alone meet no row. The full list is in section 6 and in the [evaluation](alpha-exit-evaluation-20261223.md#reserved-for-the-owner-or-founder).

## 12. Claims that stay forbidden

The 20 items of S083-D6, as in the [corpus freeze record](../../../specs/082-harness-task-qa-infra-controls/evidence/t016-freeze.json). They are bound to the
frozen manifest, SHA-256 `abb4660ad734132096b3f438c2737c4e42013c53db31ce407f95ddf5ab905d37`. Items 1 to 8 are about SPEC-082 batch 1, items 9 to 16
about any descriptive SPEC-083 registration or report, and items 17 to 20 about this closure. Nobody may claim:

1. That any task is `qa-passed`, or that H1 is met. The yield is 0 of 20.
2. That the 27 tasks are verified against exploits. The exploit agent is `not-run`.
3. That a private held-out split has been built, reviewed or checked for contamination. 7 tasks are pending.
4. That the holdout is identity-blind. It is private in content only.
5. That the tasks postdate any model's knowledge cutoff or are contamination-free. Every relation is "cutoff not stated".
6. Any statement about continuity or coordination work. The corpus is 37 of 37 `repair`.
7. That the adjudication is an independent review. The owner ruled as owner, and models drafted.
8. That the manifest passes full record validation. Two entries have no record.
9. The words "noninferior", "inferior", "inconclusive", "pass", "no regression" or "regression detected" as a result. `descriptive-only` is not a verdict.
10. `promotionEligible` true, or any use of the numbers to activate, promote or select a harness variant.
11. A comparison of an interval with the 0.10 margin as a gate outcome.
12. Any power statement for fewer than 20 tasks.
13. Conclusions on the whole, analysis or clean subset. The format has no field for them and the private tasks have no gap labels.
14. That a descriptive report closes T010 or meets the exit criteria of SPEC-083.
15. Tuning a parameter, the task list or k after seeing descriptive numbers and reusing the same split without a new registration and ledger use.
16. That SPEC-049 T014 or SPEC-086 H1 data are SPEC-083 trials.
17. That the owner froze the corpus, or that a manifest status `frozen` records an owner act. Any freeze in this cycle is a delegated decision labelled `model`.
18. That SPEC-082 T008, T012 or T013 are complete, ticked or approved. Their private scope is moved, not done.
19. That a closed issue or a closed milestone means approval, activation or an alpha exit.
20. That `t009-preseal-parameters-20261222.json` is a registration or a preregistration with force. It is an unsealed proposal.

## 13. What was not checked, and the content screen

- No row was evaluated again for this package. The text of the evaluation is the evaluator's.
- The end states come from `tasks.md` and the records named there. The evidence of the ticked tasks was not run or reviewed again.
- The full tracking audit is not clean. On `54324d31` it lists 52 pending operations, none for a HAR spec: SPEC-041 (2), SPEC-061 (8),
  SPEC-090 (15) and SPEC-091 (27).
- No plugin build, install, update, rollback or host session was made. No private store was read.
- Whether the other SPEC-065 items of the re-qualification packet are security defects, and what the SPEC-045 phrase refers to, stay open.
- The security review and the known-unsound list do not exist.

Screen for private content before the pull request, over the four new files of this package and `ROADMAP.md`:

```bash
grep -nE '/Users/|/home/|/private/|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|sk-[A-Za-z0-9]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|BEGIN [A-Z ]*PRIVATE KEY' \
  docs/development/plans/alpha-exit-matrix-20261222-addendum.md docs/development/plans/alpha-exit-evaluation-20261223.md \
  docs/development/plans/har-exit-package-20261223.md docs/development/plans/release-validation-record-DRAFT-not-declared-20261223.json ROADMAP.md
```

Result on 2026-12-23: one line, the pattern of this command itself in this file. No path, e-mail address, key or token was found. Account
names were checked by reading: the only one is the public repository owner in GitHub links. No private corpus content is included; the
private tasks appear only as a count.

## 14. Dated correction (2026-12-24)

Section 6.4 of this file, obligation O2 of the [matrix](alpha-exit-matrix-20261222.md), item 50 of the
[addendum](alpha-exit-matrix-20261222-addendum.md) and the [evaluation](alpha-exit-evaluation-20261223.md) say that SPEC-066 T406 had no recorded go or decision, or that the mode stays `shadow`,
or give no outcome. That was wrong on 2026-12-23. The promotion registry on the owner's machine, which the repository does not show, held a go for DP-1
dated 2026-12-16, and `advise` was effective there.

The owner made the mandatory review on 2026-12-24 and did not renew the go: DP-1 is back to `shadow`
([founder decision](../FOUNDER_DECISIONS_20261224.md)). This settles O1. The go came after both dates of O2;
whether it settles O2 is not evaluated here. The matrix, its addendum and the evaluation are not edited,
because this file records their hashes. No row was evaluated again: AXM-13 stays "not met", at least on part (c), and the outcome is the same.
