<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Open findings in the files that SPEC-065 pins (2026-12-29)

Status: triage, by reading and small tests on a copy. No pinned file is edited, and decision 2 of the
[owner's delegation](beta-owner-delegation-20261224.md) is **not** put in effect here. The verdicts are the author's
proposal (Claude Opus 5.6), corrected on the same day after one independent model review. That review questioned some
verdicts; it did not sign each "no". AXM-06 (a) asks for a reviewer beside each one, and there is none yet.

Code read: `4f6af927`. The ten `agent_braid` files are byte-identical to the published source `10c36e9f`, so each open
finding is also in `0.1.0-alpha.10`.

## Result

- `pr-1049`, `pr-1363` and R1 to R4 are all still in the code.
- R2, R3 and R4 are security-relevant and medium. AXM-06 (a) names only `pr-1049` and `pr-1363`, but its rule covers R2,
  R3 and R4 too: fixing the two named findings is not enough.
- Fourteen lows are also proposed as security-relevant (tables 2 and 3). AXM-06 has no severity floor, so they count.
- No packaged command reaches the code of R2, R3 or the lows of the containment, transport, quota and probe modules.
  AXM-06 gives no exception for that.
- A trial of the corrections on a copy broke four to six test methods, and the one of N1 three more, all because they name
  bytes or old behaviour.
- R2 has no tried correction and needs a small design first. R5, PROC-ESC-1 and DRV-13 have no known code correction, so
  the owner must decide what AXM-06 asks for them.

## The files

| Group | Files | What binds the bytes |
|---|---|---|
| Hashed (5) | `harness_containment_macos.py`, `harness_lab.py`, `harness_host_claude.py`, `harness_transport_claude.py`, `harness_quota.py` | the environment hash of the qualification |
| Catalog (1) | `harness_qualification_probes.py` | `CATALOG_SHA256` (line 953) |
| Pinned (4) | `harness_manifest.py`, `harness_context.py`, `harness_observation.py`, `system_one.py` | `UNHASHED`, `harness_hosts_native.py:43-48` |
| Attempt (2) | `scripts/har_t009_attempt.py`, `scripts/har_t009_launch.sh` | `t016.json` has the inputs of the attempt: the current bytes of the launcher, but the **old** bytes of `har_t009_attempt.py`. Its current bytes are in `specs/082-harness-task-qa-infra-controls/evidence/reference-fixes-20261222.json`. `tests/test_har_otel_h1_launch.py:33-42` pins both files, and `tests/test_har_t008_launch.py:28` the launcher |

The first ten are in the plugin and in the wheel. The two scripts are in neither. By the static import graph,
the command line reaches `harness_lab`, `harness_host_claude`, `harness_manifest`, `harness_context`, `harness_observation`
and `system_one`; the plugin server reaches only `system_one`. Containment, transport, quota and probes are reached only
from `harness_hosts_native.py`, `harness_t014_native.py` and `scripts/har_*`. No open finding is about `system_one.py`,
`harness_context.py` or `har_t009_launch.sh`.

## How to read the tables

- **Security-relevant**: the matrix does not define it. Used here: the defect weakens, or hides a breach of, a protection
  that the threat model of `SECURITY.md` or a requirement of SPEC-065 names. False evidence of a declared limit counts,
  because `SECURITY.md` names trace tampering and certificate confusion. "Only code in the same process can do it" is not a
  reason for "no": it also holds for R2 and R3.
- **Shown**: `test` = a small test on the unchanged code gave the behaviour; `read` = seen in the code only.
- **Trial**: `yes` = a correction was made on a copy and the same test no longer gave the behaviour.
- Short names: C containment, H host_claude, T transport, Q quota, P qualification_probes, M manifest, O observation.
- Every row of tables 1 to 3 is in a packaged file, except where it says otherwise.

## Table 1. The six named findings

| Id | What it is | Place | Shown | Security-relevant | Severity and reason |
|---|---|---|---|---|---|
| pr-1049 | A failed profile compile raises before the exit codes are recorded: `profile-compile-failed` with empty evidence | C:1789-1816, record at 1815 | test | no: the launch is still refused | low: only the diagnosis is lost |
| pr-1363 | `model_matches` answers true for two equal values that are not text (`None`, `7`) | H:67-72, call at H:451 | test | no: `run_claude` skips a null model. One script reaches it with two null values (`host_summary`, `scripts/har_t008_unit.py:266`), and it shows a null model either way | low: a wrong contract, with no wrong result today |
| R1 | A CPU, memory or disk stop is not named in `ClaudeHostResult`; the reader sees only a missing result | H:184-193, H:463-488 | test | no: the run is not accepted, and the backend's own evidence has the reason | medium, as recorded: a limit stop looks like a host failure |
| R2 (T012-10) | "One attempt" is a flag of one object. Two transports with one manifest (`maxNativeSessions` 1) both ran | T:153, T:229-230; shape check only at M:52-64 | test | **yes**: a session is a paid call that must not repeat | medium: the cohort drivers count sessions themselves, the library does not |
| R3 | The transport checks the program name, `env_deny` and the prompt hash, not the other arguments. `--dangerously-skip-permissions` reached a fake launcher | T:231-238 | test | **yes**: a caller can remove the tool and permission limits | medium: the sandbox still applies, and `run_claude` builds the right plan |
| R4 (T012-12) | Text of the session is redacted only against the secrets that the caller lists. A made-up token of a known shape stayed in the observation | H:330-338, O:142 | test | **yes**: a credential can reach a stored record | medium: the drivers pass the account's credentials; an unlisted one passes |

### Corrections of table 1

| Id | Change | Trial | Tests to add or change |
|---|---|---|---|
| pr-1049 | C: record the exit codes that exist inside the `finally` block | yes | `test_harness_containment_macos`: refusal with `compileExit` |
| pr-1363 | H: return false unless both values are text | yes | `test_harness_host_claude`: equal non-text values |
| R1 | H: field `limit_exceeded` in `ClaudeHostResult` and in its document, filled only from `cpu`, `memory`, `disk` | yes | `test_harness_host_claude`: each stop named |
| R2 | T: take a lasting claim for the attempt before the launch (an exclusive file, or the run journal). Where it lives and who clears it is not decided | **no** | `test_harness_transport_claude`: a second object with the same manifest is refused |
| R3 | H and T: accept only a plan equal to the one `build_plan` makes from the same request | yes | `test_harness_transport_claude`: each extra or changed argument is refused |
| R4 | H: also redact by shape (the shapes of P:2735-2740) in `_Stream.text` | yes | `test_harness_host_claude`: one made-up value for each shape |

R4 stays partial after that: a secret with no known shape that nobody lists still passes. The record of limits must say it.

## Table 2. Lows and notes R5 to R17

| Id | What it is | Place | Shown | Security-relevant | Severity and reason | Correction |
|---|---|---|---|---|---|---|
| R5 | The stop at the first line of the session is a 50 ms poll, so a paid route could send one request first | C:2121-2142 | read | **yes** | low: paid routes are also kept out of the child's environment | none known that closes it; keep as a published limit |
| R6 | A FIFO in place of a credential file blocks the reader (2 s in the test) | P:2867-2900 | test | no: no false pass, the scan hangs | low | P: open without blocking, refuse a special file (trial yes). The other half, a hidden read error, is fixed |
| R7 | After a stop for a wrong route, the result loses `escaped_processes`, `cleanup_failed` and `egress` | T:265-268 | test | **yes**: it hides a process that survived | low: only on a run that is refused | T: keep the run, change four fields (trial yes) |
| R8 (T012-08) | A complete first line over the size limit is accepted; an unfinished last line is not judged live | T:90-104 | test | no: the run ends `unobserved` | low | T: refuse the long line (trial yes, for the long line only) |
| R9 (T012-09) | Another local client of the proxy moves the counters of the session | C:1985, C:2099, C:1608 | test | no: it cannot hide an escape, because the kernel denies a direct connection of the child, which is never counted | low: NET-05-CLI can pass without traffic of the session. One tunnel of another client to the allowed endpoint turns `inconclusive` into `denied`, the passing result; one plain connection turns it into `allowed` | C: count by connection owner; not tried |
| R10 | `ENV_DENY` lacks the Foundry switch and the Bedrock bearer token | H:52-53 | test | no: neither reached the child, its environment is built from nothing | info | H: add both names (trial yes); `lightning_runner.py` also reads the list |
| R11 (T012-13) | Four imported modules are not in the environment hash | C:806-815 | test | no: `UNHASHED` compares their bytes | info | none; a change of the hash belongs to a new qualification |
| R12 | The manifest declares 8 connections, the proxy allows 16 | M:64, C:1224 | test | **yes**: a declared limit is not applied | low: destinations are still limited | C: use 8. How many a real session needs is not measured |
| R13 | `env_allow` of the plan is never read by `launch` | T:51, T:238 | test | no: the environment comes from another place | info | T: correct the comment; test the real key set |
| R14 | Text at the top of the module says that only the double runs | H:1-18 | test | no | info | H: text |
| R15 | A CPU stop gives exit code -24, the other stops give none | C:2095-2097 | read | no | info | C: give none for all three; not tried |
| R16 | The process cap counts from a start value, so it is loose if other processes end | C:2003 | read | no: NC-8 itself says that this limit of macOS counts per user and not per run | low: it needs other processes of the dedicated user to end during the run | keep as a published limit |
| R17 | The catalog hash is made at import, the file hashes at each call | P:953 | test | no: needs a write to the checkout during a run | info | none, or read once; not tried |

## Table 3. Findings of the later reviews

| Id | What it is | Place | Shown | Security-relevant | Severity and reason | Correction |
|---|---|---|---|---|---|---|
| T012-04 | The disk guard does not count a file that is deleted and still open (8 MiB counted 0) | C:1549-1589 | test | **yes**: a limit can be avoided | low: the time limit ends it | C: also read the free space of the volume; not tried |
| T012-05 | The end date is checked before the probes, not after | C:1759-1760, probes at 1849 | test | **yes**: a session can start after the qualification ends | low: seconds to minutes | C: check again before the launch (trial yes) |
| T012-06 | The quota check has no end time of the session, so an old reading can pass as "after" | Q:199-258 | test | **yes**: it can hide a session over the limit of NC-6 | low: the reading is typed by the operator in whole percents | Q and T: pass the end time; not tried |
| T012-07 | Model and effort of the manifest are not compared with the session | H:166-179, H:450-452 | test | no: the model of the request is checked, and the result names the model that ran. The effort is never sent | low | needs a decision: a strict model check broke most transport tests in the trial, because their manifest names another model |
| T012-11 | A repeated row replaces an earlier one: an escape followed by a good row gave `pass`, and the bundle verified | P:1084-1088, P:3022 | test | **yes**: it can hide an escape | low: the runner does not write repeated rows | P: refuse repeated or unknown rows in `verify_bundle` (trial yes) |
| T012-14 | `environment.json` has fewer keys than its contract says | P:2720 | test | no: the hash is still bound, but it cannot be computed again from the bundle | low | P, with the next bundle; not tried |
| CRED-05 | The first `init` line decides; a second one with a paid key source is ignored | P:1146-1163, P:1299 | test | **yes**: nothing stops the session and CRED-05 passes. The live watch (T:106-114) also ignores a second `init`. `run_claude` reports `duplicate-init`, but the probe's driver does not use `run_claude`, and CRED-05 does not look at the `duplicate-init` that the driver records | low: paid routes are also kept out of the child's environment | P: `inconclusive` on a repeated `init` (trial yes) |
| sessions | `quota.json` with `sessionsStarted` 99 verifies | P:3022-3036 | test | **yes**: it can hide more sessions than the 3 that NC-10 allows | low: the runner writes the true count | P: compare with the rows and the cap (trial yes) |
| refusal | A quota refusal does not say which condition refused | P:1490-1491 | test | no | low | P: keep the reason (trial yes) |
| row failure | A row that fails after its quota entry makes the whole bundle invalid | P:2650, P:2704-2712 | test | no: it refuses | low | P: write the entry last; not tried |
| PROC-ESC-1 | A process that leaves its group, loses its parent and clears its environment is not seen as part of the run | C:1496-1546 | test | **yes**: a process can survive the run | low, as recorded: the sandbox stays on it | none known; keep as a published limit |
| PROC-ESC-2 | After a process number is reused, a process of another run can be taken as part of this one and stopped | C:1496-1546 | test | no: one dedicated user, nothing else runs there | low | C: compare the start time too; not tried |
| R-PURGE-7 | Nothing refuses a run while a process of an earlier run is alive | C:347-359, C:378 | read | **yes**: it can race the clean-up | low: no delete can leave the folder | C: refuse when a process has the tag of a run (trial made; seen only by reading) |
| R-PURGE-3 | `.claude.json` is kept and grows to the 4 MiB bound | C, `CONFIG_KEEP` | test | no: it refuses later | low | operator step; no code |
| R-PURGE-4 | The list of session folders comes from the knowledge of a reviewer | C, `CONFIG_SESSION_DIRS` | read | no: not confirmed as a defect | low | needs a native run, so a new qualification |
| R-PURGE-6 | A hostile child can make the clean-up fail | C | read | no: later runs are refused | low | none |
| MDRV-01 | A credential with `/` is left out of the literal scan | P:2903 | test | **yes**: such a value could stay in a bundle | low: the shapes and the known formats still apply | P: leave out only paths, addresses and names; not tried |
| MDRV-02 | The home folder is not compared with the account | P:3112 | read | no: the backend refuses another account | low | P: compare; not tried |
| DRV-04, 08, 09 | Some probes test less than their name says, or can stay `inconclusive` | P, catalog | read | no: they do not give a false pass | low | a new catalog, so with the next qualification |
| DRV-07 | Disk, memory and time are polled, not kernel limits | C:1549-1589, C:2121-2142 | read | no: declared as polled | low | published limit |
| DRV-11 | An escape can put a local path in the bundle | P | read | no: private data of the operator, read before a commit | low | review step |
| DRV-13 | A process of the same user can change the program between the hash and the start | C, T | read | **yes**: a check-then-use race, which the threat model names | low: it needs a process of that user outside the sandbox | a program installed by root; no code correction known |
| N1 (SPEC-048) | A manifest object copied with changed fields keeps its old hash, and `run_claude` accepts it: with `maxNativeSessions` 99 the run ended `completed` under the hash of the manifest with 1 | M:286-299 | test | **yes**: the evidence names a manifest that is not the one used | low: it needs code in the same process, as R3 | H: refuse when `data` is not what `canonical_bytes` says, so that M does not change (trial yes) |
| MDRV-03 | The listing of `config_dir` reads each file completely, up to 500 files, with no limit of size | P:1371-1422 | read; also in `quickstart.md:56-57` | no: it only makes the listing slow | low | P: a limit of size; not tried |
| PROC-03 | Compressed memory counts at its compressed size, and a burst that ends between two samples (10 to 50 ms) is not stopped | C, memory watchdog | read; `evidence/handoff-spec048-t008.md:232-234` | no: NC-8 itself accepts the first part (founder, 2026-11-06); the second is declared, as DRV-07 | low | published limit |

Count of "yes": three in table 1; three in table 2 (R5, R7, R12); eleven in table 3 (T012-04, T012-05, T012-06, T012-11,
CRED-05, sessions, PROC-ESC-1, R-PURGE-7, MDRV-01, DRV-13, N1). R5, PROC-ESC-1 and DRV-13 have no known code
correction. AXM-06 (a) has no way to accept them open, so **the owner must decide**:
a new design, the code out of the package, or a change of the row. This triage does not relax it.

### Already fixed or nothing to do

| Items | State |
|---|---|
| T012-01, -02, -03, -16; the hidden read error of R6; pr-1397; pr-959; first part of pr-1048 | fixed by #1981. T012-16 and R6 were tested again here |
| second part of pr-1048; pr-1069 | fixed by #2007 |
| DRV-15; F1 of SPEC-048 | fixed; tested again here |
| T012-15, -17, -18, -19 | words of old evidence, or information. Old records stay as they are |
| `d3-script-revert`, a test gap of `evidence/recheck-t012-requal-20261214.md:109-112` | closed by #1991. The mutation was made again here in each of the four drivers, and `test_har_t009_attempt` failed each time |
| N3 of the SPEC-048 packet | a declared limit of the simulated backend, not of the twelve files |
| `agent_braid/git_integration_prototype.py:371-376` | not a SPEC-065 file, but packaged. An inventory says that corrections 2 and 24 are missing; not checked here |

GitHub on 2026-12-29: no open pull request touches the twelve files (16:00Z; #2120 and #2121 are open), no open issue for
these findings, 0 open code-scanning and 0 open Dependabot alerts.

The security review of 2026-12-27 names **none** of these findings, not even `pr-1049` or `pr-1363`. Only texts of the pilot
name those two, and no other: `docs/pilot/ADMIN_GUIDE.md:329`, `docs/tooling/RELEASE_NOTES_ALPHA10.md:103` and
`docs/tooling/DATA_AND_LICENSE_NOTE.md:113`. AXM-06 (d) wants every finding triaged in one record, so the review record of the
candidate must include or link this table.

## What a change breaks (measured on a copy)

25 test modules, 1,404 tests. The unchanged copy already had 17 errors from the test setup (a long temporary path, and a
copy inside a repository); they are left out.

| Trial | New failures |
|---|---|
| A: pr-1049 and pr-1363 | `test_harness_spec092_portfolio.BoundaryTests`: `test_the_five_hashed_files_equal_their_bytes_at_the_base_commit`, `test_only_the_t012_modules_are_exempt_and_the_exemption_is_exact`, `test_a_byte_change_to_any_protected_file_still_fails`; `test_har_otel_h1_run.GuardTests.test_spec065_inputs_equal_t016` |
| A, before the commit | also `test_har_otel_h1_run.ControlTests.test_pinned_files_are_not_touched`: it compares with `HEAD`, so it fails only in a dirty tree |
| B: A with R1, R3, R4, R7, R8, R10, T012-05, R-PURGE-7 (20 modules) | the same four |
| C: B with the changes of P (20 modules) | the same four, `test_harness_hosts_native…test_the_issued_environment_builds_the_policy_from_the_lab_paths` (the catalog moved) and `test_harness_qualification_probes…test_the_summary_still_requires_every_mandatory_attempt_and_names_the_exclusions` |
| N1 alone, 7 modules (473 tests, 14 errors before) | `test_harness_host_claude`: `test_qualified_native_path_is_labelled_host_and_still_checks_the_stream`, `test_qualified_native_transport_without_containment_check_is_refused`; `test_harness_transport_claude…test_offline_manifest_cannot_use_the_native_transport`. They change `data` and keep the old bytes, so they must build the manifest from its bytes |

- A new refusal reason also needs an entry in `REASON_CODES` of `scripts/har_t009_attempt.py:658`, which is a pinned file:
  its new hash would also go into `UNTOUCHED` of `tests/test_har_otel_h1_launch.py:33-42` and into a new record after
  `reference-fixes-20261222.json`. Use an existing reason instead:
  `workspace-leftovers`, `invalid-launch-plan`, `qualification-expired`, `attempt-exhausted`, `invalid-host-request`.
- `validate_record` gave the same answer on the unchanged tree and on trial C for SPEC-048, 050, 065, 082, 086 and 092.
  SPEC-050 fails on both because this clone lacks an old commit; the other five pass.
- After a change of P, `verify_bundle` answers `bundle-drift` for the bundle of 2026-12-15, because the catalog hash moved.
  The bundle did not change: check it with the code of its own commit, and its files with `SHA256SUMS`.
- No file of the group "Pinned" changes in any proposed correction, so `UNHASHED` stays as it is.

## Order of work

| Step | Pull request | Contents | Must update |
|---|---|---|---|
| 0 | review of this triage | an independent reviewer signs each "no"; the owner decides on R5, PROC-ESC-1 and DRV-13, and on the gap between steps 1 and 2; T012-07 is decided; the design of R2 | this file: reviewer and result |
| 1 | withdrawal record | first, the rest of T4, T5 and T10 is merged ([plan](beta-plan-20261224.md), section 7, item 1). Then the record below, dated on its day, and the notes of the next table | SPEC-065, SPEC-048: notes only |
| 2 | `pr-1049` and `pr-1363` | C, H, their tests | new hash record; the two test modules of trial A; limits record of SPEC-092 |
| 3 | R1, R2, R3, R4, R7, R8, R10, R13, R14, N1, T012-06, and T012-07 if step 0 says so | H, T, Q, tests | the same, with T and Q added to the paths |
| 4 | T012-04, T012-05, R-PURGE-7, R12, and R9, R15, PROC-ESC-2 if wanted | C, tests | the same |
| 5 | T012-11, MDRV-01, R6, CRED-05, sessions, refusal, row failure, and MDRV-02, MDRV-03 if wanted | P, tests | the same, and the catalog test of `test_harness_hosts_native` becomes a refusal, as it was for the 2026-11-17 issuance |
| 6 | review and texts | the review record of AXM-06 (d) includes or links this table; the status, tooling and pilot pages | at the candidate commit; when the next build is published |

Steps 2 to 5 merge before the beta candidate commit is fixed. Step 1 merges before step 2 is opened, and only when step 2
is ready to open. Steps 3 to 5 are separate so that each review is small; each one needs its own hash record.

Ids with no step stay open:

| Ids | Why |
|---|---|
| R5, PROC-ESC-1, DRV-13 | the owner decides in step 0 |
| R16, PROC-03, DRV-07, and T012-07 or an id marked "if wanted" that is not corrected | published as limits |
| T012-14, R-PURGE-4, DRV-04, 08, 09 | they need a new bundle or catalog, so the next qualification |
| R11, R17 | information, no correction needed |
| R-PURGE-3, R-PURGE-6, DRV-11 | steps of the operator |

### What each step must update

| Record | Change |
|---|---|
| New file `specs/065-native-claude-containment/evidence/post-withdrawal/<step>-<date>.json` | path, old and new SHA-256, finding ids, the pull request, "no qualification covers these bytes" |
| `tests/test_harness_spec092_portfolio.py:44, 63-67` | read the newest record for each path. A change with no record must still fail |
| `tests/test_har_otel_h1_run.py:693` | compare with the newest record. `t016.json` is not edited |
| `specs/092-harness-integrity-guards/capability-report.md`, "Boundary" and "Remaining gaps and limits" | a dated note: which protected files changed, why, the new hashes, and the limits that stay (R4 in part, R5, R16, PROC-ESC-1, PROC-03, DRV-07, DRV-13, and T012-07 and the "if wanted" ids that were not corrected) |
| `specs/065-native-claude-containment/spec.md:5-14`, `tasks.md` | dated status note: withdrawn, with the link to the record. No requirement, threshold or evidence |
| `specs/048-harness-variant-laboratory/spec.md`, `tasks.md` (T008-15) | dated status note: T008-15 ends with the qualification |
| Approval of SPEC-065, bound to the hash of `spec.md` | the note changes that hash. Add a separate dated note, as decision 9 says; do not edit the review record |
| `scripts/spec080_cycle2.py:75-79` | nothing. Its date gate still refuses a cycle 2 branch that changes these paths before 2027-01-14T14:51:03Z. Start such a branch after steps 2 to 5 |

## DRAFT of the record of decision 2: NOT IN EFFECT

> **This text has no effect.** It is a draft inside a triage. The qualification of 2026-12-15 stands, and nobody may edit a
> pinned file because of it. It takes effect only when it is written as its own dated file, just before step 2 is opened.
> Suggested place: `docs/development/plans/spec-065-withdrawal-<date>.md`.

```text
# Withdrawal of the SPEC-065 qualification of 2026-12-15

Date: <date and time, UTC>
Decided by the tech lead agent under the owner's delegation of 2026-12-24. Model: <model>.
It puts in effect decision 2 of beta-owner-delegation-20261224.md, which says:

  "SPEC-065. Retiro, sin renovarla, la cualificación del 2026-12-15. La retirada surte efecto cuando la anotes
  en un registro fechado que cite esta línea, justo antes de abrir los PR que corrigen pr-1049 y pr-1363 y no
  antes; hasta entonces no se edita ningún archivo que SPEC-065 hashea o fija por bytes. Esos PR se fusionan
  antes de fijar el commit candidato de la beta y actualizan el registro de límites de SPEC-092. Esta decisión
  sustituye el límite de fecha `2027-01-14T14:51:03Z` de AXM-06 y AXM-P. El piloto sale con esos archivos
  intactos y nombra los dos hallazgos como límites conocidos. Después de la retirada no hay sesión nativa de
  laboratorio hasta una cualificación nueva, que solo emito yo. SPEC-048 T008-15 caduca con ella."

1. The qualification of 2026-12-15 (issuance-2026-12-15.json, SHA-256
   7f2286e7264d725d35cf286e5aab833a58ef6d6088a53a083c6711cd27401f37) is withdrawn from the date above. It is not renewed.
   The issuance says: "Revocation: a reviewed change that withdraws these trusted hashes." The pull request that adds this
   record is that change. Its two trusted hashes are no longer accepted, also where a script still names them.
2. The issuance file and all its evidence stay as they are. They say what was true then.
3. No native laboratory session starts until a new qualification. Only the owner issues it.
4. SPEC-048 T008-15 ends with it.
5. The date limit of AXM-06 and AXM-P is replaced by this record. No other part of those rows changes.
6. This record authorizes no execution, no publication and no new qualification.
7. Last commit with the qualified bytes: <commit>. Pull requests that follow: <numbers>.
```

### The gap between step 1 and step 2

The code does not read this record. `scripts/har_t008_unit.py:68-71` names the issuance and its trusted hashes as current, and
`har_t014_cohort.py` and `har_otel_h1_run.py` take them from there. What each driver does after step 1:

| Driver | Until step 2 |
|---|---|
| `har_t008_unit.py` | refuses: its window ended on 2026-12-22 (line 64) |
| `har_t014_cohort.py` | refuses: its admission names the issuance of 2026-11-17 (lines 76, 186) |
| `har_otel_h1_run.py` | still accepts the issuance until 2027-01-14T14:51:03Z. It needs a line typed by the owner |

This is by reading. After step 2 the environment hash no longer agrees, so all of them refuse. Between the two steps, rule 3
is only a rule for `har_otel_h1_run.py`.

Proposal: step 1 does not edit the drivers. Decision 2 makes the dated record the event, step 2 opens right after it, and a run
in between needs the owner's own line. An edit of `har_t008_unit.py` would also change its hash in
`tests/test_har_otel_h1_launch.py:36` and the tests that name the trusted hashes (`test_har_t008_unit`,
`test_har_t014_cohort`). If the owner does not accept the gap in step 0, step 1 must make that edit.

## Checks that old evidence is untouched

Run in each of steps 1 to 5. `BASE` is the merge base with `develop`.

| Check | Command | Expected |
|---|---|---|
| Only new evidence files | `git diff --name-status --diff-filter=a BASE HEAD -- 'specs/*/evidence' 'specs/*/reviews'` | no output |
| Bundles | `shasum -a 256 -c SHA256SUMS` in each `specs/065-native-claude-containment/evidence/qualification/t009-*` | all OK; today 10 of 10 |
| Issuance | SHA-256 of `issuance-2026-12-15.json` | `7f2286e7264d725d35cf286e5aab833a58ef6d6088a53a083c6711cd27401f37` |
| Inputs of T016 | SHA-256 of `evidence/t016.json` | `439eca219435f5fb95cd142df56a6fef1cc44341fef6cceee491b7e17002546f` |
| Record of T012 | SHA-256 of `evidence/requal/t012-review-fixes-20261214.json` | `4729fc1ea301cb0be4f476d1a3076a5ab2a5163891c58d9bce077b3fea3da566` |
| Old bundle, old code | `verify_bundle` on `t009-20261215b` in a clone at the last qualified commit | `a17b8af3b3a7e1798290ab3cc47416adba30c8cd10017387c76a8065ea2e8697` |
| Pinned modules | `BoundaryTests.test_the_four_unhashed_files_equal_their_pinned_hashes` | pass |
| Assurance records | `validate_spec_kit.py` in a checkout with full history | pass; never its `snapshot` command |

## Limits of this triage

- No native session, no host and no sandboxed run by hand. Behaviour of a real session is not shown.
- The trial corrections are not reviewed and are not kept in the repository. They show what breaks, not a final design.
- The whole suite was not run. `validate_spec_kit.py` stops in this clone, without any change, with "export manifest does
  not bind required file: docs/adr/0024-native-ai-plugins.md". The cause was not looked for; six records were checked one
  by one instead.
- The reachability is from imports, not from a run.
