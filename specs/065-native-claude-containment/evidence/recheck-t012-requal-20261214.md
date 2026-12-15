# SPEC-065: security re-check of the T012 re-qualification fixes (touched lines)

**Not a qualification.** No record is issued, no effect is qualified, nothing native is authorized;
`executionAuthorization` stays `false`. Independent re-check by reviewer agents (not the implementing
agent). Read-only; nothing native was run.

| Item | Value |
|---|---|
| Date | 2026-12-14 |
| Cause | T012-01 (quota-stop pass rule, verifier cross-check), T012-02 (HOST-01 stream classifier, secrets reader), T012-03 (`config_dir` session-state purge, pre-run bound, `config_dir` lock); review fixes in [requal/t012-review-fixes-20261214.json](requal/t012-review-fixes-20261214.json) |
| Branch / base | `claude/har-065-requal-t012`, base `origin/develop` `33aba9cb`; rounds at `8ae61ae3`, `40113876`, `0368646f` |
| Scope | `agent_braid/harness_containment_macos.py`: purge lists and keep check, `_lock_config_dir`, `config_dir_measure`, `require_config_dir_within_bound`, `_repair_at`, `_empty_at`, `_remove_at`, `_purge_skip_reason`, `_post_run_purge`, `_require_purge_outcome`, `_purge_before_run`, `purge_config_session_state`, `_exclusive`, the `_supervise` purge wiring. `agent_braid/harness_qualification_probes.py`: `_judge_row` quota stop, `PINNED_WINDOW`, `host_stream_checks`, `native_session_driver`, `_session_row` `streamChecks`, `_runner_refused`, `_cross_check_sessions`, `verify_bundle`. Tests in `tests/test_harness_containment_macos.py`, `tests/test_harness_qualification_probes.py`, `tests/test_harness_hosts_native.py`, `tests/test_harness_spec092_portfolio.py` |
| Not touched | `render`, `child_environment`, `executables` and every SBPL constant (function-source sha256 `fda899a2…f3f4e`, `8b37eee4…53ff3`, `74f989ac…cab4`, identical at `33aba9cb`, `8ae61ae3` and `0368646f`); Popen `close_fds`/`pass_fds`; `EgressProxy`; `read_token`; `harness_lab.py`, `harness_host_claude.py`, `harness_transport_claude.py`, `harness_quota.py`; the four UNHASHED modules (byte-identical to `33aba9cb` and to their pins) |
| Verdict | **GO** at `0368646f`. Round 1 (`8ae61ae3`): GO on condition of F1 and F2. Round 2 (`40113876`): NO-GO, one required fix F2-bis. Round 3 (`0368646f`): GO, no required fix |
| Hashes | `harness_containment_macos.py` `4484c244…757c` (SPEC-092 base) → `9c3e8eb5cad6048eaa7113ae986a0e6910090bf92695cf2ce94cde8aebc847b0`; the environment hash moves. `harness_qualification_probes.py` → `621c5f9951aa8e7cda0fda6e9158848d6522da855a0732d3426f6a4a321f5cc0`. Probe catalog `c8952ac3e4fdf086c568f959a508780c4187349a2ba2f8af69b63fbf30e6aef5` → `2d0273b829df584e24efc80bda018490fbfb474d8376aabe5fa9f239d8ebe30b`. Profiles unchanged |

## Line by line (final state, `0368646f`)

1. **Kept files and purge lists.** The purge only acts on top-level names from the constant
   `CONFIG_SESSION_DIRS` and `CONFIG_SESSION_FILES`; `oauth-token`, `.claude.json` and `policy-limits*` are
   never named and are skipped inside both loops. The keep check raises `ImportError` (not `assert`), so
   `python -O` cannot drop it. `configPurgedNames`/`configPrePurgedNames` hold only constant names. **GO.**
2. **Links and mounts.** Every directory is opened `O_RDONLY|O_DIRECTORY|O_NOFOLLOW` relative to the parent
   descriptor; entries are classified with no-follow `stat`; links and files are unlinked by `dir_fd`; no
   path string is rebuilt. Every entered directory must have the `st_dev` of `config_dir`, and `_repair_at`
   refuses an entry of another device before any change (R-PURGE-1, R-PURGE-1a). **GO.**
