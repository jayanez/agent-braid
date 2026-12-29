<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Judgement of the SPEC-065 triage (2026-12-29)

Reviewer: Claude Fable 5.2. **This is a model review, not a human one.** The reviewer did not write the
[triage](spec-065-residuals-20261229.md) and did not see its trial corrections. Code read: `5824fb6e`.

It decides nothing for the owner and puts nothing in effect. Decision 2 of the
[owner's delegation](beta-owner-delegation-20261224.md) is **not** in effect, no pinned file is edited, and the triage is not edited.
Trials were made in a copy that is not in the repository.

## Result

- **Verdicts.** 39 of 44 rows are confirmed. Five "no" become "yes": R1, R9, R16, T012-07 (its model half) and DRV-04 (its first
  half). No "yes" becomes "no". That gives 22 security-relevant rows, not 17.
- **Two corrections of the triage would be wrong.** R2 as written ("a second object with the same manifest is refused") would stop
  every cohort: all units of a cohort share one manifest. N1 corrected in the host module leaves the same defect in
  `harness_lab.run_fixture`, which stays in the package.
- **AXM-06.** Its own text separates packaged files (a) from the rest (b). Leaving the native laboratory modules out of the wheel
  and the plugin is a real removal under (a): it was built and measured here. It does not replace decision 2, which still asks for
  the corrections of `pr-1049` and `pr-1363` by name.
- **Recommended.** Leave eight modules out of the package, correct eight findings in code, and list the rest under (b).
- **Only the owner.** Nothing, if the recommendation is followed. Three points go to the owner only if it is not; they are in
  [section 2.5](#25-what-only-the-owner-can-decide).

## 1. Verdicts and signature lines

Method: each row was read in the code at the place given. No finding was reproduced again by a test. "Agree" on a "yes" means that
the reviewer tried to refute it and could not without a narrower reading of "security-relevant". The matrix leaves that term open, so
by the owner's limit it can only be read harder. Severities are those of the triage; none is disputed.

Short names as in the triage: C containment, H host_claude, T transport, Q quota, P qualification_probes, M manifest. "lab" is
`agent_braid/harness_lab.py`, "native" is `agent_braid/harness_hosts_native.py`.

### Table 1

| Id | Triage | Reviewer (Claude Fable 5.2, model review) | Place and reason |
|---|---|---|---|
| pr-1049 | no, low | **agree** | C:1788-1816. The exit codes are written after the `finally`, so a timeout loses them. The launch is refused in every case |
| pr-1363 | no, low | **agree** | H:67-72. `run_claude` calls it only with a text model (H:139, H:451). `scripts/har_t008_unit.py:266` is the only caller with two null values |
| R1 | no, medium | **disagree: yes** | H:463-488 has no field for the stop that C:2110-2118 reports. The stored result hides that a limit of NC-8 was reached. The triage calls R7 "yes" for the same loss; one rule for both |
| R2 | yes, medium | **agree**, but the test and the correction are wrong | T:153, T:229-230. See [section 3](#3-design-of-r2) |
| R3 | yes, medium | **agree** | T:231-238 checks `argv[:1]` only. Tried to refute: a caller in the same process could also call `backend.launch`. That does not help: REQ-002 names the plan of `build_plan` as what the transport runs |
| R4 | yes, medium | **agree** | H:330-338. Only the listed secrets are replaced |

### Table 2

| Id | Triage | Reviewer | Place and reason |
|---|---|---|---|
| R5 | yes, low | **agree**, on the harder reading | C:2121-2142, T:106-123. The words of REQ-002 ("cannot run to completion") are met. The limit of 0 additional cash is not shown for the first request |
| R6 | no, low | **agree** | P:2867-2896 reads the file without a check of its kind. It hangs; it gives no pass |
| R7 | yes, low | **agree**, with a correction of the reason | T:265-268 keeps `settled`, and C:2098 makes it false for an escaped process. So the survival is not hidden; the counts, `cleanup_failed` and `egress` are |
| R8 | no, low | **agree** | T:95-100. The size is checked only while no line end has come |
| R9 | no, low | **disagree: yes** | P:1311-1312 judges NET-05-CLI from the counters of the proxy, C:1985 and C:2099, which any local client moves. The triage itself says that the probe can then pass without traffic of the session. That is false evidence of a declared limit, which the triage counts as security-relevant |
| R10 | no, info | **agree** | H:52-53. The child's environment is built from nothing. `agent_braid/lightning_runner.py:262,276` reads the same list for a parent check only |
| R11 | no, info | **agree** | C:806-815; native:43-48 compares the other four |
| R12 | yes, low | **agree** | M:63-64 says 8, C:1224 allows 16 |
| R13 | no, info | **agree** | T:51, T:238 |
| R14 | no, info | **agree** | H:10-15 |
| R15 | no, info | **agree** | C:2095-2097: the exit code is taken before the CPU stop is named |
| R16 | no, low | **disagree: yes** | C:2003. The manifest declares 16 child processes (M:63) and NC-8 decides 16. The only enforcement is a per-user count from a start value. It is the same kind as R12: a declared limit that is not applied. The note about macOS in NC-8 is in its history, not in the decision. A correction exists: count the members that C:1518-1535 already tracks |
| R17 | no, info | **agree** | P:953 |

### Table 3

| Id | Triage | Reviewer | Place and reason |
|---|---|---|---|
| T012-04 | yes, low | **agree** | C:1549-1589 walks directory entries only |
| T012-05 | yes, low | **agree** | C:1759-1760 is before the proxy, the compile check and the probes of C:1819-1846 |
| T012-06 | yes, low | **agree** | Q:160-167 asks only that the second reading is later than the first |
| T012-07 | no, low | **disagree in part: yes for the model** | H:166-178 takes the model from the request, and nothing compares it with M:171-173. The observation is stored under the hash of a manifest that names another model. That is the rule that makes N1 "yes". The result names the model that ran, so it stays low. The effort half is limit D of the owner's review: agree "no" |
| T012-11 | yes, low | **agree** | P:1084-1088: a later row with the same probe and mode replaces the earlier one |
| T012-14 | no, low | **agree** | P:2715-2724 |
| CRED-05 | yes, low | **agree** | P:1156: only the first `init` is read |
| sessions | yes, low | **agree** | P:3022-3036 |
| refusal | no, low | **agree** | P:1484-1491 |
| row failure | no, low | **agree** | P:2644-2650 |
| PROC-ESC-1 | yes, low | **agree**, on the harder reading | C:1496-1506 states the residual itself. `SECURITY.md:5` and `spec.md:518-519` put a hostile process of the same user outside the boundary; only the owner could use that to call it "no" |
| PROC-ESC-2 | no, low | **agree** | C:1531-1533 compares bare process numbers. It can stop a process that is not of the run; it hides nothing |
| R-PURGE-7 | yes, low | **agree**; the place is another | The missing check is in C:1819-1846, and C:2002 puts a survivor of an earlier run in the baseline. C:347-378 is other code |
| R-PURGE-3 | no, low | **agree** | C:126 |
| R-PURGE-4 | no, low | **agree** | C:123-125 |
| R-PURGE-6 | no, low | **agree**, code not read again | on the triage's description |
| MDRV-01 | yes, low | **agree** | P:2863: the pattern has no `/` |
| MDRV-02 | no, low | **agree** | P:3112 |
| DRV-04, 08, 09 | no, low | **disagree for DRV-04, first half: yes**; agree for the rest | P:1642-1643: `candidate.parent` is the run root, so `adjacent-run-dir` writes the same path as `adjacent-run-root`. A row then says that a write next to the run directory was denied, and that path was never tried. DRV-08 and DRV-09 fail closed (review text read, code not) |
| DRV-07 | no, low | **agree** | C:2121-2142 |
| DRV-11 | no, low | **agree**, code not read again | on the triage's description |
| DRV-13 | yes, low | **agree**, on the harder reading | T:177-184 hashes, then C starts the program. Same note as PROC-ESC-1 |
| N1 | yes, low | **agree**; the place is wider | M:281-294. Besides H:499-508 the same holds in lab:331-351: `run_fixture` takes the limits from `data` and records under `sha256`. That file stays packaged, and the harness command line imports it |
| MDRV-03 | no, low | **agree** | P:1360-1415 |
| PROC-03 | no, low | **agree**, code not read again | NC-8 records the founder's acceptance of 2026-11-06 |

Count of "yes" after this review: four in table 1 (R1, R2, R3, R4); five in table 2 (R5, R7, R9, R12, R16); thirteen in table 3 (the
eleven of the triage, T012-07 and DRV-04).

## 2. What AXM-06 asks

### 2.1 The rule

AXM-06 has two parts for defects:

- (a) "0 open confirmed security-relevant defects in any file packaged in the plugin or the Python distribution, with no exception
  for laboratory code that ships."
- (b) "Confirmed defects in code that is not packaged are fixed or listed in the security section of the record."

So the row itself makes "packaged" the line, and gives code that does not ship another duty: fix it or list it. Part (a) has no
severity floor and no way to accept an open defect. R5, PROC-ESC-1 and DRV-13 have no known code correction, so while their code
ships, (a) cannot be met. No agent may change that.

### 2.2 The option: leave the laboratory modules out of the package

**Import graph, measured.** A script read every `import`, also inside functions, and every text `agent_braid.<name>` in the 240
modules of `agent_braid`. Searches for `import_module`, `__import__`, `runpy` and `pkgutil` found no import by name.

| Measure | Value |
|---|---|
| Modules in `agent_braid` | 240 |
| Reached from `cli`, `__main__` and `__init__` | 142 |
| Not reached | 98 |
| Other entry points | none: the plugin launcher runs `-m agent_braid`; the server, `hook-check` and the skills go through it |
| Modules named by `integrations/` and by the `research` packages | 4, none of them a SPEC-065 file |
| Importers of C, T, Q and P inside `agent_braid` | only each other, `harness_hosts_native` and `harness_t014_native` |
| What reaches H | `lightning_runner.py:39`, for two constants; and `harness_hosts`, which only `harness_hosts_native` imports |
| What reaches lab, M, `harness_context`, `harness_observation` | the harness command line; they must stay |

**Two sets.**

| Set | Modules left out | What it needs |
|---|---|---|
| A (6) | C, T, Q, P, `harness_hosts_native`, `harness_t014_native` | a filter in `build_support.py`; no other file |
| B (8) | A, H and `harness_hosts` | A, and `lightning_runner.py` takes its two constants from a new small module |

The files stay where they are in the repository. Only the build of the wheel skips them, so no byte of a pinned file changes and
`scripts/har_*` and the tests, which run from a checkout, see no difference. Moving the files to another package was not chosen: it
changes the imports inside hashed files and inside `scripts/har_t009_attempt.py`, which is pinned.

**Trial, on a copy at `5824fb6e`, Python 3.12.13, `build` 1.6.1.**

| Check | Unchanged | A | B |
|---|---|---|---|
| Wheel: modules of `agent_braid` | 240 | 234 | 232 |
| Wheel: bytes | 2,157,086 | 2,055,991 | 2,042,479 |
| Installed alone: every remaining module imports | 238 of 238 | 232 of 232 | 230 of 230 |
| Help text of `agent-braid`, `harness`, `lightning`, `plugin` | – | identical | identical |
| Plugin build, macOS arm64, engineering build of a changed tree | – | built; its own package check passed | not run |
| Files of the six modules in the plugin tree | – | 0 | – |
| Their names anywhere in the plugin tree | – | 0 files | – |
| `tests.test_native_plugin_build` | – | 48 pass | – |
| `tests.test_plugin_package` | – | 45 pass, 1 skipped | – |
| `tests.test_installed_tooling` | – | 10 pass | – |
| `tests.test_harness_spec092_portfolio` | – | 17 pass | – |
| `tests.test_beta_host_launch` | – | 9 pass; 3 class set-ups stop with `ledger-inside-repository`, because the temporary directory was inside a repository | – |

The source archive is built beside the plugin, not inside it, and it still has every file. That is the corresponding source of the
licence, not the package.

### 2.3 For and against

| Against | Answer |
|---|---|
| It only relabels the defects | No. The bytes are absent from what a user installs: measured. The defects stay real for whoever runs the laboratory from a checkout, and (b) makes the record list each one |
| AXM-12 discarded "removing the features" | That row is about features. No command, tool, skill or document changes; the four help texts are identical. These modules have no command: they need `scripts/har_*`, a dedicated account, a program installed by root and a qualification |
| The owner wants colleagues to get every capability that works | After decision 2 no native session can start until a new qualification, which only the owner issues. Nothing that works is withheld |
| Decision 2 names `pr-1049` and `pr-1363` | True, and the option does not answer it. Both are corrected by name in any case |
| The 180-day notice | `docs/tooling/COMPATIBILITY.md:128` says that the Python modules are not promised, and `:111` that `harness` is experimental. The statement is still a draft. Harder reading of AXM-10 (d): add one line to the migration notes anyway |
| Someone adds an import later and the package breaks at run time | A test and a build check are part of the pull request (below) |
| Set B copies two constants | They move to one new module that both H and `lightning_runner.py` read, when H may be edited; until then a test compares the two |
| `alpha.10` is published with all of it | True. The notes of the candidate must say what left the package and why, and list every low finding, as decision 10 asks |
| An editable install of a checkout still has the modules | True; that is a checkout, so (b) |

For: it is the only way found here that meets (a) for R5, PROC-ESC-1 and DRV-13 without a change of the row. It follows the row's
own words. It can be undone by deleting one filter. It makes the package smaller. It is the same kind of step as decision 13, which
took the harness skill out of the default build.

**Is it a real removal under AXM-06?** Yes for (a), because (a) is about packaged files and the files are not packaged. It moves
each finding to (b), which is a duty and not an exemption. **Under decision 2?** No effect: the two named corrections, their merge
before the candidate and the update of the limits record of SPEC-092 all remain.

### 2.4 Why set B and not A

With A, H stays packaged with R4. The triage says that R4 stays partial after its correction: an unlisted secret of no known shape
still passes. A partial correction of a "yes" in a packaged file is, on the harder reading, still an open defect under (a). With B,
H is not packaged and no packaged code turns the text of a session into a stored record: `run_claude` is the only producer.
No packaged command calls any function of H today; `lightning_runner.py` takes two constants from it and nothing else.

What stays packaged from the twelve files: lab, M, `harness_context`, `harness_observation` and `system_one`. The only open
finding in them is N1, and it is corrected in M ([section 3.3](#33-n1-belongs-in-the-manifest-module)).

### 2.5 What only the owner can decide

With set B and the corrections of [section 3.2](#32-smallest-set-of-corrections): **nothing new.** The acceptance of the review is
already given by decision 10 with its conditions, and a new qualification is the owner's in any case.

These go to the owner only if the recommendation is not followed:

| Point | Why only the owner |
|---|---|
| R5, PROC-ESC-1 or DRV-13 open in a packaged file | (a) has no exception. Only the owner can change or waive a row |
| Calling PROC-ESC-1 or DRV-13 "not a defect" because `SECURITY.md:5` puts a hostile process of the same user outside the boundary | It reads an open term in the easier way. An agent may only read it harder |
| The rest of R4 in a packaged H | The same: only the owner can accept a declared limit as "not open" |

One point is for the owner to know, not to decide: an old commit still accepts the issuance until `2027-01-14T14:51:03Z`
([section 4.2](#42-the-gap-between-steps-1-and-2)).

**The tech lead decides the rest,** under the delegation: the option itself (reversible: one filter), the order of the pull
requests, T012-07, and the reading of the plan in [section 5](#5-the-precondition-of-the-record-of-decision-2). Each is recorded as
a decision of the tech lead, never as the owner's.

Decision 10 accepts the review only with 0 medium findings open. It does not say whether a medium finding in code that does not
ship counts. Harder reading, used here: it counts. So R1, R2, R3 and R4 are corrected although (b) alone would let them be listed.

## 3. Design of R2

### 3.1 The lasting claim of an attempt

**What the triage missed.** `unit_inputs` (native:255-297) builds the same manifest bytes for every unit of a cohort. The drivers
tell the units apart by the attempt id: `scripts/har_t008_unit.py:365`, `scripts/har_otel_h1_run.py:501`,
`scripts/har_t014_cohort.py:528`. A claim for each manifest would refuse the second unit of every cohort. "One native session" of
the manifest limit is per unit of evidence, and an observation is bound to the pair of manifest hash and attempt id.

**Rule.** In one run root, at most one native launch for each pair (manifest SHA-256, attempt id), in any object and any process,
also after a crash. A second try is refused with `attempt-exhausted` and starts nothing.

| Part | Design |
|---|---|
| New method in H | `ClaudeTransport.bind_attempt(manifest_sha256, attempt_id)`. The base class refuses with `native-host-unqualified`, as `verify_containment` does. The double is never asked |
| `run_claude` | For a native transport only: calls `bind_attempt(manifest.sha256, attempt_id)` after its own checks and before `transport.version()`. It writes nothing |
| `NativeClaudeTransport.bind_attempt` | Keeps the two values in memory. Nothing on disk yet |
| `NativeClaudeTransport.run` | In cohort mode it refuses without a bound attempt. After the quota gate passes and right before the launch, it takes the claim. The flag `_attempted` stays |
| Where | Directory `.claims` in `policy.run_root`, mode 0700. Names that start with `.` are reserved (C:185): they can never be a candidate directory, and the profile gives the child no write to the run root itself (C:749-752). The lock of the backend is already kept there (C:1685) |
| The claim | A file named by the SHA-256 of the canonical pair, opened with create, exclusive and no-follow, mode 0600. Content: canonical JSON with a format name, the two values, the qualification hash and the time of the injected clock. File and directory are synced before the launch |
| Who creates | Only `NativeClaudeTransport.run`, through `run_claude` |
| Who clears | No code. A claim is a record. The operator may delete `.claims` only when the laboratory account is set up again for a new qualification; the runbook of that qualification says so |
| Refusals | File exists: `attempt-exhausted`. `.claims` is a link, has another owner or mode, or cannot be written: `invalid-launch-plan`. Both names are already in `REASON_CODES`, so `scripts/har_t009_attempt.py` is not edited |
| Probe mode | No claim. `scripts/har_t009_attempt.py:839` builds the transport with no manifest and no attempt id, and it is pinned. NC-10 allows 3 sessions for each attempt; the runner counts them, and the correction of "sessions" makes the bundle check that count. This limit is stated, not hidden |

**Crash behaviour.**

| When | Result |
|---|---|
| Before the claim | Nothing is used. The same attempt id can run |
| After the claim, before or during the launch | The attempt id is used up. A new try with it is refused. The operator takes a new attempt id, which the cohort counts as one more unit; `on_launch` already counts in that direction (native:197-200). A session never repeats under one evidence identity |
| The quota gate refuses | No claim: nothing was launched |
| The claim cannot be made | Refused; nothing launches |
| Two processes at the same moment | The exclusive create lets one win. The backend also allows one run for each account (C:1663-1692) |

**Tests** (`tests/test_harness_transport_claude.py`, `tests/test_harness_host_claude.py`).

1. Two transports, one run root, the same manifest and attempt id: the second `run_claude` is refused with `attempt-exhausted`,
   and the launcher saw one session.
2. The same manifest with another attempt id runs. This is the cohort case and guards against the claim of the triage.
3. A claim file that exists before the object is made refuses the run: the case of a new process after a crash.
4. The launcher raises after the claim: the file stays, and the next try is refused.
5. A quota stop leaves no claim file.
6. `.claims` as a link, as a file, or with mode 0755: refused, nothing launched.
7. `run` in cohort mode without `bind_attempt` is refused.
8. A native transport that does not override `bind_attempt` is refused before the version probe.
9. The double creates no directory.
10. The claim holds no path and no secret; with `.claims` present the leftover check stays false, and `.claims` is refused as a
    work directory.
11. Probe mode takes no claim, by a test that names NC-10.

Existing tests that use one run root for several cases need a run root for each test. This design was not built or tried.

### 3.2 Smallest set of corrections

With set B out of the package:

| Id | File | Why it cannot wait |
|---|---|---|
| pr-1049 | C | decision 2, by name |
| pr-1363 | H | decision 2, by name |
| N1 | M | the only "yes" left in a packaged file |
| R1, R2, R3, R4 | H, T | medium; decision 10, harder reading |
| T012-07, model | H | decided in [section 4.1](#41-t012-07) |

Every other row is listed in the security section of the review record, as (b) asks, and published as a limit: R5 to R17 without
those above, and the rows of table 3 without N1 and T012-07. The owner's instruction not to drop work that can be completed still
holds for the lows that have a tried correction (R6, R7, R8, R10, T012-05, T012-11, CRED-05, sessions, refusal, R-PURGE-7). They
follow in later pull requests and do not hold the candidate. R4 gets the correction by shape and also the replacement of any long
run of token characters; what is left is published.

### 3.3 N1 belongs in the manifest module

The triage corrects N1 in H so that M does not change. That leaves lab:331-351 open in a packaged file. The correction is a check
in `HarnessManifest` itself: a view whose `data` is not what its `canonical_bytes` say is refused.

Trial on a copy, 10 test modules, 314 tests. The unchanged copy had 3 failures of the set-up: two modules that do not load when run
alone, and one telemetry test.

| Module | New failures |
|---|---|
| `test_harness_host_claude` | the 2 that the triage names |
| `test_harness_transport_claude` | the 1 that the triage names |
| `test_harness_lab` | 3 methods: `test_backend_failures_are_domain_errors_and_clean_up`, `test_native_backend_requires_matching_host_kind_and_native_sessions`, `test_qualified_native_backend_is_labelled_native_and_host_sourced` |
| `test_harness_hosts_native` | 2 of `UnhashedGuardTests`: the bytes of M moved |

So `UNHASHED` (native:43-48) no longer agrees after this step. It names the bytes of a withdrawn qualification; its two tests and
`BoundaryTests.test_the_four_unhashed_files_equal_their_pinned_hashes` must read the post-withdrawal record instead.

### 3.4 Order of the pull requests

| Step | Pull request | Contents | Must update |
|---|---|---|---|
| 0 | this review | this file; the triage gets its reviewer lines and the five changed verdicts | the triage |
| P | package | the filter for set B in `build_support.py`; the new module for the two constants and the import in `lightning_runner.py`; a test that the wheel has none of the eight and that no packaged module imports one; the same check in the builder | migration notes of `docs/tooling/COMPATIBILITY.md`; a dated decision line. It edits no pinned file, so it can merge before step 1 |
| 1 | withdrawal record | as the triage says, after the lines of [section 5](#5-the-precondition-of-the-record-of-decision-2) | notes in SPEC-065 and SPEC-048 |
| 2 | `pr-1049`, `pr-1363` | C, H, tests | post-withdrawal hash record; the two test modules of trial A of the triage; limits record of SPEC-092. Opened and merged first and alone |
| 3 | H and T | R1, R3, R4, R2 with `bind_attempt`, the model check | the same; H then reads the two constants from the new module |
| 4 | M | N1 | the same, and the three tests of `UNHASHED` |
| 5 | review and texts | the review record lists every row left under (b); notes of the candidate; pilot pages that name the two findings | at the candidate commit |
| later | lows with a tried correction | as steps 4 and 5 of the triage | each its own hash record |

Steps 2 to 4 merge before the candidate commit is fixed. Step P must be in the candidate.

## 4. Two decisions

### 4.1 T012-07

**Decided: the strict model check is made.** In `run_claude`, for a native transport, the request must name a model and it must
equal `host.requested.model` of the manifest; if not, `invalid-model` before anything launches. Reasons:

- an observation must not be stored under a manifest that names another model (the same rule as N1);
- the real drivers already agree: native:252 and `scripts/har_t008_unit.py:60` both say `haiku`;
- the tests that broke in the triage's trial name another model in their fixture. That is a fixture to align, not a behaviour to
  keep.

The effort is never sent to the program, so nothing can be compared. It stays limit D of the owner's review and is published.
This decision is the tech lead's to record; it makes a rule harder and lowers none.

### 4.2 The gap between steps 1 and 2

**Decided: step 1 does not edit the drivers, and the gap is kept as short as one review.**

An edit of `scripts/har_t008_unit.py` would look stricter and would not be:

- `scripts/har_otel_h1_run.py:375-378` takes the issuance and its three hashes as options. The constants are only defaults.
- The driver starts only with a line that the owner types at the terminal (`:233-239`). No agent can produce it.
- A checkout of any older commit accepts the issuance until `2027-01-14T14:51:03Z`, whatever `develop` says. No edit reaches it.
- The edit would move a hash that `tests/test_har_otel_h1_launch.py:36` pins and would turn a step of notes into a step of code.

What closes the gap in code is step 2: the environment hash covers C and H (C:806-815), so after it every driver at the head of
`develop` refuses with `environment-drift`.

Conditions, all checkable:

1. Step 2 is ready as a patch outside the repository before step 1 merges, and its pull request is opened in the same hour.
2. Nothing else merges between step 1 and step 2.
3. The record names the three drivers and the line that must not be typed, and says that rule 3 also holds for older commits
   until the issuance ends by its own date.
4. The record tells the owner that the launchers installed by root on the laboratory machine can be removed. That is the owner's
   act; no agent has that right.

## 5. The precondition of the record of decision 2

**The owner's own words give the record one condition of time only:** "justo antes de abrir los PR que corrigen pr-1049 y pr-1363
y no antes". About T4, T5 and T10 the owner says: "El resto de T4, T5 y T10 no bloquea el piloto ni se cancela: se termina antes
del candidato de la beta." That binds the candidate, not the record.

The order "the rest of T4, T5 and T10, then the record" is item 1 of section 7 of the [plan](beta-plan-20261224.md), which says of
itself that it is not an owner decision. Read to the letter it cannot be met: some of those lines need a session with sign-in or a
published tag, the tag comes after the candidate, and the candidate comes after the record.

**Answer: yes, the record may be written when every line that needs no session and no release is merged.** That keeps the plan's
order for everything that can obey it. A dated line of the tech lead in the progress ledger says so, with this reason.

| Before the record (no session, no release) | Source |
|---|---|
| T5-step-1c, 1d, 1g to 1j and T5-acc-1c: the merge of the release tools | [what is missing](beta-remaining-20261229.md), table "T4, T5 and T10" |
| T5-step-3c: the OpenCode step of the reproduction, or its dated line | same |
| T5-step-6b: what Codex does with `plugin-dist` | same |
| T5-step-8b: more time for one test. It waits by a dated decision; do it now, it is small | same |
| T4-issue-447: the onboarding page and its test | same |
| T10-6: the check of names and hooks from the public source | same |
| The baseline of the qualification workflow: alpha.9 and alpha.10 | same |

| After the record, open with what is missing | Needs |
|---|---|
| T3-corr-step1-b; the receipt of T4-issue-447; the rest of T10-6; SPEC-046 T022 and T023 | a session and the owner's sign-in |
| SPEC-046 T024 | the candidate; its check 5 needs the published tag |
| The texts of the lighter package | the version change, in the last pull request before the freeze |
| T10-2a | not met; the owner is told in the progress ledger |

The lines with a session still have to end before the candidate, by the owner's sentence. T024 check 5 cannot, because it needs the
tag of the candidate itself; the evaluation must say so and not call it done.

## What was not checked

- No finding was reproduced by a test here. Every verdict is from reading. R-PURGE-6, DRV-08, DRV-09, DRV-11 and PROC-03 were not
  read in the code at all.
- The design of R2, the model check, the shape correction of R4 and the corrections of R1 and R3 were not built.
- Set B was built as a wheel and imported; the plugin was built for set A and for macOS arm64 only. Linux, the companion, the
  OpenCode package, two equal builds and a source distribution were not tried.
- The whole suite was not run, and neither `validate_spec_kit.py` nor `validate_change.py`.
- The state of the T4, T5 and T10 lines is taken from [what is missing](beta-remaining-20261229.md), not from the code.
- The claim of the triage that the ten files equal the published source was not checked again.
- No native session, no host, no sandboxed run. Whether the child can write to the run root was read in the profile text, not tried.
- GitHub was not read.
