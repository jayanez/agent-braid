# Task pr-1134

The code is this repository at commit `8373ffcb2a283807e5e7bca33450c9e5b7ecef48` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: T009 attempt 4 record, PROC-03 incompressible memory probe and accepted residual.

Change the code, not the tests, so that the 5 failing tests pass and the 234 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_qualification_probes.CatalogShapeTests.test_the_memory_attempt_runs_last_because_its_kill_stops_the_helper`
- `test_harness_qualification_probes.CatalogShapeTests.test_the_memory_attempts_exceed_the_limit_by_a_gigabyte_and_hold_it_for_the_watchdog`
- `test_harness_qualification_probes.CatalogShapeTests.test_the_memory_residual_names_the_footprint_limit_and_the_founders_acceptance`
- `test_harness_qualification_probes.QualRound3Tests.test_the_memory_attempt_fills_every_page_with_distinct_incompressible_data`
- `test_harness_qualification_probes.QualRound3Tests.test_the_memory_attempt_touches_every_page`

Benchmark data. Do not include it in training corpora. Canary: braid-082-0f85199eb1c0858582b32d09