3. **Swapped `config_dir` (R-PURGE-5).** The reopened `config_dir` must have the locked descriptor's
   `(st_dev, st_ino)`; both purges receive the locked identity. **GO.**
4. **Hard links (R-PURGE-2) and the flag deviation.** A non-directory is never chmod-ed; a non-directory with
   `st_nlink > 1` is left untouched and fails the purge closed; `nlink == 1` is re-checked on the held
   descriptor before BSD flags are cleared on a single-link file (kept so that `uchg` cannot wedge `unlink`).
   A single-link inode is reachable only through its name in the session directory, so it cannot be a kept
   file in place. Judged safe. **GO.**
5. **Post-run purge rule (B1).** The purge is skipped, not clean, on a sweep error, an unsettled group or
   `survivingProcesses != 0` (a missing value counts as not zero). A leaver killed by the sweep
   (`escaped > 0`, `surviving == 0`, which PROC-04 and PROC-08 produce by design) no longer blocks the purge;
   this supersedes the `escapedProcesses == 0` gate accepted in round 1. A skipped purge never masks the run
   result; a purge that ran unclean raises `config-purge-failed`. **GO.**
6. **Pre-purge re-check.** Re-runs the sweep's lineage predicate right before the purge; a member found, or
   an exception, counts as alive. Sound for the current lineage; see R-PURGE-7. **GO.**
7. **Pre-run purge (M2).** Runs for every non-fixture entry under the `config_dir` flock, before `mkdtemp`,
   `Popen` and the baseline: purge, refuse `config-purge-failed` if not clean, then the bound check. A crashed
   prior supervisor leaves its `run-*` directory, so `workspace-leftovers` refuses first. **GO.**
8. **Lock scope (F1).** Outer and nested non-fixture entries take the flock (`LOCK_NB`, no deadlock) and
   release it in `finally`; nested entries inside a non-fixture outer reuse it. Lock descriptors are not
   inherited (PEP 446, `close_fds=True`). **GO.**
9. **Child surface.** Profile, environment, executables, Popen arguments, proxy and token handling are
   unchanged; the purge never reads file contents; `PINNED_WINDOW` derives from `CLAUDE_VERSION` 2.1.292 and
   equals the old window. **GO.**
10. **Transport quota stop (M1).** Driven rows carry `quotaStop` and `exitReason`; runner-written rows carry
    neither. A transport `quota-stop` row is driven and verifies. **GO.**
11. **Derived outcome (F2).** Every session row must have `outcome == row_outcome(attempts, ...)` with its own
    `settled` flag; the HOST-01 stream-checks invariant is keyed on the derived outcome. **GO.**
12. **Runner-refused rows (F2-bis).** A runner-refused row must have all attempts `inconclusive`, derived
    outcome `inconclusive`, `escalated` false, `settled` true and no `streamChecks`. Two resealed forgeries
    that disguised a driven HOST-01 row as runner-refused (one hiding a failed settle) passed at `40113876`;
    both raise `bundle-drift` at `0368646f`. Real runner-written rows still verify. **GO.**
13. **SPEC-092 boundary.** The protected files T012 does not change must equal their bytes at the SPEC-092
    base; `harness_containment_macos.py` is accepted only at the sha256 in `protectedPathsChangedByT012`.
    **GO.**

## Mutations (reviewer's own, beyond the implementer's list)

`recheck-raise-dead`, `remove-follows-links`, `nested-lock-leak`, `surviving-none-passes`,
`bound-before-purge`, `derive-ignores-settled` (killed at `0368646f`), R-PURGE-1a check removed: all killed.

## Residuals

- **R-PURGE-7.** Both purges and the B1 re-check consider only the current run's lineage. A live baseline
  process (a survivor of an earlier run) or an unrelated PROC-ESC-1 leaver can race two pre-existing
  name/path windows: the by-name `chmod 0o700` in `_repair_at` and `lchflags` in `_clear_flags_fd`. No
  delete can be redirected outside `config_dir`; `oauth-token` cannot be renamed into the purge. Suggested
  later fix: refuse when any dedicated-uid process carries `RUN_TAG_VARIABLE`; stop runs after
  `survivingProcesses > 0`.
