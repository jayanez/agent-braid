# Task pr-1069

The code is this repository at commit `62fb958f1595fd42f3d4a679d672189ea049b1b3` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: T009 process accounting robust to unreadable same-uid processes.

Required interface details:

- A failed or foreign process-table read is a `LabError` with code `process-accounting-failed`.
- A run's evidence record carries the integer counts `unrelatedProcesses` and `unreadableProcesses`; `scripts/har_t009_attempt.py` copies them into `probeRuns` and `refusal_evidence` entries only when they are integers.

Change the code, not the tests, so that the 20 failing tests pass and the 101 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_har_t009_attempt.SelfCheckTests.test_the_noise_level_of_a_run_is_printed_as_integers_only`
- `test_harness_containment_macos.LiveOutputTests.test_a_non_callable_hook_is_an_invalid_launch`
- `test_harness_containment_macos.ProcessAccountingTests.test_a_live_unreadable_process_fails_closed_with_errno_and_flavor`
- `test_harness_containment_macos.ProcessAccountingTests.test_a_task_read_of_a_process_that_is_gone_is_none`
- `test_harness_containment_macos.ProcessAccountingTests.test_an_exited_unreaped_process_has_no_task_and_counts_as_gone`
- `test_harness_containment_macos.ProcessAccountingTests.test_kinfo_fails_closed_on_any_other_error_or_a_foreign_record`
- `test_harness_containment_macos.ProcessAccountingTests.test_kinfo_of_a_process_that_is_gone_is_none`
- `test_harness_containment_macos.ProcessAccountingTests.test_kinfo_reads_start_parent_group_and_state_without_task_access`
- `test_harness_containment_macos.ProcessAccountingTests.test_resident_bytes_sums_readable_tasks_and_fails_closed_on_an_unreadable_member`
- `test_harness_containment_macos.ProcessAccountingTests.test_unreadable_tasks_are_counted_for_the_evidence_and_never_raise`
- `test_harness_containment_macos.RefusalTests.test_concurrent_run_on_the_account_refuses`
- `test_harness_containment_macos.RefusalTests.test_env_deny_variable_in_parent`
- `test_harness_containment_macos.RefusalTests.test_not_the_dedicated_user`
- `test_harness_containment_macos.RefusalTests.test_os_build_outside_window`
- `test_harness_containment_macos.RefusalTests.test_run_launch_probe_has_its_own_lock_and_validates_input`
- `test_harness_containment_macos.RefusalTests.test_run_launch_probe_refuses_and_records_under_its_own_entry`
- `test_harness_containment_macos.SupervisedRunTests.test_a_process_that_vanished_before_it_was_classified_is_unrelated`
- `test_harness_containment_macos.SupervisedRunTests.test_lineage_follows_grandchildren_whatever_the_listing_order`
- `test_harness_containment_macos.SupervisedRunTests.test_lineage_keeps_a_reparented_member_of_the_childs_group_and_the_root`
- `test_harness_containment_macos.SupervisedRunTests.test_sweep_never_runs_as_another_user`

Benchmark data. Do not include it in training corpora. Canary: braid-082-cbdafcfb6b73f22e0531452b
