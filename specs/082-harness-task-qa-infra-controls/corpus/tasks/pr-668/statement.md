# Task pr-668

The code is this repository at commit `041ea462f14922ba34423540a4f52342e6d07d8c` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviours:

- tolerate host-owned .in_use process markers in package verification
- make host marker handling race-safe and strict outside verification
- Decide from a single lstat per entry and skip markers the host removes while the package is walked, so plugin doctor no longer falsely refuses when a plugin process exits mid-verification
- Accept only ASCII PID names (1-10 digits)
- Tolerate markers only in verify_package

Required interface details:

- `agent_braid.plugin_package.inventory(root, *, allow_host_markers=False)`: with `allow_host_markers=True` it leaves host `.in_use` process markers out of the inventory; by default they are listed like any other file.

Change the code, not the tests, so that the 5 failing tests pass and the 7 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_plugin_package.PluginPackageTests.test_build_inventory_does_not_hide_marker_shaped_files`
- `test_plugin_package.PluginPackageTests.test_host_in_use_markers_are_tolerated`
- `test_plugin_package.PluginPackageTests.test_marker_directory_must_be_a_real_root_directory`
- `test_plugin_package.PluginPackageTests.test_marker_removed_by_host_during_the_walk_is_skipped`
- `test_plugin_package.PluginPackageTests.test_unsupported_host_marker_entries_are_refused`

Benchmark data. Do not include it in training corpora. Canary: braid-082-db17987468ff4d701cd3e70d
