# Task pr-1380

The code is this repository at commit `c0acf9a827c5b1652cf0458fddfba7d60fe91d73` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: count a T008 unit only once the host may launch.

Change the code, not the tests, so that the 4 failing tests pass and the 48 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_har_t008_unit.CohortLedgerTests.test_a_completed_unit_counts_once`
- `test_har_t008_unit.CohortLedgerTests.test_a_pre_launch_refusal_leaves_the_ledger_unchanged`
- `test_har_t008_unit.CohortLedgerTests.test_an_error_after_the_launch_point_counts_the_unit`
- `test_har_t008_unit.CohortLedgerTests.test_the_cap_holds_across_labels`

Benchmark data. Do not include it in training corpora. Canary: braid-082-34ba7ca5cce5c42390bbc6bd
