# Task pr-1428

The code is this repository at commit `252d89795d4ae67ba4028126aac121b911e7ed37` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: raise the T008 unit cap to 6 (founder T008-10).

Change the code, not the tests, so that the 1 failing tests pass and the 18 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_har_t008_unit.DriverTests.test_the_cohort_is_capped_below_the_d2_maximum`

Benchmark data. Do not include it in training corpora. Canary: braid-082-b315041619b453262757a0d5
