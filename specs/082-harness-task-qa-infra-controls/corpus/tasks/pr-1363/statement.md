# Task pr-1363

The code is this repository at commit `47df4d8bdec6fb74a1d43e7e9c75c90c1e431ef6` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: accept resolved Haiku id for the haiku alias in T008 units.

Change the code, not the tests, so that the 16 failing tests pass and the 78 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_host_claude.ClaudeHostTests.test_a_non_alias_model_keeps_exact_equality`
- `test_harness_host_claude.ClaudeHostTests.test_complete_stream_normalizes_to_a_hash_bound_completed_observation`
- `test_harness_host_claude.ClaudeHostTests.test_event_flood_and_oversize_fields_are_counted_not_trusted`
- `test_harness_host_claude.ClaudeHostTests.test_family_alias_accepts_only_its_resolved_id`
- `test_harness_host_claude.ClaudeHostTests.test_init_model_is_validated_redacted_and_pinned`
- `test_harness_host_claude.ClaudeHostTests.test_native_wall_bound_is_wider_but_shared_and_double_bounds_are_unchanged`
- `test_harness_host_claude.ClaudeHostTests.test_qualified_native_path_is_labelled_host_and_still_checks_the_stream`
- `test_harness_host_claude.ClaudeHostTests.test_real_captured_stream_completes`
- `test_harness_host_claude.ClaudeHostTests.test_unverified_or_paid_route_is_refused_not_completed`
- `test_harness_host_claude.ClaudeHostTests.test_versions_with_leading_zeros_are_refused`
- `test_harness_transport_claude.NativeTransportTests.test_complete_run_through_the_launcher_is_native_host_evidence_without_authority`
- `test_harness_transport_claude.NativeTransportTests.test_path_shadowing_cannot_replace_the_pinned_executable`
- `test_harness_transport_claude.NativeTransportTests.test_second_attempt_after_success_is_refused_too`
- `test_harness_transport_claude.NativeTransportTests.test_session_wall_bound_is_native_only_and_reaches_the_launcher`
- `test_harness_transport_claude.NativeTransportTests.test_subscription_key_sources_proceed`
- `test_harness_transport_claude.NativeTransportTests.test_the_real_macos_launch_signature_is_accepted_and_a_streamed_bad_init_stops_the_group`

Benchmark data. Do not include it in training corpora. Canary: braid-082-179742edaee0a3d127d7150b
