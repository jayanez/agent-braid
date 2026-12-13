# Task pr-1077

The code is this repository at commit `3365712bcf1eab4cd8656aecd24c647c0d9a6900` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: T009 widen the closed read-only list for the auth stage.

Change the code, not the tests, so that the 1 failing tests pass and the 49 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_containment_macos.PolicyTests.test_claude_profiles_carry_the_closed_system_information_list_and_nothing_wider`

Benchmark data. Do not include it in training corpora. Canary: braid-082-a22d0fb1507f27d84336a528
