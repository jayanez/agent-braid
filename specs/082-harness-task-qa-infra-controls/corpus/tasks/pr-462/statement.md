# Task pr-462

The code is this repository at commit `c87abf2be8e0d402cfd817066d7cdc57741cc13d` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviours:

- align registered source schedule and preserve capture evidence
- align registered source schedule and retain obtained evidence

Change the code, not the tests, so that the 7 failing tests pass and the 11 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_m4_real_workload_trials.RealWorkloadTrialTests.test_all_twenty_slots_remain_when_dispatch_budget_expires`
- `test_m4_real_workload_trials.RealWorkloadTrialTests.test_complete_synthetic_rows_keep_six_measured_ratios_and_all_warmups`
- `test_m4_real_workload_trials.RealWorkloadTrialTests.test_exact_gate_runs_before_any_callback_or_fixture_preparation`
- `test_m4_real_workload_trials.RealWorkloadTrialTests.test_protocol_schedule_is_frozen_and_contains_twenty_unique_slots`
- `test_m4_real_workload_trials.RealWorkloadTrialTests.test_same_slot_recovery_requires_consumed_bound_resume_grant_and_never_becomes_valid`
- `test_m4_real_workload_trials.RealWorkloadTrialTests.test_trial_engine_accepts_preparation_descriptors_before_factory`
- `test_m4_real_workload_trials.RealWorkloadTrialTests.test_unknown_treatment_failure_stops_dispatch_and_preserves_remaining_slots`

Benchmark data. Do not include it in training corpora. Canary: braid-082-64f1015ffbd0ccd1dcdc4ddd
