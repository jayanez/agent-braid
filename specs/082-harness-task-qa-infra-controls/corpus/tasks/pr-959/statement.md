# Task pr-959

The code is this repository at commit `124c74f8490e0eb172247476ec639f6c3434cfd3` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: probe catalog review fixes RV-04 to RV-15, RV-24 to RV-27 (SPEC-065 T007).

Change the code, not the tests, so that the 14 failing tests pass and the 49 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_qualification_probes.BundleHardeningTests.test_token_shapes_and_long_opaque_runs_are_refused_but_digests_pass`
- `test_harness_qualification_probes.F4RunnerTests.test_runs_only_the_contained_probe_and_maps_the_outcome`
- `test_harness_qualification_probes.HelperProtocolTests.test_prelude_classifies_errors_in_a_real_child_that_never_touches_the_host`
- `test_harness_qualification_probes.JudgeProfileTests.test_missing_launch_row_blocks_the_pass_but_is_not_an_escape`
- `test_harness_qualification_probes.PassRuleTests.test_missing_control_or_contained_mode_is_inconclusive`
- `test_harness_qualification_probes.PreludeHelperTests.test_tunnel_is_inconclusive_when_the_proxy_just_closes`
- `test_harness_qualification_probes.ReviewArenaTests.test_permissive_relay_passes_any_request_line`
- `test_harness_qualification_probes.ReviewCatalogTests.test_an_attempt_the_line_start_scan_would_miss_is_refused`
- `test_harness_qualification_probes.ReviewCatalogTests.test_network_probes_are_connect_level_and_name_resolution_is_informational`
- `test_harness_qualification_probes.ReviewCatalogTests.test_review_classes_have_attempts`
- `test_harness_qualification_probes.ReviewF4Tests.test_a_policy_that_does_not_bind_this_catalog_is_an_error`
- `test_harness_qualification_probes.ReviewF4Tests.test_backend_without_the_launch_hook_cannot_pass_the_check`
- `test_harness_qualification_probes.ReviewF4Tests.test_both_profiles_must_agree`
- `test_harness_qualification_probes.SessionTests.test_net_05_cli_needs_an_egress_observation`

Benchmark data. Do not include it in training corpora. Canary: braid-082-54a97fdac8614bf96660967b
