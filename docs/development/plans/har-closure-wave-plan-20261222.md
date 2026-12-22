<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# HAR closure: wave plan (2026-12-22)

Plan to give every open HAR.3 (#23) and HAR.4 (#37) task a recorded end state, close both milestones with their real scope,
and prepare, not declare, an exit verdict from research alpha. Base: `develop` at `ba7588d4`. The owner approved the plan on
2026-12-22; the delegation, its limits and the approved readings are in the
[delegation record](har-owner-delegation-20261222.md). `executionAuthorization` stays false.

Closing is not approving. Each task ends as done, negative, inconclusive, blocked or moved to another milestone, with
evidence.

## Records of this wave

| Subject | Record |
|---|---|
| Delegation, limits, authorizations | [har-owner-delegation-20261222.md](har-owner-delegation-20261222.md) |
| Closure order and conditions | [har-closure-order-20261222.md](har-closure-order-20261222.md) |
| Alpha exit matrix (draft, not evaluated) | [alpha-exit-matrix-20261222.md](alpha-exit-matrix-20261222.md) |
| SPEC-080 cycle 2 start conditions and release rule | [delegated decisions](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) |
| SPEC-082 corpus closure | [delegated decisions](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) |
| SPEC-083 first registration | [delegated decisions](../../../specs/083-capability-regression-evals/evidence/delegated-decisions-20261222.md) |
| SPEC-084 terms, gates and deferral | [delegated decisions](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md) |
| SPEC-050 T012 | [delegated decisions](../../../specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md) |

## Verified state that shapes the plan

- SPEC-082: 0 of 20 tasks are `qa-passed`. 27 passed the local checks; the exploit agent never ran because it has no venue.
- SPEC-084: `evidence/t007-feasibility.json` says T005 and T006 passed; both records are plans that never ran.
- SPEC-083 T009: a seal needs an entry in the owner's private ledger and spends one of five uses.
- SPEC-080: the driver does not measure or stop on Codex spend. At the prudent price the T023 reserve exceeds the ceiling, so
  T021 can be blocked before it starts.
- SPEC-079 T009 and T010 are open, so its tool change, already on `develop`, may not ship in alpha.10.
- The push-triggered tracking audit fails on `develop`. HAR.1, SPEC-048 and SPEC-065 are closed on GitHub and open in
  `github-tracking.json`.

## Waves

One worktree and one writer per track. Each pull request gets an independent review by Claude Fable 5.2 that receives the diff
only, a green CI `validate`, and a squash merge without auto-merge.

| Wave | Track | Main files | Closes when |
|---|---|---|---|
| 0 | Delegation, decisions, plan, alpha matrix | `docs/development/plans/`, `specs/{050,080,082,083,084}-*/` | merged before any other pull request of the plan |
| 1 | A. SPEC-080 T019: development prompts and fixture | `evidence/dev/`, `tests/fixtures/` | frozen by hash, no overlap with the H80 set |
| 1 | B. SPEC-080 T020: scorer v2, budget, ledger, launcher; T022 author brief | `scripts/spec080_heldout_runs.py`, `scripts/spec080_cycle2_run.sh`, tests | cycle 1 evidence scores as recorded; every refusal has a test |
| 1 | C. Tracking reconciliation | `github-tracking.json`, its test, `docs/STATUS.md`, `docs/tooling/HARNESSING.md` | no pending operation on HAR records |
| 1 | D. SPEC-084 correction and literal terms re-read | `evidence/`, `scripts/har_harbor_gates.py` | record and script agree |
| 1 | E. SPEC-082 T016; SPEC-082 and SPEC-083 dispositions | `evidence/`, `corpus/manifest.json` (one field) | the six named suites pass |
| 1 | F. SPEC-050 T012: offline refresh and model review | `evidence/`, `review/`, `capability-report.md` | every finding triaged |
| 2 | SPEC-080 T021 and the end of T018 | `evidence/dev/` | skill frozen, or a recorded stop |
| 2 | HAR.4 closure | `docs/STATUS.md`, tracking | 0 open issues in #37 |
| 3 | SPEC-080 T022, then T023 | `evidence/heldout-set-2.json`, `evidence/heldout2-*.json` | verdict under the fixed rule |
| 4 | SPEC-080 T012, T013, T015; alpha.10 if the rule is met; HAR.3 closure | `docs/tooling/HARNESSING.md`, `agent_braid/harness_cli.py`, release notes | 0 open issues in #23 |
| 5 | Matrix evaluation, exit package, final report | `docs/development/plans/`, `ROADMAP.md` | 13 rows with citations |

Track C is the only writer of the tracking file and of `docs/STATUS.md`; the other tracks hand their changes to it. HAR.4 does
not wait for HAR.3. No pull request changes a file frozen by SPEC-065 before 2027-01-14T14:51:03Z.

## Caps

At most 120 OpenCode, 60 Claude Code and 60 Codex development sessions. Codex spend is at most EUR 10 for T021 and T023
together, with the T023 need reserved first. Claude Code and OpenCode run on the subscription only.

## Recorded, not in scope

- SPEC-066 T406 has a mandatory owner review by 2026-12-31 (S1.5).
- 11 SPEC-091 scenarios have no evidence in `assurance.json` (BL.6).
