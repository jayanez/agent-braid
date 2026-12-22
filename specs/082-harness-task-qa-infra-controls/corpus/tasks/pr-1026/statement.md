# Task pr-1026

The code is this repository at commit `aa40543e9721cb123b293bfc5c203a52d46e719d` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviours:

- viewer server follow-ups from VIS.1a review (SPEC-061 T047 part A)
- tidy comments and exports after review (SPEC-061 T047 part A)

Required interface details:

- `HookIngest` takes the keyword `max_strands`: the most strands it tracks at once.

Change the code, not the tests, so that the 8 failing tests pass and the 98 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_view_cli.ServeRefusalTests.test_a_listed_name_that_is_a_directory_or_link_is_not_loaded`
- `test_view_cli.ServeRefusalTests.test_only_the_listed_bundle_files_are_loaded`
- `test_view_cli.ServeRefusalTests.test_the_list_names_exactly_the_files_of_the_source_bundle`
- `test_view_cli.ServeTests.test_serves_the_bundle_replay_and_hooks_on_loopback`
- `test_view_hooks.MappingTests.test_activity_after_the_session_ended_leaves_a_gap_naming_the_session`
- `test_view_hooks.MappingTests.test_an_event_for_a_closed_strand_is_not_shown_as_activity_and_leaves_one_gap`
- `test_view_hooks.MappingTests.test_loading_the_hook_ingest_does_not_load_the_network_modules`
- `test_view_hooks.MappingTests.test_strand_tracking_is_bounded_and_the_overflow_is_announced_once`

Benchmark data. Do not include it in training corpora. Canary: braid-082-3055327a1192f18486ed75ba
