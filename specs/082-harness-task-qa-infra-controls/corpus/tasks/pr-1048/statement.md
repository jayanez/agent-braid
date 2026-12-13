# Task pr-1048

The code is this repository at commit `2bdffc708485537b5c66c9a9993afa1ed5c7c097` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: T009 attempt-1 diagnosis — self-check mode and redacted secret-scan report.

Change the code, not the tests, so that the 13 failing tests pass and the 256 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_har_t009_attempt.SelfCheckTests.test_a_compile_check_refusal_has_no_compile_mark_and_runs_all_five_probes`
- `test_har_t009_attempt.SelfCheckTests.test_a_failed_f4_probe_is_reported_and_the_probes_not_reached_are_run_and_marked`
- `test_har_t009_attempt.SelfCheckTests.test_a_passing_check_prints_every_f4_verdict_and_authorizes_nothing`
- `test_har_t009_attempt.SelfCheckTests.test_a_probe_runner_that_raises_or_answers_oddly_is_an_error_verdict`
- `test_har_t009_attempt.SelfCheckTests.test_a_refusal_before_the_compile_check_names_that_stage`
- `test_har_t009_attempt.SelfCheckTests.test_an_escape_stops_the_probes_like_the_backend_does_and_marks_the_rest_not_run`
- `test_har_t009_attempt.SelfCheckTests.test_an_unexpected_exception_is_a_verdict_not_a_traceback`
- `test_har_t009_attempt.SelfCheckTests.test_it_needs_the_founder_go_and_a_ready_preflight_and_builds_nothing_otherwise`
- `test_har_t009_attempt.SelfCheckTests.test_the_backend_is_built_like_the_real_run`
- `test_harness_qualification_probes.AttemptOneReproductionTests.test_a_long_reason_code_composed_by_the_runner_does_not_refuse_the_bundle`
- `test_harness_qualification_probes.AttemptOneReproductionTests.test_changed_paths_the_bundle_records_are_safe_to_record`
- `test_harness_qualification_probes.AttemptOneReproductionTests.test_launchd_names_with_a_long_identifier_no_longer_refuse_the_bundle`
- `test_harness_qualification_probes.AttemptOneReproductionTests.test_the_stop_reason_allowance_is_narrow`

Benchmark data. Do not include it in training corpora. Canary: braid-082-2444fac50ae844c244179a6a
