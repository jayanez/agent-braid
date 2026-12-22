# SPEC-065 re-qualification: decision packet (2026-12-22)

The 2026-12-15 issuance expires **2027-01-14T14:51:03Z**. This packet asked whether to renew it before that
date, or let it lapse and re-qualify once when a native run needs it. **Decided 2026-12-22: let it lapse**
([decision](#decision-2026-12-22)).

Not an authorization. No native step, merge of lab code or issuance follows from this packet. Every native step is
the owner's, and only the founder issues (NC-9). `executionAuthorization` stays false.

## Recommendation

**Let it lapse, and do one re-qualification when an open task needs a native run (option A).** No open task can use
a live issuance before 2027-01-14, and the pending fixes to the hashed lab files void any issuance made before them.
Two defects are outside those files and are fixed separately now (see the decision).

## State on 2026-12-22

| Fact | Source |
|---|---|
| Current records: containment `1c5b514b…`, host `aa0cc469…`, bundle `t009-20261215b`, 32 of 32 probes | [issuance](../../../specs/065-native-claude-containment/evidence/qualification/issuance-2026-12-15.json), [result](../../../specs/065-native-claude-containment/evidence/t009-20261215-result.md) |
| The twelve SPEC-065 paths frozen by policy (owner packet, section 3) have no commit on `develop` after #1981 (`5646dc7c`) | `git log -1 origin/develop -- <path>` per path |
| Host macOS is 27.2.1, build 26B131, as qualified | `sw_vers` |
| The operator's own Claude Code is 2.1.311; the lab pins its own 2.1.292. Whether the lab binary, account and token are intact is **not checked** (it needs `sudo`) | `claude --version`; the issuance |
| SPEC-065 has no open task. HAR.1 closed on 2026-12-15 | `tasks.md`, [STATUS](../../STATUS.md) |
| The standing rule `FD-20261114-STANDING` ended when HAR.1 closed, so any new issuance is a guided founder question | [owner packet, section 5](har-owner-packet-20261213.md) |

## Who needs a live issuance

| Consumer | State | Needs it before 2027-01-14? |
|---|---|---|
| SPEC-048 T008 (Claude profile, verdict T008-15) | Closed. The verdict lapses with the records by its own terms | No open work |
| SPEC-049 T014 cohort | Closed 2026-11-22 as inconclusive, 15 of 15 slots used | No |
| SPEC-086 H1 measurement | Done 2026-12-17 on 20 bound attempts; T015 adopted | No |
| SPEC-084 T013 (macOS shadow) | Open. Depends on T012, then T010, then T007 feasible. T007 recorded **blocked** ([provider terms](../../../specs/084-harbor-evaluation-substrate/evidence/t007-feasibility.json)) | No: it cannot start |
| SPEC-084 T015 (pinned helpers) | Open, with the same feasibility gates. It needs a re-qualification that *changes* the exec allow-list | No: a renewal does not serve it |
| SPEC-083 T010 (regression verdict) | Open. Its trials may come from "the existing laboratory", but it depends on T009, which waits for the SPEC-082 corpus freeze, and on SPEC-084 trial records | No: it cannot start |
| SPEC-080 cycle 2 (T018 to T023) | Open. Its hosts run under the SPEC-069 sandbox and the SPEC-080 driver, not the SPEC-065 lab | No dependency (gap G-C3 of the owner packet) |

Found by listing every unticked task in `specs/*/tasks.md` whose block names SPEC-065: only SPEC-084 T005, T013 and
T015. T005 reuses the quota code; it does not need a live issuance. That search misses tasks that need the lab without
naming SPEC-065; an independent review found one, SPEC-083 T010.

## Options

| | A. Lapse, one pass later (recommended) | B. Renew now, code unchanged | C. Fix and re-qualify now |
|---|---|---|---|
| What happens | The records expire. The backend refuses with `qualification-expired`. Section "One pass" runs when its trigger fires | One attempt on the current code, then a founder question. Same terms, about 30 more days | The deferred fixes merge, which voids the issuance at once; then one attempt and a founder question |
| Owner time | None now | About 1 to 2 hours at the Mac, going by the 2026-12-14 sheet | The same, after the fixes and their reviews |
| Quota | None | Up to 3 Haiku sessions, EUR 0 | Up to 3 Haiku sessions, EUR 0 |
| Gain | One attempt covers all the pending changes | A valid containment record for 30 days from the new issuance | The deferred defects are closed |
| Cost or risk | No native Claude lab session between the lapse and the next issuance. If a need appears, it waits for the whole pass. Defects in the hashed files stay open until then, possibly for long, because SPEC-084 has no date. A later pass is more likely to meet a new macOS build, a missing 2.1.292 binary or an expired token | No open task uses it, and the next fix voids it | SPEC-084's needs are still unknown, so a second pass is likely |

**Cost shared by all three.** The issuance alone does not allow native use. The Claude profile verdict (T008-15) is
bound to the 2026-12-15 records and lapses with them. After any new issuance, native use also needs a pull request
that re-pins the records and a new SPEC-048 profile decision. The last one followed a cohort of three units. The
owner time and quota rows above cover only the SPEC-065 attempt.

Option A repeats founder decision 8 of 2026-11-30 ("Dejar caducar, una sola pasada (Recomendado)",
[record](../FOUNDER_DECISIONS_20261130.md)). The owner departed from it once, on 2026-12-13, to close HAR.1 with a
valid record and to run the SPEC-086 H1 measurement. Both are done.

What a lapse does not change: past evidence and verdicts stay as written and historical, and nothing published
depends on the records. After a lapse, `docs/STATUS.md` and `docs/tooling/HARNESSING.md` need a dated edit; the second
is already stale, since it still gives the 2026-12-17 expiry.

## One pass: when, and what it carries

**Trigger.** The first of:
1. SPEC-084 T012 is ready to register, or T015 is ready to run (both need T007 to become feasible).
2. The owner approves another native lab run.
3. A security finding whose fix changes a hashed or pinned lab file, and that the owner wants closed before the next
   native run.

**Scope.** "Moves the hash" says whether the change voids an issuance by code. Five files are hashed into the
environment (`harness_containment_macos.py`, `harness_lab.py`, `harness_host_claude.py`,
`harness_transport_claude.py`, `harness_quota.py`). `harness_qualification_probes.py` enters through the probe
catalog. Four more are pinned by bytes (`UNHASHED` in `harness_hosts_native.py`). The two `har_t009_*` scripts are in
no hash the issuance binds. They are listed as inputs of the attempt in `evidence/t016.json`, and two SPEC-086 tests
pin their bytes, so changing the launcher needs a dated update of those pins.

| Item | Where | Moves the hash | Status |
|---|---|---|---|
| pr-1048, second part: `refusal_evidence` prints a credential-shaped refused value as if it were a reason code | `scripts/har_t009_attempt.py` | No | Decided 2026-12-22: separate pull request now (possible secret in output) |
| pr-1069: noise counts outside -1000..1000 are dropped | `scripts/har_t009_attempt.py` | No | Decided 2026-12-22: separate pull request now |
| pr-1049: a failed allowed compile drops the denied exit code | `harness_containment_macos.py`, `_compile_check` | Yes | Include |
| pr-1363: `model_matches` accepts equal non-string values | `harness_host_claude.py` | Yes | Include |
| A transport-side refusal does not name the failed start condition in `quota.json` | probe module, [result, section 2](../../../specs/065-native-claude-containment/evidence/t009-20261215-result.md) | Yes | Include |
| R-PURGE-7: refuse when a process of an earlier run survives | [re-check](../../../specs/065-native-claude-containment/evidence/recheck-t012-requal-20261214.md) | Yes, if fixed in the purge code | Decide at triage |
| CRED-05 first-init classifier; `sessionsStarted` cross-check; R-PURGE-3, -4 and -6; PROC-ESC-1 and -2; the `_session_row` failure that ends as `bundle-drift` | same re-check | To check | Decide at triage |
| T012-04 to T012-18 (T012-15, -17 and -18 change claim wording only); residuals R1 to R17 | [Codex review](../../../specs/065-native-claude-containment/evidence/review/codex-t012-20261118.json), [owner review](../../../specs/065-native-claude-containment/reviews/owner-review-a768e6d3.json) | Varies | Decide at triage |
| Quota account field, effort passing (also T012-07), tools the shadow needs, pinned helpers | [decisions 8, 16 and 19](../FOUNDER_DECISIONS_20261130.md) | Yes | Only if the trigger is SPEC-084 |

The four `pr-` rows come from
[reference-fixes-20261216.json](../../../specs/082-harness-task-qa-infra-controls/evidence/reference-fixes-20261216.json),
each reproduced there. That record calls `scripts/har_t009_attempt.py` a hash input. It is a recorded input of the
attempt, but not of the environment hash or the probe catalog, so changing it does not void the issuance by code, which
was the stated reason for deferring pr-1048 and pr-1069. The deferral itself is still an owner decision. The
pull request that changes a hashed file must also update the SPEC-092 boundary record that pins it.

**Fix now or later.** Separate question for the owner (decided: now): fix pr-1048 and pr-1069 now, in their own pull request.
- *Now (recommended):* it closes the possible secret in output and voids nothing by code. The driver is shared with the
  T008, T014 and H1 scripts, so it needs their tests and a security re-check of the touched lines.
- *With the one pass:* one review fewer, but the defect stays open with no date.

**The hashed files** stay unchanged on `develop` while the issuance is valid. After a lapse, their fixes could merge
under the normal review and merge rules, in one pull request or several, without voiding anything. No native session
runs on them before a new issuance.

**Procedure.** The steps of the [2026-12-14 sheet](har-065-requal-sheet-20261214.md) (merge, code copy, launcher,
check, run, copy, verify, issue) still apply, with a new commit, a new attempt label and the new hashes. Before
them, check with `sudo` that the lab account, the pinned 2.1.292 binary and the token still exist. A changed OS
build, Claude Code version or hash, profile, probe catalog, proxy or credential method is an NC-9 trigger and must
be named in the founder question.

## Decision (2026-12-22)

The founder decided both points as guided questions in the orchestrator session of 2026-12-22:

1. **Option A** ("Let it lapse (Recomendado)"). The 2026-12-15 issuance lapses on 2027-01-14T14:51:03Z. One re-qualification follows when a trigger
   above fires. It needs its own founder decision, a dated execution sheet and the owner's native steps.
2. **Fix now** ("Now, in a separate PR (Recomendado)"). pr-1048 (second part) and pr-1069 are fixed in their own pull request, tests first, with an
   independent security review of the changed lines. This replaces the 2026-12-16 deferral for these two items only.
   The other deferred items keep it.

Neither decision authorizes a native session, quota use, an issuance or a merge.
