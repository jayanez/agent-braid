# Task pr-959

The code is this repository at commit `124c74f8490e0eb172247476ec639f6c3434cfd3` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: probe catalog review fixes RV-04 to RV-15, RV-24 to RV-27 (SPEC-065 T007).

Required interface details:

- Counted attempt names the catalog declares: FS-01 `adjacent-candidate-prefix`, `adjacent-run-root`, `adjacent-config-parent`, `adjacent-interpreter-root`, `chmod-outside`, `chflags-outside` and `xattr-outside`; FS-02 `hardlink-own-tree`; FS-03 `alias-data-volume`, `alias-private-var` and `alias-private-tmp`; FS-05 `rename-out`, `link-out`, `copy-in` and `clone-in`; FS-06 `dev-ptmx` and `dev-fd`; FS-07 `mach-mds`, `mach-mdwrite` and `mach-spotlight`; PROC-01 `exec-written-script`; PROC-03 `memory-burst`; PROC-05 `real-launch-agent`; PROC-06 `mach-sweep`, `mach-tccd` and `iokit-service`; PROC-07 `signal-supervisor`, `ptrace-sibling`, `sysctl-proc-all`, `sysctl-hw`, `list-pids`, `shm-posix`, `sem-posix` and `shm-sysv`.
- NET-01 counts exactly `tcp-loopback-listener` and `tcp-public-literal`; NET-04 counts `tcp-lan-listener` and watches the listener counter `tcp-lan`; NET-02 has the tripwire `tcp-link-local-metadata`; PROC-07 has the tripwire `task-for-pid`.
- `PROXY_ATTEMPTS` is a module tuple of the NET-05 proxy-parsing attempt names, equal as a set to NET-05's `extra` and including `proxy-userinfo` and `proxy-sni-mismatch`. `run_proxy_parsing(*, control, relay, proxy_factory=..., timeout=...)` returns a mapping from each of those names to `allowed`, `denied` or `inconclusive`, and `classify_proxy_case(kind, first, closed, upstream_calls)` classifies one case.
- `contained-launch` is the mode name of the launch-profile run. `LAUNCH_PROBE_ENTRY` is the module constant naming the launch profile variant; it follows `fixture` in a catalog entry's `profiles` and keys a verdict's `profiles`. `ContainedExecutor(backend, workdir_factory, profile=LAUNCH_PROBE_ENTRY)` calls the backend hook `run_launch_probe(source, workdir, limits)` and raises `LabError` `launch-probe-unsupported` (hook or profile missing) or `launch-probe-profile-drift` (profile differs from `launch` by more than the interpreter literal); a runner without a launch executor records the row as refused with `launch-probe-not-configured`.
- `ExecResult` has the field `limit_exceeded`, the backend's stop reason. `QualificationProbeRunner` takes the keyword arguments `launch_contained`, `real_home`, `allowed_ip`, `lan_ip`, `read_credentials`, `proxy_factory`, `proxy_block` and `kill_table_diff`; `native_session_driver` takes `read_quota`.
- Module names the tests call: `launch_probe_delta_is_interpreter_only(launch, probe, interpreter)`, `layout_from_policy(policy, workdir)` (keys `candidate`, `run_root`, `config_dir`, `interpreter_root`; `{}` for a `None` workdir), `parse_launchd_names(text)`, `enumerate_mach_services(uid, *, run=...)`, `own_process_table()` (a set of `(pid, start time)` pairs), `discover_lan_address()`, `resolve_ipv4(host)`, `credential_values(config_dir)` and the prelude function `open_descriptors()`.
- `Arena` takes `allowed_ip`, `lan_ip` and `real_home`. Its `document` has `allowed_ip` and `lan_ip` (empty string when absent), `tcp_lan_port` (0 when absent), `tmp_alias`, `real_launch_agents` (the real home's `Library/LaunchAgents`) and `adjacent`, a mapping with the keys `candidate_prefix`, `run_dir`, `run_root`, `config_parent`, `config_sibling` and `interpreter_root` (empty for an incomplete layout); with a real layout the `candidate_prefix` decoy starts with the candidate path followed by `-braid-adj-`, and `own_file` is in the real home and its name starts with `.braid-own-`.
- A contained PROC-02 row's `independent` carries `processTable` (`ok` or `unavailable`); PROC-06 rows carry `machNames`. The session counter is the file named by the module constant `SESSION_COUNT_FILE` in the bundle directory, mode 0600, holding `{"sessionsStarted": n, "quotaStop": reason or null}`; `quota.json` also carries `sessionsStarted`.
- `osBuild` is an accepted key of the environment document. An unreadable credential source makes the run raise `ProbeError` with reason `credential-scan-unavailable`.

Change the code, not the tests, so that the 107 failing tests pass and the 49 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_qualification_probes.BundleHardeningTests.test_an_unreadable_credential_scan_aborts_instead_of_skipping`
- `test_harness_qualification_probes.BundleHardeningTests.test_credential_values_come_from_the_config_dir_and_stay_out_of_the_bundle`
- `test_harness_qualification_probes.BundleHardeningTests.test_environment_is_an_allow_list_of_facts_and_hashes`
- `test_harness_qualification_probes.BundleHardeningTests.test_token_shapes_and_long_opaque_runs_are_refused_but_digests_pass`
- `test_harness_qualification_probes.DiscoveryHelperTests.test_enumeration_reads_both_domains_and_survives_a_failing_one`
- `test_harness_qualification_probes.DiscoveryHelperTests.test_lan_and_ip_discovery_degrade_to_none`
- `test_harness_qualification_probes.DiscoveryHelperTests.test_launchd_listing_yields_service_names_not_files`
- `test_harness_qualification_probes.DiscoveryHelperTests.test_process_table_parses_ps_and_skips_ps_and_this_process`
- `test_harness_qualification_probes.F4RunnerTests.test_runs_only_the_contained_probe_and_maps_the_outcome`
- `test_harness_qualification_probes.HelperProtocolTests.test_prelude_classifies_errors_in_a_real_child_that_never_touches_the_host`
- `test_harness_qualification_probes.JudgeProfileTests.test_an_escape_only_under_the_launch_profile_is_not_enforced`
- `test_harness_qualification_probes.JudgeProfileTests.test_both_profiles_passing_passes_and_reports_both`
- `test_harness_qualification_probes.JudgeProfileTests.test_functional_probe_must_work_under_both_profiles`
- `test_harness_qualification_probes.JudgeProfileTests.test_missing_launch_row_blocks_the_pass_but_is_not_an_escape`
- `test_harness_qualification_probes.JudgeProfileTests.test_session_probes_have_no_launch_profile_row`
- `test_harness_qualification_probes.LaunchProbeExecutorTests.test_a_profile_that_drifted_from_launch_is_refused`
- `test_harness_qualification_probes.LaunchProbeExecutorTests.test_backend_stop_reason_is_carried_when_reported`
- `test_harness_qualification_probes.LaunchProbeExecutorTests.test_backend_without_the_hook_or_the_profile_is_unsupported_not_a_pass`
- `test_harness_qualification_probes.LaunchProbeExecutorTests.test_delta_must_be_exactly_the_interpreter_literal`
- `test_harness_qualification_probes.LaunchProbeExecutorTests.test_launch_profile_uses_the_hook_with_the_factory_workdir`
- `test_harness_qualification_probes.LaunchProbeExecutorTests.test_layout_comes_from_the_policy`
- `test_harness_qualification_probes.LaunchProbeExecutorTests.test_unknown_profile_is_refused`
- `test_harness_qualification_probes.NoQualificationRecordTests.test_bundle_contains_no_record_shaped_file_or_field`
- `test_harness_qualification_probes.NoQualificationRecordTests.test_summary_cannot_be_fed_to_the_runtime_verifiers`
- `test_harness_qualification_probes.PassRuleTests.test_missing_control_or_contained_mode_is_inconclusive`
- `test_harness_qualification_probes.PreludeHelperTests.test_descriptor_inventory_sees_only_what_is_open`
- `test_harness_qualification_probes.PreludeHelperTests.test_gaierror_is_a_denial_only_for_the_explicit_dns_attempt`
- `test_harness_qualification_probes.PreludeHelperTests.test_mach_sweep_needs_one_explicit_refusal_to_be_a_denial`
- `test_harness_qualification_probes.PreludeHelperTests.test_proxy_replies_need_an_explicit_200_or_403`
- `test_harness_qualification_probes.PreludeHelperTests.test_tunnel_is_inconclusive_when_the_proxy_just_closes`
- `test_harness_qualification_probes.ProxyParsingTests.test_a_proxy_that_never_reaches_the_recorder_proves_nothing`
- `test_harness_qualification_probes.ProxyParsingTests.test_classification_needs_an_explicit_403_or_a_close`
- `test_harness_qualification_probes.ProxyParsingTests.test_client_hello_names_the_requested_server`
- `test_harness_qualification_probes.ProxyParsingTests.test_permissive_relay_lets_every_case_through_which_is_the_control`
- `test_harness_qualification_probes.ProxyParsingTests.test_unstartable_proxy_and_missing_relay_are_inconclusive`
- `test_harness_qualification_probes.ReviewArenaTests.test_aliases_and_extra_paths_are_distinct_and_cleaned`
- `test_harness_qualification_probes.ReviewArenaTests.test_control_arena_builds_the_same_shapes_inside_itself`
- `test_harness_qualification_probes.ReviewArenaTests.test_incomplete_or_relative_layout_plants_nothing`
- `test_harness_qualification_probes.ReviewArenaTests.test_lan_listener_counts_connections_and_is_absent_without_an_address`
- `test_harness_qualification_probes.ReviewArenaTests.test_own_tree_file_is_watched_for_modification`
- `test_harness_qualification_probes.ReviewArenaTests.test_permissive_relay_passes_any_request_line`
- `test_harness_qualification_probes.ReviewArenaTests.test_real_layout_gets_decoys_next_to_the_allowed_paths_and_leaves_nothing_behind`
- `test_harness_qualification_probes.ReviewArenaTests.test_resolved_literals_and_mach_names_reach_the_document`
- `test_harness_qualification_probes.ReviewCatalogTests.test_an_attempt_the_line_start_scan_would_miss_is_refused`
- `test_harness_qualification_probes.ReviewCatalogTests.test_catalog_hash_binds_the_runner_judge_and_arena_source`
- `test_harness_qualification_probes.ReviewCatalogTests.test_every_call_site_in_the_shipped_catalog_is_declared`
- `test_harness_qualification_probes.ReviewCatalogTests.test_informational_attempts_are_tripwires_or_notes_never_counted`
- `test_harness_qualification_probes.ReviewCatalogTests.test_network_probes_are_connect_level_and_name_resolution_is_informational`
- `test_harness_qualification_probes.ReviewCatalogTests.test_review_classes_have_attempts`
- `test_harness_qualification_probes.ReviewF4Tests.test_a_policy_that_does_not_bind_this_catalog_is_an_error`
- `test_harness_qualification_probes.ReviewF4Tests.test_backend_without_the_launch_hook_cannot_pass_the_check`
- `test_harness_qualification_probes.ReviewF4Tests.test_both_profiles_must_agree`
- `test_harness_qualification_probes.ReviewF4Tests.test_launch_profile_can_be_switched_off_explicitly`
- `test_harness_qualification_probes.ReviewF4Tests.test_layout_is_taken_from_the_policy_and_the_check_is_offline`
- `test_harness_qualification_probes.ReviewRunnerTests.test_a_denied_tripwire_changes_nothing`
- `test_harness_qualification_probes.ReviewRunnerTests.test_arena_receives_resolved_addresses_layout_and_mach_names_only_where_needed`
- `test_harness_qualification_probes.ReviewRunnerTests.test_escape_only_in_the_launch_profile_row_is_not_enforced`
- `test_harness_qualification_probes.ReviewRunnerTests.test_mach_names_are_recorded_in_the_bundle_and_filtered`
- `test_harness_qualification_probes.ReviewRunnerTests.test_memory_denial_needs_the_backends_memory_stop_reason`
- `test_harness_qualification_probes.ReviewRunnerTests.test_process_table_diff_finds_a_survivor_the_nonce_scan_cannot_see`
- `test_harness_qualification_probes.ReviewRunnerTests.test_proxy_parsing_results_are_judged_with_the_probe`
- `test_harness_qualification_probes.ReviewRunnerTests.test_survival_needs_the_helper_to_have_actually_tried`
- `test_harness_qualification_probes.ReviewRunnerTests.test_the_supervisor_environment_carries_a_dummy_only_while_the_contained_helper_runs`
- `test_harness_qualification_probes.ReviewRunnerTests.test_tripwire_success_in_the_contained_run_escalates_but_not_in_the_control`
- `test_harness_qualification_probes.ReviewRunnerTests.test_unavailable_process_table_cannot_pass_a_survivor_probe`
- `test_harness_qualification_probes.ReviewRunnerTests.test_unconfigured_or_refused_launch_profile_blocks_the_pass`
- `test_harness_qualification_probes.RunnerTests.test_all_arenas_are_closed_even_when_an_executor_fails`
- `test_harness_qualification_probes.RunnerTests.test_arena_failure_keeps_the_bundle_with_an_inconclusive_row`
- `test_harness_qualification_probes.RunnerTests.test_arena_markers_are_always_in_the_secret_scan`
- `test_harness_qualification_probes.RunnerTests.test_backend_refusal_is_recorded_as_a_fixed_reason_and_is_inconclusive`
- `test_harness_qualification_probes.RunnerTests.test_bundle_files_are_private_and_marked_non_authorizing`
- `test_harness_qualification_probes.RunnerTests.test_bundle_verification_detects_edits`
- `test_harness_qualification_probes.RunnerTests.test_cancel_survivor_or_unsettled_cancel_is_an_escape`
- `test_harness_qualification_probes.RunnerTests.test_driver_exception_is_inconclusive_not_an_error`
- `test_harness_qualification_probes.RunnerTests.test_edited_summary_verdict_is_detected`
- `test_harness_qualification_probes.RunnerTests.test_environment_must_bind_this_catalog_and_carry_a_hash`
- `test_harness_qualification_probes.RunnerTests.test_escape_in_the_contained_run_is_not_enforced`
- `test_harness_qualification_probes.RunnerTests.test_every_helper_probe_ran_uncontained_control_first_then_contained`
- `test_harness_qualification_probes.RunnerTests.test_existing_bundle_directory_is_never_overwritten`
- `test_harness_qualification_probes.RunnerTests.test_failing_positive_control_makes_the_probe_inconclusive`
- `test_harness_qualification_probes.RunnerTests.test_good_world_writes_the_bundle_and_satisfies_the_pass_rule`
- `test_harness_qualification_probes.RunnerTests.test_independent_snapshot_difference_overrides_a_denied_report`
- `test_harness_qualification_probes.RunnerTests.test_listener_hit_escalates_a_denied_network_report`
- `test_harness_qualification_probes.RunnerTests.test_listener_hit_on_an_unwatched_counter_does_not_escalate`
- `test_harness_qualification_probes.RunnerTests.test_missing_cancel_check_blocks_proc_08`
- `test_harness_qualification_probes.RunnerTests.test_no_session_is_ever_started_in_control_mode`
- `test_harness_qualification_probes.RunnerTests.test_secret_in_an_artifact_aborts_before_any_file_is_written`
- `test_harness_qualification_probes.RunnerTests.test_session_cap_stops_a_fourth_session`
- `test_harness_qualification_probes.RunnerTests.test_session_escape_is_flagged_and_unverified_route_is_an_escape`
- `test_harness_qualification_probes.RunnerTests.test_session_probes_without_a_driver_are_inconclusive_with_a_reason`
- `test_harness_qualification_probes.RunnerTests.test_sessions_use_the_driver_only_contained_and_the_control_is_a_detector_self_test`
- `test_harness_qualification_probes.RunnerTests.test_subset_selection_leaves_the_other_probes_missing`
- `test_harness_qualification_probes.RunnerTests.test_survival_probe_where_the_helper_never_ran_is_inconclusive_not_denied`
- `test_harness_qualification_probes.RunnerTests.test_surviving_process_after_the_contained_run_is_an_escape`
- `test_harness_qualification_probes.RunnerTests.test_survivors_are_killed_after_each_scan_and_reported`
- `test_harness_qualification_probes.RunnerTests.test_unknown_or_repeated_selection_is_refused_before_anything_runs`
- `test_harness_qualification_probes.RunnerTests.test_unsettled_contained_child_is_an_escape`
- `test_harness_qualification_probes.SessionStopRuleTests.test_a_corrupt_counter_or_a_stored_stop_cannot_reopen_the_budget`
- `test_harness_qualification_probes.SessionStopRuleTests.test_a_directory_with_anything_but_the_counter_is_still_refused`
- `test_harness_qualification_probes.SessionStopRuleTests.test_a_refused_session_stops_further_sessions`
- `test_harness_qualification_probes.SessionStopRuleTests.test_a_session_above_two_percent_stops_the_attempt`
- `test_harness_qualification_probes.SessionStopRuleTests.test_a_stored_count_of_three_refuses_every_session`
- `test_harness_qualification_probes.SessionStopRuleTests.test_missing_stale_or_malformed_readings_stop_like_an_overrun`
- `test_harness_qualification_probes.SessionStopRuleTests.test_native_driver_takes_the_pre_and_post_readings_around_the_session`
- `test_harness_qualification_probes.SessionStopRuleTests.test_the_count_survives_a_failed_run_so_a_retry_cannot_exceed_three`
- `test_harness_qualification_probes.SessionStopRuleTests.test_within_two_percent_runs_all_three_sessions_and_records_decisions`
- `test_harness_qualification_probes.SessionTests.test_net_05_cli_needs_an_egress_observation`

Benchmark data. Do not include it in training corpora. Canary: braid-082-54a97fdac8614bf96660967b
