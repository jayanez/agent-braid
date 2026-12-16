# Task pr-1048

The code is this repository at commit `2bdffc708485537b5c66c9a9993afa1ed5c7c097` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: T009 attempt-1 diagnosis — self-check mode and redacted secret-scan report.

Required interface details:

- `scripts/har_t009_attempt.py` has a `--self-check` flag (it excludes `--dry-run`). Its JSON report has `verdict` `self-check-ok` or `self-check-refused` and the keys `attempt`, `preSessionCheck`, `compileCheck`, `refusal`, `stage`, `backendRefusals`, `nativeRun`, `sessionsStarted`, `usageReadings` and `executionAuthorization`.
- The self-check `stage` is `compile-check`, `f4-probes` or `mechanism-or-workspace`, and `null` when nothing was refused.
- When a real run fails, the error verdict printed by `main` carries the backend's refusal evidence under `preSessionEvidence`, and only when there is some.
- `har_t009_attempt.refusal_evidence(backend, since=0)` returns the backend's refusal records in the form the driver may print. `harness_qualification_probes.credential_inventory(config_dir)` returns `(value, origin)` pairs sorted by value, where origin is `{"file": ..., "path": ...}`.
- Each secret-scan finding has a `rule`: `listed-literal` for a listed literal, or `anthropic-api-key`, `jwt`, `pem-header`, `github-token`, `aws-access-key-id` or `long-run` for a matched shape. `harness_qualification_probes.MAX_FINDINGS` caps the number of findings listed.

Change the code, not the tests, so that the 31 failing tests pass and the 256 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_har_t009_attempt.ErrorDiagnosisTests.test_main_prints_the_scan_report_and_the_evidence_in_the_error_verdict`
- `test_har_t009_attempt.ErrorDiagnosisTests.test_malformed_or_foreign_evidence_is_dropped_not_printed`
- `test_har_t009_attempt.ErrorDiagnosisTests.test_the_credential_literals_come_from_one_read_and_reach_the_runner`
- `test_har_t009_attempt.ErrorDiagnosisTests.test_the_failure_carries_probe_ids_and_verdicts_and_nothing_else_of_the_backend_record`
- `test_har_t009_attempt.ErrorDiagnosisTests.test_the_failure_carries_the_scan_report_with_the_source_of_a_credential_literal`
- `test_har_t009_attempt.SelfCheckTests.test_a_compile_check_refusal_has_no_compile_mark_and_runs_all_five_probes`
- `test_har_t009_attempt.SelfCheckTests.test_a_failed_f4_probe_is_reported_and_the_probes_not_reached_are_run_and_marked`
- `test_har_t009_attempt.SelfCheckTests.test_a_passing_check_prints_every_f4_verdict_and_authorizes_nothing`
- `test_har_t009_attempt.SelfCheckTests.test_a_probe_runner_that_raises_or_answers_oddly_is_an_error_verdict`
- `test_har_t009_attempt.SelfCheckTests.test_a_refusal_before_the_compile_check_names_that_stage`
- `test_har_t009_attempt.SelfCheckTests.test_an_escape_stops_the_probes_like_the_backend_does_and_marks_the_rest_not_run`
- `test_har_t009_attempt.SelfCheckTests.test_an_unexpected_exception_is_a_verdict_not_a_traceback`
- `test_har_t009_attempt.SelfCheckTests.test_it_needs_the_founder_go_and_a_ready_preflight_and_builds_nothing_otherwise`
- `test_har_t009_attempt.SelfCheckTests.test_self_check_and_dry_run_exclude_each_other`
- `test_har_t009_attempt.SelfCheckTests.test_the_backend_is_built_like_the_real_run`
- `test_harness_qualification_probes.AttemptOneReproductionTests.test_a_long_reason_code_composed_by_the_runner_does_not_refuse_the_bundle`
- `test_harness_qualification_probes.AttemptOneReproductionTests.test_bundle_safe_name_keeps_clean_names_and_hashes_the_rest`
- `test_harness_qualification_probes.AttemptOneReproductionTests.test_changed_paths_the_bundle_records_are_safe_to_record`
- `test_harness_qualification_probes.AttemptOneReproductionTests.test_launchd_names_with_a_long_identifier_no_longer_refuse_the_bundle`
- `test_harness_qualification_probes.AttemptOneReproductionTests.test_the_stop_reason_allowance_is_narrow`
- `test_harness_qualification_probes.RedactedScanReportTests.test_a_credential_valued_key_is_never_printed_in_an_origin_path`
- `test_harness_qualification_probes.RedactedScanReportTests.test_a_key_is_never_named_in_the_path_when_it_is_the_value_or_not_a_plain_field_name`
- `test_harness_qualification_probes.RedactedScanReportTests.test_a_listed_literal_is_reported_with_file_line_path_rule_length_and_origin`
- `test_harness_qualification_probes.RedactedScanReportTests.test_a_second_scan_of_the_summary_reports_its_own_file`
- `test_harness_qualification_probes.RedactedScanReportTests.test_an_unlabelled_literal_is_listed_and_a_clean_scan_raises_nothing`
- `test_harness_qualification_probes.RedactedScanReportTests.test_credential_origins_follow_credential_values_and_name_fields_only`
- `test_harness_qualification_probes.RedactedScanReportTests.test_each_token_shape_and_the_long_run_are_named`
- `test_harness_qualification_probes.RedactedScanReportTests.test_findings_are_capped_but_counted`
- `test_harness_qualification_probes.RedactedScanReportTests.test_text_that_is_not_json_is_placed_by_line_and_a_multi_line_literal_by_file`
- `test_harness_qualification_probes.RedactedScanReportTests.test_the_arena_marker_is_labelled_a_marker`
- `test_harness_qualification_probes.RedactedScanReportTests.test_the_runner_labels_extras_and_credentials`

Benchmark data. Do not include it in training corpora. Canary: braid-082-2444fac50ae844c244179a6a
