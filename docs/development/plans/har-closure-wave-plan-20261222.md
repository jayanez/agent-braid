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

- SPEC-082: no task is `qa-passed` (27 `qa-incomplete`, 3 `rejected`), against the 20 that a regression verdict needs. The 27
  passed the local checks; the exploit agent never ran because it has no venue.
- SPEC-084: `evidence/t007-feasibility.json` says T005 and T006 passed; both records are plans that never ran.
- SPEC-083 T009: a seal needs an entry in the owner's private ledger and spends one of five uses.
- SPEC-080: the driver does not measure or stop on Codex spend. At the prudent price the T023 reserve exceeds the ceiling, so
  T021 can be blocked before it starts.
- SPEC-079: its tool change is on `develop` and is not excluded from the alpha.10 candidate. Publication of alpha.10 is blocked
  until gate P-079 holds (S080-D6 item 2; it needs SPEC-079 T009 and T010, owner acts). It cannot hold under this delegation.
- The push-triggered tracking audit fails on `develop`. HAR.1, SPEC-048 and SPEC-065 are closed on GitHub and open in
  `github-tracking.json`.

## Waves

One worktree and one writer per track. Each pull request gets an independent review by Claude Fable 5.2 that receives the diff
only, no blocking finding, important findings fixed and reviewed again, every CI check green, no conflicts, and a squash merge
without auto-merge.

| Wave | Track | Main files | Closes when |
|---|---|---|---|
| 0 | Delegation, decisions, plan, alpha matrix | `docs/development/plans/`, `specs/{050,080,082,083,084}-*/` | merged before any other pull request of the plan |
| 1 | A. SPEC-080 T019: development prompts and fixture, with the `names-command` validator | `evidence/dev/`, `tests/fixtures/`, `scripts/spec080_prompt_set.py`, tests | frozen by hash, no overlap with the H80 set, zero `names-command` rejections under the validator that ships with this track (S080-D10; branch `har-080-t019-dev-set`, not on `develop` at this date) |
| 1 | B. SPEC-080 T020: scorer v2, budget, ledger, launcher; T022 author brief; the docstring edit of S080-D11 in its own pull request before the T020 freeze; then the candidate version before the first T021 authorization | `scripts/spec080_heldout_runs.py`, `scripts/spec080_cycle2_run.sh`, `agent_braid/harness_cli.py` (module docstring only), `scripts/build_native_plugin.py` (`VERSION`), tests | cycle 1 evidence scores as recorded; every refusal has a test; before the first T021 authorization, the two build pairs of S080-D6 item 6 are compared (one commit on two days; two commits with equal digests) |
| 1 | C. Tracking reconciliation | `github-tracking.json`, its test, `docs/STATUS.md`, `docs/tooling/HARNESSING.md`, `ROADMAP.md` (line 644) | no pending operation on HAR records; the HAR.3 description, `HARNESSING.md` and `ROADMAP.md` say "EUR 0 extra spend, except Codex spend of at most EUR 10 for SPEC-080 T021 and T023 (owner delegation of 2026-12-22)", on `develop` and, for the description, on GitHub, before the first T021 Codex session |
| 1 | D. SPEC-084 correction and literal terms re-read | `evidence/`, `scripts/har_harbor_gates.py` | record and script agree |
| 1 | E. SPEC-082 T016 freeze record; SPEC-082 and SPEC-083 dispositions | `evidence/`, `corpus/manifest.json` (one field) | the six named suites meet T016 condition (h) and the freeze is recorded; T016 stays unticked until the owner confirms the dependency reading (S082-D3) |
| 1 | F. SPEC-050 T012: offline refresh and disposition record. The delta model review is not run: the agent has no host outside the laboratory machine (O5) | `evidence/` (new dated files only; `capability-report.md`, `capability-coverage.md`, `tasks.md` and `spec.md` unchanged, S050-T012), `review/delta-packet-<date>.md` | refresh recorded; the review is listed as not obtained |
| 2 | SPEC-080 T021 | `evidence/dev/` | skill frozen, or a recorded stop in one case of O2 |
| 2 | HAR.4 closure; SPEC-082 and SPEC-083 move whole to Deferred (O4) | `docs/STATUS.md`, `docs/development/SPEC_MILESTONE_INDEX.md`, tracking | 0 open issues in #37 after the move |
| 3 | SPEC-080 T022, the end of T018 (its leakage check needs the new set), then T023 | `evidence/heldout-set-2.json`, `evidence/heldout2-*.json` | S4 checked before the probe authorization (S080-D5); verdict under the fixed rule, or a recorded stop in one case of O2 |
| 4 | SPEC-080 T012, T013, T015; alpha.10 is not published under this delegation, because gate P-079 cannot hold (S080-D6 item 2), so a pass is recorded as blocked (case H); HAR.3 closure, with SPEC-050 and, if a task is unticked, SPEC-080 moved whole to Deferred (O3) | `docs/tooling/HARNESSING.md`, release notes, `docs/STATUS.md`, `docs/development/SPEC_MILESTONE_INDEX.md`, tracking | 0 open issues in #23 after the move |
| 5 | Matrix evaluation, exit package, final report | `docs/development/plans/`, `ROADMAP.md` | 13 rows with citations |

O2 to O6 are the follow-up decisions listed at the top of the [closure order](har-closure-order-20261222.md), which gives the end
state of each SPEC-080 task for every way cycle 2 can stop. From the first T021 authorization until T015 is published or recorded
blocked, no pull request of this plan changes an input of the CLI source digest (S080-D6 in the SPEC-080 record; `README.md` and
all of `agent_braid/` are inputs), except the single change of a T021 iteration. T013 therefore only checks the
docstring of `agent_braid/harness_cli.py`, which is edited before that window (S080-D11).

Some texts of these records wait for a dated line of the tech lead agent. The heads of the
[closure order](har-closure-order-20261222.md), the [alpha exit matrix](alpha-exit-matrix-20261222.md), the
[SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) and the
[SPEC-082 record](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) name each text and
the step that does not start before its line exists.

Track C is step 0 of the closure order; the only issues it creates are the ten of O6. Track C is the only writer of the
tracking file and of `docs/STATUS.md`; the other tracks hand their changes to it. HAR.4 does
not wait for HAR.3. No pull request changes a file frozen by SPEC-065 before 2027-01-14T14:51:03Z.

## Caps

At most 120 OpenCode, 60 Claude Code and 60 Codex development sessions. Codex spend is at most EUR 10 for T021 and T023
together, with the T023 need reserved first. Claude Code and OpenCode run on the subscription only.

## Recorded, not in scope

- SPEC-066 T406 has a mandatory owner review by 2026-12-31 (S1.5).
- 25 of 58 SPEC-091 scenarios have no obtained evidence in `assurance.json`; 11 of them belong to ticked tasks (BL.6).
