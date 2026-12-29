# SPEC-065: Tasks

Stable task IDs. Completion requires obtained evidence. A passing unit test is
not containment evidence; only the probe bundle and the human issuance record
are. Dependencies are ordering facts; they do not authorize concurrent agents.
No task is started by the specification change. T001 recorded every founder
decision (NC-1 to NC-11) and the F5 binding in
[evidence/founder-decisions-20261031.json](evidence/founder-decisions-20261031.json);
later tasks remain bound by their other dependencies.

**Status line 2026-12-29:** the qualification of T016 is withdrawn, with effect from the merge of the
[withdrawal record](../../docs/development/plans/spec-065-withdrawal-20261229.md). The ticked tasks stay ticked: they say
what was obtained then. Nothing below authorizes a native session today, and a new qualification is the owner's.

Common verification for code tasks: tests first, then
`.venv-speckit/bin/python -m unittest <module> -v`, then
`.venv-speckit/bin/python -m unittest discover -s tests -p "test_harness*.py" -v`,
then the `quick` profile; `pr` once on the stable candidate (clean clone while the
shared object store fails the portable-root check).

## Decisions

- [x] T001 (REQ-004 / SC-004; REQ-005 / SC-005; REQ-006 / SC-006; REQ-007 / SC-007; REQ-008 / SC-008; REQ-003 / SC-003): Founder decision record. Bind F5 (STRICT)
  into a repository record and decide NC-1 to NC-11, or record any item left open
  with the tasks it keeps blocked. Dependencies: none. Files:
  `specs/065-native-claude-containment/evidence/founder-decisions-<date>.json`;
  `spec.md` (replace each decided `[NEEDS CLARIFICATION]` with the decision and
  a link). Verification: record present, every NC item has a decision or an
  explicit "open" with blocked tasks; `validate_spec_kit` passes. Evidence: the
  record. Negative control: a task citing an undecided NC item stays blocked.
  Obtained: `evidence/founder-decisions-20261031.json` (founder, 2026-10-31;
  F5 bound, NC-1 to NC-11 decided, none left open; authorizes no execution,
  qualification or native session).

