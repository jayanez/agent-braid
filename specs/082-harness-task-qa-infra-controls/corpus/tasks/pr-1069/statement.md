# Task pr-1069

The code is this repository at commit `62fb958f1595fd42f3d4a679d672189ea049b1b3` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: T009 process accounting robust to unreadable same-uid processes.

Change the code, not the tests, so that the 1 failing tests pass and the 101 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_har_t009_attempt.SelfCheckTests.test_the_noise_level_of_a_run_is_printed_as_integers_only`

Benchmark data. Do not include it in training corpora. Canary: braid-082-cbdafcfb6b73f22e0531452b
