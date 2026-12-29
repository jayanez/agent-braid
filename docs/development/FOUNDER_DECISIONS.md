# Founder decisions register

Index of the owner's (jayanez, founder) recorded decisions, in date order. The
decision text, the owner's verbatim answers and the recorded effects stay in the
dated source files linked below; this register only lists them. Several sources are
bound by path from `specs/*/assurance.json`, ADRs and `github-tracking.json`, so
they are kept in place unchanged. A decision here is a direction, scope or
administrative decision, not a scientific finding, review or acceptance.

Each source names its predecessor, so the chain is
2026-10-31 → 2026-11-01 → 2026-11-07 → 2026-11-08 → 2026-11-10 →
2026-11-30 → 2026-12-01 → 2026-12-24 (SPEC-066 T406) →
2026-12-24 ([pilot and beta](plans/beta-owner-delegation-20261224.md)). The earlier
[pending-closure packet](PENDING_CLOSURE_20261021.md) of 2026-10-21 is historical.

| Date | # | Decision (scope as recorded in the source) | Spec | Source |
|---|---|---|---|---|
| 2026-10-31 | 1 | Milestones with no open tasks: ADP.1 (#231), FC.2 (#510, #661), M0.5 trailing #10/#16 | SPEC-023, SPEC-045, SPEC-051, SPEC-002 | [FOUNDER_DECISIONS_20261031.md](FOUNDER_DECISIONS_20261031.md) (#796) |
| 2026-10-31 | 2 | Where blocked work goes | milestone `Deferred` | same |
| 2026-10-31 | 3 | System One S1.0–S1.4 | SPEC-028–033 | same |
| 2026-10-31 | 4 | M3.5 and FC.1 | SPEC-019, SPEC-034–037 | same |
| 2026-10-31 | 5 | PUB.1: SPEC-009 T009, the 7 cutover obligations | SPEC-009 | same |
| 2026-11-01 | 1 | System One after the 2026-10-31 deferral | SPEC-066 | [FOUNDER_DECISIONS_20261101.md](FOUNDER_DECISIONS_20261101.md) (0a251f8d) |
| 2026-11-01 | 2 | Native-only System One | SPEC-066 | same; [owner review](../../specs/066-system-one-shadow/owner-review-20261101.md) |
| 2026-11-01 | 3 | ADR 0034 | SPEC-066 | same |
| 2026-11-01 | 4 | Training data | SPEC-066 | same |
| 2026-11-01 | 5 | SC-006 | SPEC-066 | same |
| 2026-11-07 | 1 | Target | SPEC-069, SPEC-066 | [FOUNDER_DECISIONS_20261107.md](FOUNDER_DECISIONS_20261107.md) (#1151) |
| 2026-11-07 | 2 | SPEC-069 P3 | SPEC-069 | same |
| 2026-11-07 | 3 | Split of SPEC-069 work | SPEC-069 | same |
| 2026-11-07 | 4 | SPEC-066 T031 | SPEC-066 | same |
| 2026-11-07 | 5 | GitHub authority | SPEC-069, SPEC-066 | same |
| 2026-11-07 | 6 | Branch protection | repository | same |
| 2026-11-07 | 7 | Stale worktree | SPEC-066 | same |
| 2026-11-07 | 8 | Parallelism | SPEC-069, SPEC-066 | same |
| 2026-11-07 | 9 | Native-run credentials | SPEC-069 | same |
| 2026-11-07 | 10 | Native-run spend | SPEC-069 | same |
| 2026-11-07 | 11 | Pinned models (D9) | SPEC-069 | same |
| 2026-11-07 | 12 | Release | SPEC-069 T012 | same |
| 2026-11-08 | 1 | ADR 0039 accepted | SPEC-070 | [FOUNDER_DECISIONS_20261108.md](FOUNDER_DECISIONS_20261108.md) (#1164) |
| 2026-11-08 | 2 | ADR 0040 accepted | SPEC-070 | same |
| 2026-11-08 | 3 | ADR 0041 accepted; ADR 0042 stays proposed and deferred | SPEC-070 | same |
| 2026-11-08 | 4 | SPEC-071 OD-1 | SPEC-071 | same |
| 2026-11-10 | 1 | Next work | SPEC-071 | [FOUNDER_DECISIONS_20261110.md](FOUNDER_DECISIONS_20261110.md) (#1276) |
| 2026-11-10 | 2 | SPEC-071 T001 | SPEC-071 | same |
| 2026-11-10 | 3 | SPEC-071 REQ-014 | SPEC-071 | same |
| 2026-11-10 | 4 | SPEC-071 OD-2 | SPEC-071 | same |
| 2026-11-10 | 5 | Real host runs | SPEC-071 | same |
| 2026-11-26 | 1 | Deferred triage: SPEC-077 and #1473 closed as not planned | SPEC-077, HAR T014 | [deferred-triage-20261126.md](deferred-triage-20261126.md) |
| 2026-11-26 | 2 | Deferred triage: #1424 (Codex quota observer) closed as not planned | SPEC-044 (cancelled) | same |
| 2026-11-26 | 3 | Deferred triage: #1343 closed, superseded by SPEC-079 | SPEC-069, SPEC-079 | same |
| 2026-11-26 | 4 | Deferred triage: SPEC-033 T001/T005/T007 closed, partly covered by SPEC-066 | SPEC-033, SPEC-066 | same |
| 2026-11-26 | 5 | Deferred triage: SPEC-041 T008 rescued; T001/T006 and closure tasks kept | SPEC-041, SPEC-043 | same |
| 2026-11-26 | 6 | Deferred triage: SPEC-046 stays read-only and parked | SPEC-046 | same |
| 2026-11-26 | 7 | Deferred triage: System One, SPEC-076 and SPEC-060 kept with corrected reopen criteria | SPEC-028–033, SPEC-076, SPEC-060 | same |
| 2026-11-27 | 1 | SPEC-066 D8 moved: GO packet 2026-11-30 (was 2026-11-28), `advise` live 2026-12-02 on a go (was 2026-11-30), review 2026-12-31 unchanged | SPEC-066 T406 | [STATUS](../STATUS.md), [SPEC-066 tasks](../../specs/066-system-one-shadow/tasks.md) |
| 2026-11-30 | 1 | Harness wave target: HAR.1, HAR.3, HAR.4, SPEC-087 and M4.9 | SPEC-048, SPEC-050, SPEC-065, SPEC-067, SPEC-080–087 | [FOUNDER_DECISIONS_20261130.md](FOUNDER_DECISIONS_20261130.md) (#1843) |
| 2026-11-30 | 2 | Codex availability for the wave | SPEC-080–086 | same |
| 2026-11-30 | 3 | Start of the first wave | harness wave | same |
| 2026-11-30 | 4 | Parallelism: three derived tracks | harness wave | same |
| 2026-11-30 | 5 | Delivery authority: merge on green `validate` after three reviews; tracking scoped to milestones 21, 23, 37, 38 and the SPEC-087 records of 39 | harness wave | same |
| 2026-11-30 | 6 | SPEC-081 T001: spec and plan approved with the recommended options; OD-2, OD-3, OD-5 provisional until T004; OD-6, OD-7 deferred; OQ-1 open; T003 authorized | SPEC-081 | same |
| 2026-11-30 | 7 | SPEC-084 T003: go for the isolated install (pinned Harbor and adapters, images by digest); no job, no quota | SPEC-084 | same |
| 2026-11-30 | 8 | SPEC-065: let the 2026-11-17 issuance lapse on 2026-12-17; one re-qualification when SPEC-084 T012 is ready | SPEC-065, SPEC-084 | same |
| 2026-11-30 | 9 | SPEC-048 OQ-6: HAR.1 acceptance does not need Codex qualification | SPEC-048 | same |
| 2026-11-30 | 10 | SPEC-083 T008: approved one dated cross-reference line in the frozen SPEC-049 protocol | SPEC-083, SPEC-049 | same |
| 2026-11-30 | 11 | SPEC-086 REQ-009: measure first (T011), then decide the overhead limit | SPEC-086 | same |
| 2026-11-30 | 12 | SPEC-050 OQ-3: the 2026-11-24 review meets the first half of D5; delta review pending | SPEC-050 | same |
| 2026-11-30 | 13 | SPEC-082 T003: authority hash lines for four new schemas in the 22 `current`-mode assurance records | SPEC-082 and the 22 specs | same |
| 2026-11-30 | 14 | SPEC-084 OD-1: ADR 0045 amended with A1 to A3 and Accepted; A4 not adopted | SPEC-084, ADR 0045 | same |
| 2026-11-30 | 15 | SPEC-084 OQ-1: gate order T003, T006, T005, T004, T007 | SPEC-084 | same |
| 2026-11-30 | 16 | SPEC-084 OQ-2: one container trial is one D2 unit, bound to the credential's account; account field in the SPEC-065 re-qualification PR | SPEC-084 | same |
| 2026-11-30 | 17 | SPEC-084 OQ-3: 3 trials per side; tie or missing outcome is `inconclusive` and blocks promotion | SPEC-084 | same |
| 2026-11-30 | 18 | SPEC-084 OQ-4: only an owner-signed record clears a shadow block | SPEC-084 | same |
| 2026-11-30 | 19 | SPEC-084 OQ-5: effort and tools folded into the SPEC-065 re-qualification; unmatched shadow is `blocked` | SPEC-084, SPEC-065 | same |
| 2026-11-30 | 20 | SPEC-084 OQ-6: only a SPEC-065 containment run adopts SPEC-050 §13 | SPEC-084, SPEC-050 | same |
| 2026-11-30 | 21 | SPEC-084 OQ-7: one owner go per task (config hash, scope, maximum runs) | SPEC-084 | same |
| 2026-11-30 | 22 | SPEC-081 OQ-T002-1: wait for T004 before specifying the no-MCP fallback | SPEC-081 | same |
| 2026-11-30 | 23 | SPEC-081 OQ-T002-2: only Pi's `hosts.json` entry may change shared bytes; REQ-011 and SC-008 amended | SPEC-081 | same |
| 2026-11-30 | 24 | SPEC-081 OQ-T002-3: ThinkRail's host identity decided in the OD-6 ADR; Pi host by default | SPEC-081 | same |
| 2026-11-30 | 25 | SPEC-081 OQ-T002-4 and OQ-1: procedure_010 method accepted, joins the exit criteria | SPEC-081 | same |
| 2026-11-30 | 26 | SPEC-081 OQ-T002-5: mandatory native rows bound to the candidate hash gate release | SPEC-081 | same |
| 2026-11-30 | 27 | SPEC-081 OQ-T002-6: SC-006 amended to install/update refusal and uninstall residual | SPEC-081 | same |
| 2026-11-30 | 28 | SPEC-085 OQ-1: required CI check on the journal merge boundary | SPEC-085 | same |
| 2026-11-30 | 29 | SPEC-085 OQ-2: `adopted` gate is one same-scope T013 decision covering required strata; REQ-006 and SC-006 amended | SPEC-085 | same |
| 2026-11-30 | 30 | SPEC-085 OQ-3: corpus hash read from the repository; fresh or stale per pointer | SPEC-085 | same |
| 2026-11-30 | 31 | SPEC-085 OQ-4: typed count is the post-confirmation count; SPEC-083 n + 10 follow-up | SPEC-085 | same |
| 2026-11-30 | 32 | SPEC-085 OQ-6: owner script does branch, commit, push and pull request; SC-009 amended | SPEC-085 | same |
| 2026-11-30 | 33 | SPEC-085 OQ-7: count read from the controlling terminal only | SPEC-085 | same |
| 2026-11-30 | 34 | SPEC-085 OQ-5: view writes only the user-local telemetry store when opted in; SC-008 amended | SPEC-085 | same |
| 2026-11-30 | 35 | SPEC-085 OC-1: divergence rule confirmed as written | SPEC-085 | same |
| 2026-11-30 | 36 | SPEC-086 OQ-2: same ids on retry, receiver deduplicates; REQ-006 and SC-007 amended | SPEC-086 | same |
| 2026-11-30 | 37 | SPEC-086 OQ-1: narrow change of the `telemetry audit-logs` route | SPEC-086 | same |
| 2026-11-30 | 38 | SPEC-086 OQ-3: flagged gap with no substitute for unbound attempts | SPEC-086 | same |
| 2026-11-30 | 39 | SPEC-086 OQ-6: REQ-005 and REQ-006 amended | SPEC-086 | same |
| 2026-11-30 | 40 | SPEC-086 OQ-4: AT-2026-004 delta amended to egress at T015 | SPEC-086 | same |
| 2026-11-30 | 41 | SPEC-086 OQ-5: SC-001 disposition "amended" | SPEC-086 | same |
| 2026-11-30 | 42 | SPEC-086: loopback limited to literal `127.0.0.1` or `[::1]` | SPEC-086 | same |
| 2026-12-01 | 1 | SPEC-087 host-scan exception for `scripts/spec080_heldout_runs.py` (extends OD-5 of 2026-11-27; #1863) | SPEC-087, SPEC-080 | [FOUNDER_DECISIONS_20261201.md](FOUNDER_DECISIONS_20261201.md) |
| 2026-12-01 | 2 | SPEC-086: code authorized for T006 only; T007 onward needs a separate authorization | SPEC-086 | same |
| 2026-12-01 | 3 | SPEC-083 T008 not done: the SPEC-049 protocol line is not added (supersedes 2026-11-30 decision 10); SC-002 stays without whole-file hash evidence | SPEC-083, SPEC-049 | same |
| 2026-12-01 | 4 | SPEC-085 corpus hash = SHA-256 of the corpus manifest file bytes | SPEC-085 | same |
| 2026-12-01 | 5 | A SPEC-083 report names the registration seal hash; the SPEC-085 gate accepts only that | SPEC-083, SPEC-085 | same |
| 2026-12-24 | 1 | SPEC-066 T406: the DP-1 `advise` go of 2026-12-16 is not renewed; back to `shadow` | SPEC-066 | [FOUNDER_DECISIONS_20261224.md](FOUNDER_DECISIONS_20261224.md) |
| 2026-12-24 | 1–18 | Pilot and beta: matrix adopted with changes, AXM-11 waived, pilot and beta releases authorized under conditions, companion notices plugin, delegation to a tech lead agent. **Decision 2 (withdrawal of the SPEC-065 qualification) is not in effect** until a later dated record says so; that is the [record of 2026-12-29](plans/spec-065-withdrawal-20261229.md), in effect from its merge | SPEC-046, SPEC-048, SPEC-058, SPEC-059, SPEC-061, SPEC-065, SPEC-066, SPEC-079, SPEC-080, SPEC-089 and others | [beta-owner-delegation-20261224.md](plans/beta-owner-delegation-20261224.md) |

The 2026-11-08 record also points to program decisions L1–L5 in the
[BL program](../../specs/070-braid-lightning-foundations/program.md).

## Deferred triage 2026-11-26

Adversarial triage of the 72 open issues in milestone `Deferred` (#24) before the
tracking-sync phase. Facts, the per-issue matrix and the milestone description draft
are in [deferred-triage-20261126.md](deferred-triage-20261126.md). The owner chose, in
the words of the options selected: SPEC-077 and #1473, "Cerrar los 9 (Recomendado)";
#1424, "Cerrar not-planned (Recomendado)"; #1343, "Cerrar, superado por 079
(Recomendado)"; SPEC-033 T001/T005/T007, "Cerrar los 3, cubiertos en parte
(Recomendado)" (re-asked after a fact correction); SPEC-041, "T001/T006 parked, T008 rescate (Recomendado)"; closure
tasks, "Mantener parked con trigger (Recomendado)"; SPEC-043, "Parked con criterio
del record (Recomendado)"; SPEC-046, "Sí, solo lectura + parked (Recomendado)";
System One, "Parked con trigger corregido (Recomendado)"; SPEC-076, "Parked con
trigger (Recomendado)"; SPEC-060, "Parked con trigger y fecha (Recomendado)". Result:
14 issues to close as not planned, 1 rescued (#425 into SPEC-041), 57 kept. No GitHub
issue or milestone was changed; the next phase applies this.
