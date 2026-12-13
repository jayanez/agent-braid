# Task pr-1428

The code is this repository at commit `252d89795d4ae67ba4028126aac121b911e7ed37` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: raise the T008 unit cap to 6 (founder T008-10).

Change the code, not the tests, so that the 10 failing tests pass and the 18 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_har_t008_unit.CohortLedgerTests.test_a_completed_unit_counts_once`
- `test_har_t008_unit.CohortLedgerTests.test_a_pre_launch_refusal_leaves_the_ledger_unchanged`
- `test_har_t008_unit.CohortLedgerTests.test_an_error_after_the_launch_point_counts_the_unit`
- `test_har_t008_unit.CohortLedgerTests.test_the_cap_holds_across_labels`
- `test_har_t008_unit.DriverTests.test_the_cohort_is_capped_below_the_d2_maximum`
- `test_har_t008_unit.DriverTests.test_the_pinned_founder_record_parses_to_claude_authorized_and_codex_refused`
- `test_har_t008_unit.DryRunTests.test_an_exhausted_cohort_refuses_before_any_prompt`
- `test_har_t008_unit.DryRunTests.test_spent_units_are_carried_over_and_exhaust_the_cohort`
- `test_har_t008_unit.DryRunTests.test_the_issued_environment_is_ready`
- `test_har_t008_unit.RecordTests.test_the_driver_names_the_2026_11_17_records`

Benchmark data. Do not include it in training corpora. Canary: braid-082-b315041619b453262757a0d5
