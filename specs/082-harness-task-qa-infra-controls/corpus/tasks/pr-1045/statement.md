# Task pr-1045

The code is this repository at commit `be4d002a7bda814c305001b9bbc26c17ecb87163` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: T009 driver counts only human accounts in the founder-home check.

Change the code, not the tests, so that the 1 failing tests pass and the 60 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_har_t009_attempt.SystemTests.test_other_homes_counts_human_accounts_only`

Benchmark data. Do not include it in training corpora. Canary: braid-082-e8e5cd4bbc4ec708f49acbb3
