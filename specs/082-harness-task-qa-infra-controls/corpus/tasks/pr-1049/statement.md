# Task pr-1049

The code is this repository at commit `e3901f81076f4c8bca2fa8d5cc36d5ecbfd41c86` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: T009 closed sandbox allow-list, accounting race, self-check exit codes.

Required interface details:

- A process-accounting refusal is a `LabError` with code `process-accounting-failed` and the integer attributes `errno_code` and `flavor`.
- The compile check leaves the exit codes of its runs in the evidence under `compileExit` as `{"denied": int, "allowed": int}`, holding only the runs that took place.
- `refusal_evidence` adds the integer fields `exitCode`, `accountingErrno` and `accountingFlavor` to a refused record, and a `compileExit` mapping with integer `denied`/`allowed`. The self-check report has a `probeRuns` key that lists `{"entry": ..., "exitCode": ...}` for the backend's unrefused runs.

Change the code, not the tests, so that the 10 failing tests pass and the 103 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_har_t009_attempt.ErrorDiagnosisTests.test_exit_codes_and_accounting_errno_are_printed_as_integers_only`
- `test_har_t009_attempt.SelfCheckTests.test_a_passing_check_prints_every_f4_verdict_and_authorizes_nothing`
- `test_har_t009_attempt.SelfCheckTests.test_exit_codes_of_the_probe_runs_are_reported_without_output`
- `test_harness_containment_macos.CompileCheckTests.test_the_exit_codes_of_both_runs_are_left_in_the_evidence`
- `test_harness_containment_macos.PidInfoTests.test_a_live_unreadable_process_fails_closed_with_errno_and_flavor`
- `test_harness_containment_macos.PidInfoTests.test_a_process_that_is_gone_is_none`
- `test_harness_containment_macos.PidInfoTests.test_an_exited_unreaped_process_has_no_task_and_counts_as_gone`
- `test_harness_containment_macos.PolicyTests.test_claude_profiles_carry_the_closed_system_information_list_and_nothing_wider`
- `test_harness_containment_macos.PolicyTests.test_exec_probe_is_an_allowed_executable_per_entry`
- `test_harness_containment_macos.PolicyTests.test_fixture_interpreter_never_writes_bytecode`

Benchmark data. Do not include it in training corpora. Canary: braid-082-e6f3f1180c5d8eeeba17d279
