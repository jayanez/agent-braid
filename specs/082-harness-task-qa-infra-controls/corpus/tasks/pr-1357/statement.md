# Task pr-1357

The code is this repository at commit `ec51a51032bd8dc5b15c95f1e86bd55cec802049` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: copy held-out candidate arms outside the base build directory.

Change the code, not the tests, so that the 1 failing tests pass and the 23 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_spec072_heldout.CandidatePathTests.test_a_candidate_arm_does_not_copy_onto_the_base_build_directory`

Benchmark data. Do not include it in training corpora. Canary: braid-082-57d131e80e6c1aeb4c8038e1