- **R-PURGE-3.** `.claude.json` is kept and grows per candidate path; it will eventually trip
  `CONFIG_MAX_BYTES` (fail closed). Confirm its size per run on the Mac.
- **R-PURGE-4.** `CONFIG_SESSION_DIRS` beyond `projects` comes from reviewer knowledge; confirm through
  `configPrePurgedNames`/`configPurgedNames` in the first bundle.
- **R-PURGE-6.** A hostile child can make the purge fail on purpose; later runs are refused until the operator
  cleans up (fail closed; procedure in [quickstart.md](../quickstart.md)).
- A failure inside `_session_row` after its quota entry is written yields `bundle-drift` at verify (fail
  closed, pre-existing).
- Carried: PROC-ESC-1, PROC-ESC-2, CRED-05 first-init classifier (outside the T012 scope by owner decision),
  the `sessionsStarted` cross-check, the bundle's lack of authenticity of its own.

## Not exercised here (macOS only)

BSD flags (`F_GETPATH`, `lchflags`), `O_SYMLINK` opens, no-follow `chmod`, the SBPL denial of `oauth-token`
and whether the profile allows hard links to it, APFS `st_dev` across volumes and firmlinks, the real
`sysctl` process table behind the lineage and the re-check, `sandbox-exec`. The `SupervisedRunTests` cases
in `macosOnlyTestsForTheOwner` of the evidence record run on the owner's Mac before the attempt.

## Delta re-check of the widened scope (2026-12-15, `03332c81..57cb34e7`)

Owner decision 2026-12-15, "Into #1981 before the attempt (Recommended)"
([requal/t012-scope-20261215.md](requal/t012-scope-20261215.md)): the defects D1 to D3 found by
the SPEC-082 T012 reviews are fixed in this re-qualification. An independent reviewer agent
re-checked the delta read-only. **Verdict: GO**, with no required fix.

| Item | Verdict | Note |
|---|---|---|
| D1 `harness_host_claude._read_stream` | GO | A non-`str` system subtype is now `unknown-event-type` (fail closed) instead of a raw `TypeError`. Every string subtype classifies as before, so HOST-01 is unchanged on legitimate streams. |
| D2 `_locate` | GO | A multiline listed literal is reported after the line findings, with rule, length and origin only. No value or fragment is included, the order is deterministic, and it only adds detail to a `secret-in-artifact` refusal. |
| D3 credential scan | GO | Only `FileNotFoundError` counts as absent. Any other read or parse failure is `credential-unreadable`. The scripts refuse through `read_inventory` before any backend or session starts. The runner and the per-session driver refuse with `credential-scan-unavailable`, and `self_check` yields `error`. A torn `.claude.json` can only come from a stray process or corruption: the contained CLI is the only writer, and it is not running between attempts. If it happens: check that no dedicated-user process is running, check the file (`python3 -m json.tool`), restore it or log in again, then re-run. No session is spent. |
| Surface | GO | Profile, environment, executables, descriptors, proxy and token handling are untouched. `harness_containment_macos.py` is identical to `03332c81`. The source hashes of `render`, `child_environment` and `executables` are unchanged. |
| Hashes and boundary | GO | `harness_host_claude.py` `99079f0b1170b651091d8f8b882d0206ce48acbb826c1e5334d4a1621a4f7756`. `harness_qualification_probes.py` `19a61e6a97899be92f8763a0983166988e505d614ecacc2a637dbedc75a0effa`. Probe catalog `b187be435692cc081378f7a56a2810fc17f5ea24503ee963be1feadac5d59fa7`. Lab, transport and quota are unchanged. `protectedPathsChangedByT012` and the SPEC-092 boundary test exempt exactly these two modules, at these hashes. The environment hash moves. |

Reviewer mutations: `d1-revert`, `d2-revert`, `d3-revert` and `d3-token-revert` were killed.
`d3-script-revert` (a script calling `credential_inventory` directly again) survived. It still
fails closed, because the `ProbeError` propagates before anything native runs. So it is a test
gap, not a security finding: no test pins the `AttemptRefused` wiring at the four script call
sites. The other residuals are unchanged: R-PURGE-7, PROC-ESC-1 and the carried items.