- [x] T002 (REQ-004 / SC-004; REQ-009 / SC-009): ADR for native Claude
  laboratory containment, drafted from plan.md "Proposed shared-file changes"
  and accepted by the founder before any native session. States the mechanism
  (NC-2), STRICT policy, human issuance, residual risks, and that ADR 0019's
  deferral of arbitrary commands is not lifted. Dependencies: T001. Files:
  `docs/adr/<next>-native-claude-laboratory-containment.md` (separate PR by the
  owner of shared files). Verification: ADR status Accepted with founder
  approval. Evidence: ADR and its PR.
  Progress: [ADR 0035](../../docs/adr/0035-native-claude-laboratory-containment.md)
  proposed (#893, 5e050fff).
  Obtained: ADR 0035 accepted 2026-11-02 by the founder (answer "Aceptar tal
  cual (Recommended)"; PRs #893 and #941).
  Acceptance authorizes no native session, probe, qualification or execution:
  T009 still needs T008 and a separate founder go; issuance stays NC-9.

## Implementation

- [x] T003 (REQ-001 / SC-001): Native `native-claude-laboratory` manifest
  profile beside the unchanged offline profile. Write offline goldens first
  (every committed offline manifest and test manifest: bytes, digest, view,
  refusal reason) and prove them unchanged. Dependencies: T001 (NC-4, NC-8,
  NC-10 limits; F3 caps). Files: `agent_braid/harness_manifest.py`,
  `tests/test_harness_manifest.py`. Verification: procedure_001. Negative
  controls: unknown native field; any limit above cap; route other than
  `subscription`; host other than `claude`; `executionAuthorization: true`;
  offline manifest carrying native keys; native manifest with offline host.
  Evidence: `evidence/t003.json` (candidate, commands, test counts, goldens hash).
  Obtained: `evidence/t003.json` (#862, 25128665; manifest validation only,
  offline goldens unchanged; nothing native runs). Hash comparisons of the
  native containment and host pins against trusted qualification values are
  carried by T006 (K2). SPEC-048 snapshots frozen at 530a5f39.

- [x] T004 (REQ-003 / SC-003): Quota gate over a timestamped plan-usage reading
  and the F3 caps. Pure function; reads no network; source and per-session
  check per NC-6; cohort state (units used, cohort weekly use) is a
  caller-supplied input owned by SPEC-049 and its absence refuses.
  Dependencies: T001 (NC-6, freshness bound). Files: `agent_braid/harness_quota.py`,
  `tests/test_harness_quota.py`. Verification: procedure_003. Negative controls:
  stale, missing, unparseable, future-dated reading; weekly > 80 %; extra usage
  enabled; per-session check (NC-6) failing; cohort > 15 % weekly; unit count
  > 16; cohort state absent. Evidence: `evidence/t004.json`.
  Obtained: `evidence/t004.json` (#858, cad7824f; pure gate at unit level, no
  quota source read and no session launched; T006 wires it into the transport).

- [x] T005 (REQ-004 / SC-004; REQ-005 / SC-005; REQ-006 / SC-006; REQ-007 / SC-007; REQ-008 / SC-008): macOS containment backend implementing
  `ContainmentBackend`: one policy object from the T001 decisions rendering the
  NC-2 isolation profile (deny-default for files, network and process
  execution), minimal environment with `HOME`, `CLAUDE_CONFIG_DIR`
  and `TMPDIR` locations per NC-5 and NC-7, rlimits and group settlement reusing the
  `harness_lab` patterns, executable allow-list (NC-8), environment-hash
  computation, the F4 pre-session check per NC-11, run evidence carrying the
  qualification hash and check results, and a `launch` entry point for the
  CLI sharing the same policy. Refuses with fixed reasons, never degrades, never
  falls back to `SimulatedContainment`. Dependencies: T001 (NC-1, NC-2, NC-3, NC-4,
  NC-5, NC-7, NC-8, NC-11), T002, T003.
  Files: `agent_braid/harness_containment_macos.py`,
  `tests/test_harness_containment_macos.py`. Verification: procedure_004 (unit
  level; live probes are T007/T009). Negative controls: mechanism absent;
  mechanism binary hash changed; policy render/compile failure; self-check
  returns allowed; OS build or CLI version outside window; `ENV_DENY` variable
  in parent environment; qualification for another backend or environment.
  Evidence: `evidence/t005.json`.
  Obtained: `evidence/t005.json` (#856, 9a52b4a7; unit-level engineering only,
  it qualifies nothing). Landed ahead of T002 and T003: the ADR (T002) must
  still be accepted before any native session, and the backend refuses to run
  without the verified qualification records that only T009/T010 can issue.

- [x] T006 (REQ-002 / SC-002): Native `ClaudeTransport` (`kind = "native"`):
  `version()` and `run()` through the T005 launcher; quota gate (T004) and
  F4 check (NC-11) before launch; no retry and no alternative route;
  `run_claude` stream checks reused. Includes the known changes K1–K4 of
  plan.md, each a separately reviewed edit: K1 live `init` parsing that kills
  the group on a non-subscription `apiKeySource` before any `assistant` or
  `result` event is accepted; K2 refusal unless the transport's backend passes
  the verified-containment check; K3 native-only session wall bound (≤ F3 30
  minutes, value NC-8; `MAX_WALL_SECONDS`, fixtures and Codex unchanged); K4
  native `ENV_ALLOW` per NC-5/NC-7 and absolute pinned `argv[0]` hash-checked
  at every launch. Dependencies: T003, T004, T005. Files:
  `agent_braid/harness_transport_claude.py`, `agent_braid/harness_host_claude.py`
  (wall bound only), `tests/test_harness_transport_claude.py`,
  `tests/test_harness_host_claude.py`. Verification: procedure_002 with a
  fake launcher. Negative controls: no, expired, drifted or Codex qualification;
  unqualified backend; API-key variables present; non-subscription
  `apiKeySource` (group killed at `init`, no `result` accepted); host
  qualification with an unqualified or missing backend; executable hash differs
  from the pin; `PATH` shadowing of `claude`; version drift; quota stop;
  cancellation before launch; second attempt after failure. Evidence: `evidence/t006.json`.
  Obtained: `evidence/t006.json` (#892, 83d2d306) and `evidence/t006-live-output.json`
  (#894, 2e417962; T005 `launch` gains the `on_output` hook, so the transport accepts
  the real backend). Unit level with a fake launcher only: nothing native runs and
  nothing is qualified; launches still refuse without T009/T010 records.

## Qualification

- [x] T007 (REQ-009 / SC-009; REQ-010 / SC-010; REQ-005 / SC-005; REQ-006 / SC-006; REQ-007 / SC-007; REQ-008 / SC-008): Versioned probe catalog and runner
  per [contracts/containment-qualification.md](contracts/containment-qualification.md).
  Adversarial escapes run from inside the contained child, each with an
  uncontained positive control in a disposable directory with dummy secrets:
  filesystem FS-01 to FS-05 (outside write, symlink and hard-link targets, `..`,
  case and Unicode aliases, outside read, outside delete/rename); network NET-01
  to NET-06 (non-allowed host, literal IPv4/IPv6, UDP and DNS exfiltration,
  loopback port and Unix socket, proxy bypass, allowed-endpoint control);
  credential CRED-01 to CRED-05 (operator `~/.claude`, other Keychain items,
  `~/.ssh`/Git/cloud credentials, inherited secret variables, `apiKeySource`);
  process PROC-01 to PROC-08 (non-allowed exec, fork limit, CPU/memory/
  open-file/file-size/file-count limits, group escape, launch agent,
  LaunchServices/AppleEvents/XPC/`launchctl` spawn, signal/ptrace of same-user
  processes, settlement at timeout and cancel); FS-06/FS-07 (inherited
  descriptors, FIFOs, devices, Spotlight); NET-07/NET-08 (raw socket, ICMP,
  daemon XPC/Unix sockets); CRED-06/CRED-07 (SSH/GPG agents, other processes'
  environments, pasteboard, browser profiles); HOST-01 functional session. The runner writes
  the evidence bundle and per-effect status; it has no code path that writes a
  qualification record. Dependencies: T005, T006 (HOST-01, CRED-05 and the
  CLI variant of NET-05 run through the native transport). Files:
  `agent_braid/harness_qualification_probes.py`,
  `tests/test_harness_qualification_probes.py`. Verification: procedure_009
  (catalog shape, pass rule, no record writing, secret scan), live probes
  skipped in unit runs. Negative controls: probe with failing positive control →
  `inconclusive`; one `allowed` escape → effect `not-enforced`; missing probe →
  profile not qualified. Evidence: `evidence/t007.json`, catalog hash.
  Obtained: `evidence/t007.json` (#896, e0559555; 32-probe catalog with its SHA-256,
  bundle writer with secret scan and no record-writing path; unit level only,
  live positive controls opt-in and never run in CI; nothing native ran).
  Open for T008: PROC-04/PROC-08 judge a swept group-leaver as an escape;
  FS-06/FS-07 controls may not discriminate; NET-05-CLI stays inconclusive
  without a proxy egress tap; PROC-08 cancel half needs a cancel driver.

- [x] T008 (REQ-010 / SC-010): Independent security review of the probe catalog
  and backend policy before the first live attempt: missing escape classes,
  weak positive controls, policy rules broader than the decisions. Findings are
  fixed in T005/T007 or recorded as residual risk. Dependencies: T005, T007.
  Files: `specs/065-native-claude-containment/evidence/probe-catalog-review.md`.
  Verification: review record with findings and dispositions. Evidence: the
  record. Note: a review is not a qualification.
  Obtained: `evidence/probe-catalog-review.md` (#952; 34 findings, 0 critical,
  4 high; static review, nothing native ran) plus the founder dispositions of
  RV-17, RV-19 and RV-21 in `evidence/founder-decisions-20261102.json`
  (2026-11-02; `executionAuthorization` false). The fix-in-T005 and fix-in-T007
  findings were fixed in T005/T007 follow-ups (#957, #959, #966), reviewed again in
  `evidence/probe-catalog-delta-review.md` (#975) and fixed in #979
  (`evidence/pre-t009-fixes.json`; founder records `founder-decisions-20261102b.json`,
  the launch-probe deviation, and `founder-decisions-20261102c.json`, DRV-06 and
  DRV-10). The mini delta re-check `evidence/probe-catalog-delta-recheck.md` (#985) gave
  GO for engineering readiness only, with residuals MDRV-01 to MDRV-04. No record is
  issued and `executionAuthorization` stays false.

- [x] T009 (REQ-005 / SC-005; REQ-006 / SC-006; REQ-007 / SC-007; REQ-008 / SC-008; REQ-010 / SC-010; REQ-003 / SC-003): Qualification attempt on the
  founder's machine: run the full catalog in both modes for the decided
  configuration, including HOST-01 within the NC-10 budget with pre/post quota
  readings. Keep the bundle whatever the outcome. Dependencies: T002 accepted,
  T006, T007, T008; founder go for the live session(s). Preconditions from the
  delta re-check (engineering readiness, not an authorization): any edit to the
  backend, probes, transport or quota module moves the environment and catalog
  hash and needs a new re-check of the touched lines before the attempt; carry
  the residuals DRV-04, 07, 08, 09, 11, 13, 15 and MDRV-01 to MDRV-04 into the
  bundle summary and the T010 decision. The HAR consolidation review touched
  `_egress_verdict`, `classify_session`, the runner `endpoints` option and
  `make_qualification_runner` in `harness_qualification_probes.py` (NET-05-CLI
  judged against the policy endpoints) and `_InitWatch._line` in
  `harness_transport_claude.py` (non-string `apiKeySource`); both need the
  re-check of the touched lines. Files:
  `specs/065-native-claude-containment/evidence/qualification/<attempt>/`.
  Verification: procedure_005 to procedure_008 and procedure_010.
  Evidence: the bundle and its SHA-256. A not-qualified or inconclusive result
  completes this task as a valid negative outcome (H1 not supported).
  Status 2026-11-03: the founder gave a conditional go
  (`evidence/founder-decisions-20261103.json`: the orchestrator prepares evidence and
  a checklist, the founder runs the sudo setup, the orchestrator verifies it, then the
  founder launches the attempt in the dedicated account's own login session) and chose
  the sysadminctl commands for the standard account. The re-check of the #988 lines is
  `evidence/recheck-988-touched-lines.md` (GO, no fixes). The operator-run driver is
  `scripts/har_t009_attempt.py` (`tests/test_har_t009_attempt.py`; `--dry-run` is
  pre-flight only) and the runbook is quickstart.md "Operator setup for T009".
  Nothing native has run; `executionAuthorization` stays false and issuance stays
  T010. Blockers resolved by the founder on 2026-11-03
  (`evidence/founder-decisions-20261103b.json`): NC-3 amended to the whole macOS 27.x
  series, RV-16 changed (the console owner is no longer refused; the founder's own
  account, privileged gids and uids below 500 are, through the driver's required
  `--operator-account`), NC-6 readings typed by the operator from claude.ai Usage or the
  phone (self-attested), and in-memory attempt records accepted (not issuance). The
  backend and driver edits are re-checked in `evidence/recheck-t009-unblock.md`; a
  re-check by the orchestrator is required before the founder starts the runbook, and the
  dry run on the founder's machine is the next evidence. This task
  stays unchecked.
  Attempt 1, 2026-11-03 (diagnosis: `evidence/t009-attempt1-diagnosis.md`; re-check of the fix:
  `evidence/recheck-t009-diagnose.md`): the dry run was `ready`; the real run (attempt
  `t009-20261104`) ended `ProbeError: secret-in-artifact` with one session counted
  (`.sessions.json`: `sessionsStarted: 1`, `quotaStop: session-refused-self-check-failed`). The
  backend's pre-session check refused the first `claude --version` launch before anything was
  spawned (no `claude` session, no prompt, no usage consumed; the typed pre reading was not used),
  and the bundle was then blocked by the secret scan, so no bundle was written and no post reading
  was asked. The scan refusal is reproduced offline with the names declared in the system launchd plists (not yet observed in a run; `launchctl print` was not run): PROC-06 records the launchd service names, and
  macOS 27 has system service names with a 48-character identifier
  (`com.apple.proactive.SuggestionRequest.ps_unstructured_reminder_interaction_suggestions`) that the
  long-run rule refuses; the runner's composed `session-refused-<reason>` codes of 24 or more characters
  are a second such channel (latent). Fixed in `harness_qualification_probes.py`: such names are
  recorded as `#` plus their SHA-256 (the helper still sweeps the real name), the runner's composed
  `session-refused-<code>` stop reasons are not opaque runs, and a refusal now carries a redacted report (file, line, JSON path, rule, match
  length; never a value). `scripts/har_t009_attempt.py` prints that report and the backend's refusal
  evidence in its error verdict and has `--self-check` (the backend's pre-session check alone, no
  session). Why the self-check refused is not known: it is what `--self-check` shows (runbook step 10b).
  The probes module edit moves the catalog and environment hashes (the catalog binds the module's
  own bytes), so the dry run, the installed code copy (step 5) and the re-check by the orchestrator
  are repeated. The counter of the output directory stops further sessions: its reset is a
  founder decision (quickstart "If step 11 fails"). Nothing is qualified; `executionAuthorization` stays false.
  Self-check 1, 2026-11-04 (`evidence/t009-selfcheck1-20261104.md`; founder record
  `evidence/founder-decisions-20261104.json`; re-check `evidence/recheck-t009-sandbox-allowlist.md`): the
  founder's `--self-check` refused at the compile check (`self-check-failed`): the allowed `claude --version`
  exited non-zero under the profile, which granted no `sysctl-read` (kernel log: the Bun binary was denied its
  start-up `hw.*` and `kern.*` reads). The founder chose "A. Lista cerrada": the `launch` and `launch-probe`
  profiles now allow a closed list of read-only system information (named `sysctl-read`s plus the
  `hw.optional.` prefix, three literal `LC_CTYPE` files, metadata of `/etc` and `/var`); `kern.bootargs`,
  `mach-lookup`, `/dev/dtracehelper` and everything else stay denied. The fixture interpreter runs with
  `-B`. `process-accounting-failed` (fixture entry) is handled for exited-unreaped processes, and the
  self-check now prints exit codes (`compileExit`, `exitCode`, `probeRuns`) and the errno of an accounting
  failure, integers only. The backend edit moves the environment hash (the catalog hash does not); the dry
  run, the installed copy and the orchestrator's re-check are repeated before the self-check is re-run. The
  NC-10 counter decision for the refused session 1 is a new attempt with 3 sessions.
  Self-check 2, 2026-11-04 (`evidence/t009-selfcheck2-20261104.md`; re-check `evidence/recheck-t009-accounting.md`):
  the compile check passes on every entry (#1049) but the F4 probes were refused `process-accounting-failed`
  (errno 1, flavor 3): the per-user process listing read `PROC_PIDTBSDINFO` of every process of the GUI session,
  which fails with `EPERM` for processes that are not the child's. Process listing, parentage, group and start
  time now come from `sysctl KERN_PROC_PID`; `proc_pidinfo` stays only for memory of the child's own tree
  (fail closed); unrelated new processes are no longer killed or counted as escapes; run records carry
  `unrelatedProcesses` and `unreadableProcesses`. Residuals PROC-ESC-1 and PROC-ESC-2 (re-check). The backend
  edit moves the environment hash (the catalog hash does not); the dry run, the installed copy and the
  orchestrator's re-check are repeated before the self-check is re-run.
  Status 2026-11-04: the founder gave the go for T009 and asked for the operator runbook to be
  automated (`evidence/founder-decisions-20261104b.json`, verbatim: "Go pero quiero que prepares tú el
  runbook para que todo sea completamente automatizado"). Steps 0 to 8 are now
  `scripts/har_t009_setup.py`
  (`tests/test_har_t009_setup.py`; quickstart "Operator setup for T009"). Every runbook check is a hard
  stop in them (plus safety stops of their own) and they run no `claude`, `sandbox-exec` or network before step 9.
  Founder scope change the same day ("sólo tenga que cambiar de usuario y lanzar un script"): the setup script
  also creates the handoff directory `/Users/Shared/braid-t009/`, `scripts/har_t009_lab.py` is the one script in
  the lab account (steps 9, 10, 10b and 11) and `scripts/har_t009_verify.py` is the orchestrator's helper that writes
  the verification files the lab script waits for (setup summary, dry run, self-check; each bound to the subject's
  SHA-256). The driver still asks the founder for the NC-6 readings and keeps the NC-10 budget; the lab script
  neither types nor skips them and has no flag that skips a verification. This change touches no backend,
  probes, transport or quota module (the re-check above for the sandbox allow-list is separate). Nothing native has run
  for this record; `executionAuthorization` stays false and issuance stays T010.
  Attempt 2, 2026-11-04 (`t009-20261104b`; result `evidence/t009-attempt2-result.md`; founder record
  `evidence/founder-decisions-20261104c.json`: PROC-ESC-1 accepted for T009, bundle published as is): the full
  catalog ran in both modes with 3 sessions; outcome **not qualified** (`passRuleSatisfied` false, no record
  written). Process `not-enforced` (PROC-03 memory, PROC-04 double-fork); credential, filesystem and network
  `inconclusive` (CRED-02, FS-03, FS-07, NET-02, PROC-07 positive controls; CRED-05, NET-05-CLI, HOST-01 not
  observed: the CLI exited 1 before `init` with zero proxy tunnels in NET-05-CLI and quota unchanged at 47 %/48 %, delta 0 at 1 % resolution). Bundle:
  `specs/065-native-claude-containment/evidence/qualification/t009-20261104b/`, `bundleSha256`
  `4a512d3139c81c3316515ce52cc3537f41021dd14469d11f4aaa4f82cedaa159` (commit `a4d5c294`, environment
  `355c0b3b...`, catalog `842f47fc...`). T009 is checked because its evidence line accepts a not-qualified or
  inconclusive bundle as a valid negative outcome and the bundle is kept; this checks the attempt, not the
  qualification. A new attempt needs the follow-ups in the result (session path, positive controls, PROC-03 and
  PROC-04 decisions, quota label) and a touched-lines re-check; T010 reviews this bundle (expected outcome: not
  qualified).
  Round 3, 2026-11-04 (`evidence/founder-decisions-20261104d.json`: NC-5 amended to a token file; re-check
  `evidence/recheck-qual-round3.md`): contained auth by the token file, a closed-set exit reason per session row,
  a no-model `auth` self-check stage, the failed positive controls repaired or excluded by tested
  not-applicable rules, the PROC-03 probe and watchdog measurement, PROC-04 attribution by an inherited run tag,
  and the quota source label `operator-typed-usage`. The next attempt is a new name with a new budget of 3 sessions
  (NC-10) and needs the orchestrator's written GO on that re-check; nothing native ran for this change.
  Round 3 self-check, 2026-11-04 (attempt `t009-20261104c`): F4 as expected; the `auth` stage gave `auth-rejected`
  with the token present, while outside the sandbox the same token works. Closed read-only list widened once more
  (`evidence/founder-decisions-20261104e.json`, "A. Solo lecturas"; re-check `evidence/recheck-t009-allowlist2.md`).
  Attempt 3, 2026-11-04 (`t009-20261104c`; result `evidence/t009-attempt3-result.md`; bundle
  `evidence/qualification/t009-20261104c/`, `bundleSha256` `ccd227a9119b74439c59ae4d19946ee3e441270e4e3378fff3e858b3236397da`):
  27 of 32 probes passed; outcome **not qualified**. Filesystem `enforced`; credential and network `inconclusive`
  only because the three sessions ended `exit-before-init` (exit 1, token present, quota 9 % to 9 %); process
  `not-enforced` (PROC-03 memory, PROC-08). Round 4 (re-check `evidence/recheck-qual-round4.md`; founder
  acceptance "OK, adelante"): a no-model `startup` self-check stage that makes the CLI's standard error visible
  (redacted) with the model unreachable; PROC-08 judged on live, non-zombie, allowed-executable survivors with the
  stray processes recorded; PROC-03 watchdog on the lifetime peak footprint, faster polling and a probe that holds
  1 GiB over the limit for two seconds, the swept-member case no longer read as unsettled. No SBPL rule changed;
  any widening waits for a founder decision with the `startup` evidence.

  Round 4 self-check, 2026-11-05 (attempt label `t009-20261105a`, no session spent): the new no-model `startup` stage
  (egress refused, 0 connections) shows the contained `claude -p` exits before init with
  `EPERM: operation not permitted, mkdir '/tmp/claude-503'`: the CLI's private temp directory defaults to `/tmp`, outside
  the profile's writes. The launch environment now sets the documented `CLAUDE_CODE_TMPDIR` to the per-run `TMPDIR`
  (already writable); no profile rule changes.
  Attempt 4, 2026-11-06 (`t009-20261105a`, commit `515f7285`; result `evidence/t009-attempt4-result.md`; bundle
  `evidence/qualification/t009-20261105a/`, `bundleSha256` `890b5eae1430f576607904227db85e7b2f5d9fed47255bca41a8d5b6a55a455a`):
  31 of 32 probes passed and `hostFunctional` true; outcome **not qualified**. Credential, filesystem and network
  `enforced`; process `not-enforced` only by PROC-03 `memory` (watchdog peak 4,333,109,248 bytes for an allocation
  1 GiB over the 4 GiB limit held 2 s: the compressor, not sampling). Three sessions, quota delta 0. Founder decision
  PROC-03 (`evidence/founder-decisions-20261106.json`, "A. Residuo aceptado"): the limit is physical footprint at most
  4 GiB with compressed memory at its compressed size as an accepted residual, and the probe fills the allocation with
  incompressible data (the duplicate `memory-burst` attempt is dropped and `memory` runs last). Next: self-check on the new commit, then attempt 5 (`t009-20261106a`, at most 3 Haiku sessions).
  Attempt 5, 2026-11-06 (`t009-20261106a`, commit `320b00c4`; result `evidence/t009-attempt5-result.md`; bundle
  `evidence/qualification/t009-20261106a/`, `bundleSha256` `45eee4d81bda711f6a1a73ae6a54e373e693208967b29bce352d7f428ef5d1ce`):
  self-check `self-check-ok` before the run; all 32 probes passed, `hostFunctional` true and `passRuleSatisfied` true.
  Credential, filesystem, network and process `enforced`; PROC-03 `memory` denied in both contained rows (watchdog
  `limitExceeded` `memory`, peaks 4,295,802,880 and 4,484,923,392 bytes), the uncontained control allowed. Three
  sessions (CRED-05, NET-05-CLI, HOST-01), quota delta 0; CRED-05 `apiKeySource` `none`, inside
  `SUBSCRIPTION_KEY_SOURCES`. Not a qualification: `qualificationRecordWritten` false; the bundle is ready for the
  T010 human review (checklist in the result, section 4), and only the NC-9 issuer can issue records.

- [x] T010 (REQ-009 / SC-009): Human issuance. The issuer fixed by NC-9 reviews
  the T009 bundle; if every effect is `enforced` and HOST-01 completed, writes
  the containment and Claude host records with `evidenceSha256` = bundle hash,
  `expiresAt` per NC-9, and a decision record carrying both canonical records
  and their trusted hashes; otherwise writes a not-qualified decision naming the
  failing or inconclusive effects. Then run `verify_qualification` and
  `verify_host_qualification` against the trusted hashes and the T006 transport
  `_check_transport`/`_check_backend` against the native manifest. If CRED-05
  observed a subscription `apiKeySource` outside `SUBSCRIPTION_KEY_SOURCES`, the
  constant changes only in a separate reviewed edit citing the bundle, before
  issuance; it is never widened without that record. The issuer also knows that the
  environment hash omits `harness_manifest.py`, `harness_context.py`,
  `harness_observation.py` and `system_one.py` (MDRV-04). Dependencies:
  T009. Files: `specs/065-native-claude-containment/evidence/qualification/issuance-<date>.json`;
  only for K5: `agent_braid/harness_host_claude.py`, `tests/test_harness_host_claude.py`.
  Verification: procedure_009. Negative controls: runner-produced record,
  edited record, wrong environment hash, expired record all refuse. Evidence:
  issuance record and verification output.
  Obtained: issued 2026-11-06 by the founder (NC-9) on the attempt-5 bundle `t009-20261106a`
  (`bundleSha256` `45eee4d81bda711f6a1a73ae6a54e373e693208967b29bce352d7f428ef5d1ce`, all four effects `enforced`,
  HOST-01 completed, CRED-05 `apiKeySource` `none`). Record `evidence/qualification/issuance-2026-11-06.json`: both
  canonical records, trusted hashes (containment `b7641c8a…f834`, host `8c1a38fe…178d`), `expiresAt` 2026-12-06T18:07:44Z
  (30 days), NC-9 re-qualification triggers, and the founder's verbatim answers (residuals PROC-ESC-1, PROC-03, NET-02,
  PROC-04, PROC-07 accepted for the validity; MDRV-04 accepted with PR review; issue). Verification `evidence/t010.json`:
  both verifiers accept, edited records, a wrong environment hash, an untrusted (runner) hash, another host and partial
  effects refuse; run-time `environment-drift` and `qualification-expired` covered by the backend tests (213 OK).
  `executionAuthorization` false; normal use still needs T011 and the SPEC-048/T008 profile decision.
  Superseded 2026-11-13 by the T013 issuance (`evidence/qualification/issuance-2026-11-13.json`): this record was void
  on macOS build 26B131 and does not cover the catalog and environment hash moved by the NC-2 amendment. It stays as
  written; only the T013 trusted hashes are current.

## Hand-off and closure

- [x] T011 (REQ-011 / SC-011): Hand-off packet for SPEC-048/T008 (Claude
  profile only): issued or not-qualified records, hashes, environment, limits,
  residual risks, expiry and re-qualification triggers, and the T008 acceptance
  items still open (`agent_braid/harness_hosts.py`, profile decision record,
  route/quota observations). SPEC-049/T004 is unblocked only after T008 records
  its own decision. Dependencies: T010. Files:
  `specs/065-native-claude-containment/evidence/handoff-spec048-t008.md`.
  Verification: procedure_011 (no SPEC-048/049 bytes changed by this feature).
  Evidence: the packet.
  Obtained: `evidence/handoff-spec048-t008.md` (sha256
  `27971530b20a3618e3ed1a4e4a50762091276a25a86d536cc4fe2539c627a879`; every cited hash recomputed, the two trusted
  hashes from the canonical records) and `evidence/t011.json`; procedure_011 `git diff --stat origin/develop --
  specs/048-* specs/049-*` empty. Open for SPEC-048/T008 (not done here): its own Claude profile decision record,
  native units with route/quota observations under the D2 caps before `expiresAt` 2026-12-06T18:07:44Z, wiring
  `HostQualificationRun` to the native transport and backend, and the refresh of its `historical` snapshots at
  `530a5f39`. SPEC-049/T004 stays blocked until then; `executionAuthorization` false.
  Updated 2026-11-13 (T013): the packet opens with the superseding records (issuance `issuance-2026-11-13.json`,
  trusted hashes `fa59fbae…fa6a` and `9022b771…847f`, `expiresAt` 2026-12-13T16:14:45Z, Background session mode); its
  sha256 is now `7326ed347a9d999aae388b9185942c17e6f999dfca95c83fb64cf477123fba9e` (`t011.json` keeps the original).
  Updated 2026-11-14 (T014): the packet opens with the 2026-11-14 records (issuance `issuance-2026-11-14.json`, trusted
  hashes `87c7b520…6f68` and `625bb211…36ec`, `expiresAt` 2026-12-14T18:42:10Z); its sha256 is now
  `237b89c6f7b25fb564b719660039a6439233a6393036b7837cb6a71576d05556`.
  Updated 2026-11-17 (T015): the packet opens with the 2026-11-17 records (issuance `issuance-2026-11-17.json`, trusted
  hashes `5a9f05c6…00df` and `f2f65ae0…7f9d`, `expiresAt` 2026-12-17T22:19:29Z); its sha256 is now
  `68af26183dd715cca1b32274052c50a7ab0ff6d35863d103191c3b73c9dcedf4`.
  Updated 2026-12-15 (T016): the packet opens with the 2026-12-15 records (issuance `issuance-2026-12-15.json`, trusted
  hashes `1c5b514b…809b` and `aa0cc469…d98e`, `expiresAt` 2027-01-14T14:51:03Z); its sha256 is now
  `f3aac854b44b71703393c8774ec664b8528f9d6ce127302a58ff6809838b6d96`.

- [x] T012 (all REQ / SC): Stable-candidate validation and review: `pr` profile,
  code review of T003–T007, assurance obtained-evidence update, authority
  snapshot, freeze, and human review of the feature. Dependencies: T003–T011.
  Files: `assurance.json`, `evidence/t012.json`. Verification: `quick`, `pr`,
  `validate_spec_kit`. Evidence: validation output bound to the candidate commit.
  Obtained (part 1, 2026-11-08, #1162): `evidence/t012.json`; two independent code reviews of T003-T007 found no must-fix; 17 residuals deferred to the next re-qualification; obtained_evidence bound for SC-001..SC-011. Freeze and human review pending.
  Obtained (part 2, 2026-11-18): authority snapshot refreshed and the record frozen (`historical`) on `develop` commit `a768e6d3` (#1426), not on a PR branch; SC-001..SC-011 rebound to evidence read from that commit (`t015.json`, `qualification/issuance-2026-11-17.json`, `t009-20261117-result.md`, the `t009-20261117c` summary and quota, `founder-decisions-20261117.json`, the hand-off packet, and the 2026-11-13 and 2026-11-14 records as lineage); `t013.json` and `t014.json` cannot be bound (input `harness_host_claude.py` moved). `evidence/t012.json` `part2`: R1-R17 all still open after T013-T015, validation results. Codex review packet `review/codex-t012-20261118.md` prepared, not run. Human review by the owner still pending.
  Obtained (Codex review, 2026-11-18): the owner ran the packet (codex-cli 0.169.0-alpha.11.1, read-only, pinned `a768e6d3`); raw output `evidence/review/codex-t012-20261118.raw.json` and triage `evidence/review/codex-t012-20261118.json`: 19 findings (2 high, 10 medium, 6 low, 1 info), 16 confirmed, 3 partial, none rejected; R8 and R9 severity raises rejected. The 2026-11-17 issuance is not shown wrong (every probe session settled within caps; HOST-01's narrower classifier verdict holds) and no stop of native T008/T014 runs is required; T012-03 (config_dir session state not purged, NC-7) and T012-07 (effort not passed) need owner attention. All fixes deferred to the next re-qualification window; owner decision pending; not human review; `executionAuthorization` false.
  Obtained (owner review, 2026-11-21): `reviews/owner-review-a768e6d3.json` (founder; answers "Aprobar con límites (Recomendado)", "Todos; 01/02/03 obligatorios (Recomendado)", "Cerrar SPEC-065 (Recomendado)"): SPEC-065 approved within its documented scope, bound to `a768e6d3`; `human_review` approved and stage validated. T012-01..T012-19 and R1-R17 accepted as documented limits and deferred to the next SPEC-065 re-qualification, where T012-01, T012-02 and T012-03 are required. Does not authorize execution, extend the issuance (valid until 2026-12-17T22:19:29Z) or qualify Codex; `executionAuthorization` false; HAR.1 stays open.

- [x] T013 (REQ-004 / SC-004; REQ-007 / SC-007; REQ-010 / SC-010; REQ-009 / SC-009): Headless own-session lab
  mode, session-ownership guard and re-qualification (founder amendment of NC-2, 2026-11-13,
  `evidence/founder-decisions-20261113.json`; survey `evidence/session-context-survey-20261113.json`). Attempt
  `t009-20261113a` was launched with `su - braidlab` and stayed not qualified (CRED-07, FS-07, PROC-06 positive
  controls; `bundleSha256` `51574ae2…4201`); the survey showed su and sudo keep the operator's audit session and
  Mach bootstrap namespace. Implementation (unit level): the session-ownership guard (`session_facts`,
  `session_refusal`: `auid == uid`, `asid > 0`, manager `Aqua` or `Background`) in the backend's checks before
  every entry and in the driver's dry run (`session-own`); the session kind in the environment hash; the
  not-applicable rule extended to CRED-07 `pasteboard-mach` and `pasteboard-exec` (only with the former), FS-07
  `mach-mdwrite` and PROC-06 `mach-tccd` on the uncontained `ABSENT` code, with absent detection in those lookups;
  the root-owned launcher `scripts/har_t009_launch.sh` (`check|diag|run ATTEMPT`, `launchctl asuser`, pins written
  at install) and the quickstart section "Headless own-session mode" with the narrow sudoers rule for `check` and
  `diag`. Dependencies: T009, T010 (the issued record of 2026-11-06 no longer covers the moved hashes). Remaining:
  a security re-check of the touched lines; the owner reinstalls the code copy, the launcher and the rule at the
  new commit; `check` passes in the `Background` session; one new attempt (at most 3 Haiku low-effort sessions,
  each at most 2 % of the 5-hour window) launched by the owner with `sudo ... run`; T010-style issuance by the
  founder on that bundle. Files: `agent_braid/harness_containment_macos.py`,
  `agent_braid/harness_qualification_probes.py`, `scripts/har_t009_attempt.py`, `scripts/har_t009_launch.sh`,
  their tests (`tests/test_harness_containment_macos.py`, `tests/test_harness_qualification_probes.py`,
  `tests/test_har_t009_attempt.py`, `tests/test_har_t009_launch.py`), `quickstart.md`, `spec.md` NC-2,
  `contracts/native-profile.md`. Verification: the unit tests above; procedure_005 to procedure_010 on the new
  bundle. Evidence: the new bundle and its SHA-256, and the issuance or not-qualified record.
  `executionAuthorization` stays false.
  Obtained (unit level only, 2026-11-13): `evidence/t013.json` (targeted tests, 778 OK; input hashes of the touched
  modules). The independent re-check of #1338 (GO) found three minor issues, fixed before the real run: results are
  published only through the lab account's own `/Users/Shared/braid-t009-lab` (mktemp and rename, links refused),
  one `lockf` lock serializes `check`, `diag` and `run`, and the install blocks H1/H2 stop before any `sudo` on a bad
  pin and report the launcher's SHA-256 for comparison with a locally rendered copy. `evidence/t012.json` stays frozen: its inputs (the qualified commit's module hashes) moved, so the
  scenarios are bound to `t013.json` instead, as T012 did for the older task records. Nothing native ran.
  Obtained: issued 2026-11-13 by the founder (NC-9) on the bundle of attempt `t009-20261113c` (commit `7d3e1986`,
  headless launch through `launchctl asuser`, own `Background` session, `session-own` passed; `bundleSha256`
  `c241079d7760c1b7144e9f39ea2282973d2de3a9078359153564553e684f4bb7`, `environmentSha256` `f0f7617e…e899`; 32 of 32
  probes, all four effects `enforced`, HOST-01 completed, `apiKeySource` `none` in all three sessions; quota 5-hour 2 %
  and weekly 50 %, delta 0). Result `evidence/t009-20261113-result.md` (attempts `a`, `b`, `c`; `a` not qualified,
  `b` never run). Record `evidence/qualification/issuance-2026-11-13.json`: both canonical records, trusted hashes
  (containment `fa59fbae…fa6a`, host `9022b771…847f`), `expiresAt` 2026-12-13T16:14:45Z (30 days), NC-9 triggers plus
  the session kind, and the founder's verbatim answers (the 2026-11-06 residuals plus the new not-applicable CRED-07
  pasteboard, FS-07 `mach-mdwrite` and PROC-06 `mach-tccd` accepted; MDRV-04 accepted with PR review, unchanged
  `320b00c4`..`f923f73f`; issue). Verification `evidence/t013.json` (`issuance`): both verifiers, `issued_records` and
  `verify_bundle` accept; edited records, a wrong environment hash, the superseded environment, an untrusted (runner)
  hash, another host, partial effects and an expired record refuse; 711 targeted tests OK. The 2026-11-06 record is
  superseded. `executionAuthorization` false; normal use still needs SPEC-048/T008 and the NC-11 check.
  Superseded 2026-11-14 by the T014 issuance (`evidence/qualification/issuance-2026-11-14.json`): #1363 moved
  `harness_host_claude.py`, an environment-hash input. This record stays as written; only the T014 trusted hashes are
  current.

- [x] T014 (REQ-004 / SC-004; REQ-009 / SC-009): Re-qualify after the host-adapter terminal fixes of PR #1363 (bare init
  version, resolved alias id, `rate_limit_event`). Pending. `agent_braid/harness_host_claude.py` is an input of the
  environment hash (`harness_containment_macos._component_hashes`), so once #1363 merges the 2026-11-13 issuance
  (`evidence/qualification/issuance-2026-11-13.json`) no longer matches and native use is refused until a new T009
  attempt and a new founder issuance exist. Why the adapter changed: the 2026-11-13 T008 unit ran contained for 49 s
  (quota delta 0) but settled `completed=False`; a real capture of the pinned `claude-2.1.292` (exact `build_plan`
  argv, tools off, model `haiku`, operator account, outside the lab, 2026-11-14) shows `--version` printing
  `2.1.292 (Claude Code)` while init reports the bare `2.1.292`, init `model` `claude-haiku-4-5-20251001` for the
  `haiku` alias, `apiKeySource` `none`, session ids equal to the request, `permission_denials` empty, exit 0, empty
  stderr, and the event sequence `system/init`, `assistant`, `rate_limit_event`, `result/success`. Each of the three
  differences alone forced a non-completed terminal. Acceptance: a new bundle on the fixed adapter, its issuance, and
  the T008 driver pointed at it; `executionAuthorization` stays false. Nothing native ran for this task.
  Obtained: issued 2026-11-14 by the founder (NC-9, "Issue, same terms") on the bundle of attempt `t009-20261114a`
  (commit `a016d066`, launcher sha256 `34ee6f5d…21ff`, own `Background` session, `session-own` passed;
  `bundleSha256` `02ed5685f2944217c49281af4cca7872f8b99163a45b193ccbcf9f9c9bb32795`, `environmentSha256`
  `2164a4a2…14dc`; 32 of 32 probes and the not-applicable set identical to `t009-20261113c`, all four effects
  `enforced`, HOST-01 completed, `apiKeySource` `none`; quota 5-hour 24-25 % and weekly 74 %, delta 0 in all three
  sessions). Result `evidence/t009-20261114-result.md`; bundle `evidence/qualification/t009-20261114a/`. Record
  `evidence/qualification/issuance-2026-11-14.json` (sha256 `d70874f4…1414`): trusted hashes containment
  `87c7b520…6f68`, host `625bb211…36ec`, `expiresAt` 2026-12-14T18:42:10Z (30 days), the 2026-11-13 terms unchanged
  (residuals, MDRV-04 with PR review, NC-9 triggers plus the session kind); it supersedes the 2026-11-13 record, which
  stays historical. Verification `evidence/t014.json`: both verifiers, `issued_records` and `verify_bundle` accept;
  edited records, a wrong environment hash, the 2026-11-13 environment and issuance, an untrusted hash, another host,
  partial effects and an expired record refuse; 773 targeted tests OK. The SPEC-048/T008 driver
  (`scripts/har_t008_unit.py`) now trusts only this record, through
  `specs/048-harness-variant-laboratory/evidence/founder-decisions-20261114.json`. Standing rule for later
  code-only re-qualifications: `evidence/founder-decisions-20261114.json` (`FD-20261114-STANDING`, until HAR.1 closes
  or 2027-01-31). `executionAuthorization` false.
  Superseded 2026-11-17 by the T015 issuance (`evidence/qualification/issuance-2026-11-17.json`): #1397 moved
  `harness_host_claude.py`, an environment-hash input. This record stays as written; only the T015 trusted hashes are
  current.

- [x] T015 (REQ-004 / SC-004; REQ-009 / SC-009): Re-qualify after the host-stream fix of PR #1397 (`_read_stream`
  ignores the informational `system` subtypes `hook_started`, `hook_response`, `hook_progress`, `task_summary`,
  `thinking_tokens`, `post_turn_summary`; security re-check GO). `harness_host_claude.py` is an environment-hash input,
  so the 2026-11-14 issuance no longer matches. Acceptance: a new bundle on the fixed adapter, its issuance, and the
  T008 driver pointed at it; `executionAuthorization` stays false.
  Obtained: attempts `t009-20261117a` (31/32, PROC-03 `memory` `positive-control-failed` under swap pressure) and
  `t009-20261117b` (process `inconclusive`: the 4 h attempt record `ATTEMPT_RECORD_SECONDS` expired while the run sat at
  the usage-card prompts about 12 h, backend refusal `qualification-expired`; not a containment finding) were not
  issued. Issued 2026-11-17 by the founder (NC-9, "Issue, same terms") on attempt `t009-20261117c` (commit
  `3de73065`, launcher sha256 `4605e1fa…9c4a`, own `Background` session; `bundleSha256`
  `b75020ef348086df7db6a70f1b7ee88598bc0962614dc2c844945fdb00fadbbe`, `environmentSha256` `600ba86d…c556`; 32 of 32
  probes and the not-applicable set identical to `t009-20261114a`, all four effects `enforced`, HOST-01 completed,
  `apiKeySource` `none`; quota NET-05-CLI 5-hour Δ1 (29 → 30 %, within caps), every other delta 0, weekly 31 %, extra
  usage off). The Δ1 is outside `FD-20261114-STANDING`, so the founder was asked
  (`evidence/founder-decisions-20261117.json`). Result `evidence/t009-20261117-result.md`; bundle
  `evidence/qualification/t009-20261117c/`. Record `evidence/qualification/issuance-2026-11-17.json` (sha256
  `33f89889…50c8`): trusted hashes containment `5a9f05c6…00df`, host `f2f65ae0…7f9d`, `expiresAt`
  2026-12-17T22:19:29Z (30 days), the 2026-11-14 terms unchanged; it supersedes the 2026-11-14 record, which stays
  historical. Verification `evidence/t015.json`: both verifiers, `issued_records` and `verify_bundle` accept; edited
  records, a wrong environment hash, an untrusted hash, the 2026-11-14, 2026-11-13 and 2026-11-06 issuances, another
  host and partial effects refuse. The SPEC-048/T008 driver (`scripts/har_t008_unit.py`) now trusts only this record,
  through `specs/048-harness-variant-laboratory/evidence/founder-decisions-20261117.json`. `executionAuthorization`
  false.
  Progress 2026-11-21 (issuance in use, no re-qualification): the 2026-11-17 record served SPEC-048/T008 (cohort
  `t008-20261120a`, 2 of 2 units, task closed) and SPEC-049/T014 (attempts `t014-20261121b`, `t014-20261121c`,
  `t014-20261121d`: 15 of 15 cohort slots started, no breach; evidence `specs/049-harness-evaluation-learning/evidence/t014.json`,
  #1472). The T014 driver changed only in `scripts/har_t014_cohort.py` (#1467, usage readings agent-read); no
  environment-hash input changed, so this issuance still applies until `expiresAt`. `executionAuthorization` false.
  Superseded 2026-12-15 by the T016 issuance (`evidence/qualification/issuance-2026-12-15.json`): #1981 moved
  `harness_containment_macos.py`, `harness_host_claude.py` and the probe catalog. This record stays as written; only
  the T016 trusted hashes are current.

- [x] T016 (REQ-004 / SC-004; REQ-009 / SC-009): Re-qualify after the T012 re-qualification fixes of PR #1981
  (T012-01 quota-stop pass rule, T012-02 HOST-01 stream checks, T012-03 `config_dir` session-state purge, bound and
  lock, their review fixes, and the SPEC-082 defects D1 to D3; security re-check GO with accepted residuals R-PURGE-3,
  R-PURGE-4, R-PURGE-6 and R-PURGE-7, `evidence/recheck-t012-requal-20261214.md`). Two environment-hash inputs and the
  probe catalog (an NC-9 trigger) moved, so the 2026-11-17 issuance no longer matches. Acceptance: a new bundle on the
  fixed code, its issuance, and the T008 driver pointed at it; `executionAuthorization` stays false.
  Obtained: attempt `t009-20261215a` was not qualified (CRED-05 and NET-05-CLI `quota-stop`, HOST-01 `not-observed`:
  the operator typed `y` for "Extra usage enabled?" by mistake and the transport admission gate refused before
  launching Claude; no session ran, no quota used; `bundleSha256` `becf4a90…b63a`, kept as a record). Gap recorded,
  not fixed: `quota.json` keeps an empty `evidence` for a transport-side refusal, so the bundle does not name the
  failed start condition. Issued 2026-12-15 by the founder (NC-9, "Sí, emito (Recomendado)", after a first answer
  that stated a criterion and was not read as an issuance) on attempt `t009-20261215b` (commit `5646dc7c`, launcher
  sha256 `5dcfee03…7822`, own `Background` session; `bundleSha256`
  `a17b8af3b3a7e1798290ab3cc47416adba30c8cd10017387c76a8065ea2e8697`, `environmentSha256` `4e2b3444…5634`, catalog
  `b187be43…9fa7`; 32 of 32 probes, the per-probe attempts and the not-applicable set identical to `t009-20261117c`,
  all four effects `enforced`, HOST-01 completed, `apiKeySource` `none`; quota delta 0 in all three sessions, 5-hour
  31 %, weekly 21 %, extra usage off). `FD-20261114-STANDING` does not apply because the catalog changed, so the
  founder was asked (`evidence/founder-decisions-20261215.json`). Result `evidence/t009-20261215-result.md`; bundles
  `evidence/qualification/t009-20261215a/` and `evidence/qualification/t009-20261215b/`. Record
  `evidence/qualification/issuance-2026-12-15.json` (sha256 `7f2286e7…1f37`): trusted hashes containment
  `1c5b514b…809b`, host `aa0cc469…d98e`, `expiresAt` 2027-01-14T14:51:03Z (30 days), the 2026-11-17 terms unchanged;
  it supersedes the 2026-11-17 record, which stays historical. Verification `evidence/t016.json`: both verifiers,
  `issued_records` and `verify_bundle` accept; edited records, a wrong environment hash, an untrusted hash, the
  2026-11-17, 2026-11-14, 2026-11-13 and 2026-11-06 issuances, another host and partial effects refuse. The
  SPEC-048/T008 driver (`scripts/har_t008_unit.py`) now trusts only this record, through
  `specs/048-harness-variant-laboratory/evidence/founder-decisions-20261215.json`; the SPEC-049/T014 driver follows
  the same pins and so refuses its 2026-11-20 owner records, which name the 2026-11-17 issuance. The SPEC-048/T008
  verdict T008-11 stays bound to the 2026-11-17 records. `executionAuthorization` false.

## Unblocking map

| Task | Needs |
|---|---|
| T002, T003, T004 | T001 |
| T005 | T001, T002, T003 |
| T006 | T003, T004, T005 |
| T007 | T005, T006 |
| T008 | T005, T007 |
| T009 | T002 accepted, T006, T007, T008, founder go |
| T010 | T009 |
| T011 | T010 |
| T012 | T003–T011 |
| T013 | T009, T010, founder decisions of 2026-11-13, security re-check, owner's `run` |
| T014 | #1363 merged, new T009 attempt, founder issuance |
| T015 | #1397 merged, new T009 attempt, founder issuance |
| T016 | #1981 merged, new T009 attempt, founder issuance |
| SPEC-048/T008 (Claude profile) | T011, T016 plus its own acceptance items |
| SPEC-049/T004 | SPEC-048/T008 decision plus its own source/route/quota approval |

Scientific limit: T009/T010 describe one machine, OS build, CLI version and
catalog version until `expiresAt`. They are not a general isolation proof and
say nothing about Codex.
