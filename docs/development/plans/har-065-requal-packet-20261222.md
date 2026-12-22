# SPEC-065 re-qualification: decision packet (2026-12-22)

The 2026-12-15 issuance expires **2027-01-14T14:51:03Z**. This packet asks one question: renew it before that
date, or let it lapse and re-qualify once when a native run needs it.

Not an authorization. No native step, merge of lab code or issuance follows from this packet. Every native step is
the owner's, and only the founder issues (NC-9). `executionAuthorization` stays false.

## Recommendation

**Let it lapse, and do one re-qualification when an open task needs a native run (option A).** No open task can use
a live issuance before 2027-01-14, and the known fixes void any issuance made before them.

## State on 2026-12-22

| Fact | Source |
|---|---|
| Current records: containment `1c5b514b…`, host `aa0cc469…`, bundle `t009-20261215b`, 32 of 32 probes | [issuance](../../../specs/065-native-claude-containment/evidence/qualification/issuance-2026-12-15.json), [result](../../../specs/065-native-claude-containment/evidence/t009-20261215-result.md) |
| The twelve frozen SPEC-065 inputs have no commit on `develop` after #1981 (`5646dc7c`) | `git log -1 origin/develop -- <path>` per path |
| Host macOS is 27.2.1, build 26B131, as qualified | `sw_vers` |
| The operator's own Claude Code is 2.1.311; the lab pins its own 2.1.292. Whether the lab binary, account and token are intact is **not checked** (it needs `sudo`) | `claude --version`; the issuance |
| SPEC-065 has no open task. HAR.1 closed on 2026-12-15 | `tasks.md`, [STATUS](../../STATUS.md) |
| The standing rule `FD-20261114-STANDING` ended when HAR.1 closed, so any new issuance is a guided founder question | [owner packet, section 5](har-owner-packet-20261213.md) |

## Who needs a live issuance

| Consumer | State | Needs it before 2027-01-14? |
|---|---|---|
| SPEC-048 T008 (Claude profile, verdict T008-15) | Closed. The verdict lapses with the records by its own terms | No open work |
| SPEC-049 T014 cohort | Closed 2026-11-24, 15 of 15 slots used | No |
| SPEC-086 H1 measurement | Done 2026-12-17 on 20 bound attempts; T015 adopted | No |
| SPEC-084 T013 (macOS shadow) | Open. Depends on T012, then T010, then T007 feasible. T007 recorded **blocked** (provider terms, [T004 outcome](../../../specs/084-harbor-evaluation-substrate/evidence/t004-outcome.json)) | No: it cannot start |
| SPEC-084 T015 (pinned helpers) | Open, with the same feasibility gates. It needs a re-qualification that *changes* the exec allow-list | No: a renewal does not serve it |
| SPEC-080 cycle 2 (T019 to T023) | Open. Its hosts run under the SPEC-069 sandbox and the SPEC-080 driver, not the SPEC-065 lab | No dependency (gap G-C3 of the owner packet) |

Found by listing every unticked task in `specs/*/tasks.md` whose block names SPEC-065: only SPEC-084 T005, T013 and
T015. T005 reuses the quota code; it does not need a live issuance.

## Options

| | A. Lapse, one pass later (recommended) | B. Renew now, code unchanged | C. Fix and re-qualify now |
|---|---|---|---|
| What happens | The records expire. The backend refuses with `qualification-expired`. Section "One pass" runs when its trigger fires | One attempt on the current code, then a founder question. Same terms, about 30 more days | The deferred fixes merge, which voids the issuance at once; then one attempt and a founder question |
| Owner time | None now | About 1 to 2 hours at the Mac, going by the 2026-12-14 sheet | The same, after the fixes and their reviews |
| Quota | None | Up to 3 Haiku sessions, EUR 0 | Up to 3 Haiku sessions, EUR 0 |
| Gain | One attempt covers all the pending changes | Native lab runs stay possible for 30 days from the new issuance | The deferred defects are closed |
| Cost or risk | No native Claude lab session between the lapse and the next issuance. If a need appears, it waits for the whole pass | No open task uses it, and the next fix voids it | SPEC-084's needs are still unknown, so a second pass is likely |

Option A repeats founder decision 8 of 2026-11-30 ("Dejar caducar, una sola pasada (Recomendado)",
[record](../FOUNDER_DECISIONS_20261130.md)). The owner departed from it once, on 2026-12-13, to close HAR.1 with a
valid record. That reason no longer applies.

What a lapse does not change: past evidence and verdicts stay as written and historical, and nothing published
depends on the records.

## One pass: when, and what it carries

**Trigger.** The first of:
1. SPEC-084 T012 is ready to register (needs T007 to become feasible).
2. The owner approves another native lab run.
3. A security finding in the lab code that the owner wants closed.

**Scope.** Every item changes a hash input, so all of them ride on the same pull request:

| Item | Where | Status |
|---|---|---|
| pr-1048, second part: `refusal_evidence` prints a credential-shaped refused value as if it were a reason code | `scripts/har_t009_attempt.py` | Required: possible secret in output |
| pr-1069: noise counts outside -1000..1000 are dropped | `scripts/har_t009_attempt.py` | Include |
| pr-1049: a failed allowed compile drops the denied exit code | `harness_containment_macos.py`, `_compile_check` | Include |
| pr-1363: `model_matches` accepts equal non-string values | `harness_host_claude.py` | Include |
| A transport-side refusal does not name the failed start condition in `quota.json` | probe module, [result, section 2](../../../specs/065-native-claude-containment/evidence/t009-20261215-result.md) | Include |
| R-PURGE-7: refuse when a process of an earlier run survives | [re-check](../../../specs/065-native-claude-containment/evidence/recheck-t012-requal-20261214.md) | Decide at triage |
| CRED-05 first-init classifier; `sessionsStarted` cross-check | same re-check | Decide at triage |
| T012-04 to T012-18, except those already fixed; residuals R1 to R17 | [owner review](../../../specs/065-native-claude-containment/reviews/owner-review-a768e6d3.json) | Decide at triage |
| Quota account field, effort passing, tools the shadow needs, pinned helpers | [decisions 8, 16 and 19](../FOUNDER_DECISIONS_20261130.md) | Only if the trigger is SPEC-084 |

The four SPEC-082 rows come from
[reference-fixes-20261216.json](../../../specs/082-harness-task-qa-infra-controls/evidence/reference-fixes-20261216.json),
each reproduced there.

**Until then:** keep the twelve inputs unchanged on `develop` while the issuance is valid. After the lapse the fixes
may merge without voiding anything, but no native session runs on them before a new issuance.

**Procedure.** The steps of the [2026-12-14 sheet](har-065-requal-sheet-20261214.md) (merge, code copy, launcher,
check, run, copy, verify, issue) still apply, with a new commit, a new attempt label and the new hashes. Before
them, check with `sudo` that the lab account, the pinned 2.1.292 binary and the token still exist. A changed OS
build, Claude Code version or hash, profile, probe catalog, proxy or credential method is an NC-9 trigger and must
be named in the founder question.

## Decision requested

Choose A, B or C. For B or C, the agent prepares a dated execution sheet with the commit and hashes, and the owner
runs it. The latest sensible start is 2027-01-11: it leaves three days for a failed first attempt.
