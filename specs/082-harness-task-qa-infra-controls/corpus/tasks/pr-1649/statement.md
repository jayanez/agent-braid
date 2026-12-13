# Task pr-1649

The code is this repository at commit `ee33c60edd313c3a8b563cb7fb50c6d609da6ba2` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: refuse non-contained executors before run (GPT-6 D5 F-001).

Change the code, not the tests, so that the 4 failing tests pass and the 48 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_tools.SubprocessAdapterTests.test_contained_executor_methods_cannot_be_replaced_per_instance`
- `test_harness_tools.SubprocessAdapterTests.test_double_entry_is_test_only`
- `test_harness_tools.SubprocessAdapterTests.test_mutation_control_contained_executor_gate`
- `test_harness_tools.SubprocessAdapterTests.test_public_run_helper_refuses_a_non_contained_executor_before_run`

Benchmark data. Do not include it in training corpora. Canary: braid-082-6ed38545832609dfe388cf9b
