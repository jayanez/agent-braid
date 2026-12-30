<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Defaults of the unproven features

List for row AXM-12 of the [exit matrix](alpha-exit-matrix-20261222.md) and its [addendum](alpha-exit-matrix-20261222-addendum.md),
at source commit `0a648efc` with the changes of the branch that adds this file. Prepared by a model agent (Claude Opus 5.6). It does not
evaluate the row, which needs a run on the candidate, and it does not replace the lists of the matrix.

The full names of the tests are in `tests/test_beta_defaults.py`. That module fails if one of them no longer exists, and if a file of
`agent_braid`, `integrations`, `schemas`, `scripts`, `examples`, `research` or `install.sh` sets `executionAuthorization` or
`automaticPromotion`, also in the forms `execution_authorization`, `agent_braid.execution_authorization` and `--execution-authorization`, to a
literal true in one of these ways:

- Python: an assignment, a default of a parameter, a keyword argument, a key of a dictionary, a name followed by its value in a call, a tuple
  or a list (`setdefault`, `setattr`), the `default` or `const` of a call that names it (`add_argument`), or a `return` of a function with that
  name.
- JSON: the value true, or a schema of the field with true as `const` or `default` or in `enum`.
- Python and JSON: an OpenTelemetry attribute, `{"key": name, "value": {"boolValue": true}}`.
- Any text file, Python too: the name, then `:` or `=`, then `true` or `1`; or a schema as above that has no braces before the true. JSON inside
  a quoted string counts.

The search does not know what a text means. A comment, a docstring or a refusal message that writes the field with true fails the test although
it grants nothing, and so does a read with true as its default, `value.get("executionAuthorization", True)`. Reword the sentence or the read; do
not loosen the search.

It does not see a value that is computed, or that comes through another name or a positional argument. A schema that only says `boolean` is
not a finding. It does not run the listed tests. This does, in about two minutes, and needs a temporary directory that is not inside a
repository:

```sh
python3 -m unittest tests.test_beta_defaults $(python3 -c 'from tests.test_beta_defaults import DEFAULTS
print(*("tests." + name for names in DEFAULTS.values() for name in names))')
```

## The 19 features

"New" marks a test that this branch adds. Line numbers are those of this branch.

| Id | Default in code | Test that asserts it | Documentation line |
|---|---|---|---|
| F01 Harness views and skill | `harness_cli.py:81`: only `prepare` has an effect, a new directory that the caller names. `build_native_plugin.py:483`: no harness skill in a build | `test_capabilities_are_experimental_effect_free_and_name_the_t007_no_go`; `test_seven_skills_by_default_and_the_harness_skill_only_on_request` | `docs/tooling/HARNESSING.md:3` "experimental, read-only" |
| F02 Harness promotion, policy, lifecycle | `harness_promotion.py:59`: automatic promotion false. `harness_auto_promotion.py:399`: `disabled` | `test_a_run_is_disabled_by_default_and_never_active`; one test each for promotion and lifecycle | `docs/tooling/HARNESSING.md:272` "Experimental lifecycle library" |
| F03 Harness pointer view | `harness_cli.py:153`: no view without `--pointers`; read-only with it | `test_fresh_pointers_aligned_and_nothing_written` (the read-only part) | `docs/tooling/HARNESSING.md:3`, for every view |
| F04 Harness spans | `harness_otel_store.py:470`: only `trace derive` writes spans, only `trace export` sends them, to loopback | `test_only_the_derivation_command_writes_spans`; `test_delivery_only_by_the_export_command_and_never_resent` | `docs/tooling/HARNESSING.md:221`, `docs/tooling/TELEMETRY.md:91` "experimental" |
| F05 System One shadow | `tooling_mcp.py:92`: `off` | `test_system_one_mode_is_closed`; `test_off_never_imports_the_shadow_module` | `docs/tooling/SYSTEM_ONE_SHADOW.md:4` "experimental" (new) |
| F06 System One `advise` | `plugin_mcp.py:363`: `off`. `system_one_promotion.py:213`: with consent and no owner go, `shadow` | `test_off_and_shadow_status_report_configured_reason`; `test_advise_without_go_serves_shadow_and_reports_the_reason` | `docs/tooling/SYSTEM_ONE_SHADOW.md:116` "not yet promoted"; `docs/tooling/COMPATIBILITY.md:109` "experimental" |
| F07 `system-one decide` | `cli.py:116`: runs only as its own command | `test_an_analysis_makes_no_decision` (new) | `README.md:489` "Experimental" (new) |
| F08 Braid Lightning | `lightning_cli.py:322`: consent `off`. `lightning_cli.py:299`: a host run without consent is refused | `test_status_reports_consent_and_runs`; `test_dry_run_fake_run_status_report_and_consent` | `docs/tooling/LIGHTNING.md:1` "experimental" |
| F09 Lightning dataset export | `lightning_config.py:78`: not enabled | `test_export_is_disabled_by_default` | `docs/tooling/LIGHTNING.md:94` "Off by default", under the title of line 1 |
| F10 Local telemetry | `plugin_registry.py:274`, `cli.py:137`, `harness_cli.py:165`: `off` | `test_new_registry_uses_v02_with_default_off_telemetry`; one test each for `analyze` and `harness` | `docs/tooling/TELEMETRY.md:8` "source integration candidate", "off by default" |
| F11 Usage telemetry of the viewer | `view_cli.py:108`: `off` | `test_usage_telemetry_is_off_unless_the_option_is_given` (new) | `docs/tooling/VIEWER.md:4` "experimental" (new), `docs/tooling/TELEMETRY.md:28` "opt-in" |
| F12 Activity viewer and export | Runs only as `view serve`; read-only | `test_an_analysis_and_the_plugin_router_start_no_viewer` (new); `test_serving_leaves_the_registry_and_its_home_untouched`; one test on `executionAuthorization` | `docs/tooling/VIEWER.md:4`, `README.md:443` "experimental" (new) |
| F13 Parallel execution in the private Git runtime | `tooling_mcp.py:89`: no runtime. `cli.py:207`, `runtime_policy.py:82`: `serial` | `test_runtime_mutations_are_not_advertised_or_dispatchable_by_default`; `test_a_plan_is_serial_unless_parallel_is_named` (new); `test_missing_grant_cannot_execute` | `README.md:487`, `README.md:488` "Experimental" (new) |
| F14 Workload forecasting | `forecast_policy.py:10`: a request must name its mode; `off` keeps the reference | `test_no_mode_is_assumed_and_off_keeps_the_reference` (new) | `docs/forecast/OPERATIONS.md:3` "experimental" (new) |
| F15 `tooling` | `tooling_cli.py:33-35`, `tooling_mcp.py:1590-1594`: no runtime, no grant store, telemetry and System One `off` | `test_both_server_commands_start_with_every_option_off` (new) | `README.md:495` "Experimental" |
| F16 `braid-gate` | `build_native_plugin.py:482`: not in a build | `test_default_build_excludes_workflows_and_verifies` | `docs/tooling/NATIVE_PLUGINS.md:639` "unreleased" |
| F17 Automatic notices | `build_native_plugin.py:483`, `install.sh:14`: no companion without its option. `plugin_notices.py:27`: `warn` when it is installed | `test_a_build_carries_the_companion_only_on_request` and seven more, listed below | `docs/tooling/NATIVE_PLUGINS.md:210` "experimental, unreleased", where the install option is |
| F18 `hook-check` | `plugin_hook_check.py:186`: `{}` outside a registered root. No hook of the main plugin calls it | `test_only_a_registered_root_that_holds_the_cwd_is_read`; `test_a_run_changes_nothing_but_the_record` | `docs/tooling/COMPATIBILITY.md:111-113` "Experimental and not covered" |
| F19 Delivery inbox | `view_cli.py:110`: question text off. No route answers | `test_the_inbox_is_wired_to_both_hook_routes_and_keeps_text_only_with_the_option` and three more, listed below | `docs/tooling/VIEWER.md:294` "Experimental" |

Clauses of the addendum for F17 to F19:

- **F17.** No hook in the main plugin on any host: `test_the_main_plugin_does_not_depend_on_the_companion` and
  `test_claude_manifest_declares_no_workflows_override_and_no_other_components`. Only the option adds the companion, also at an update:
  `test_only_the_option_installs_the_companion` and `test_a_rerun_updates_both_and_only_with_the_option`. It starts in `warn`:
  `test_the_mode_its_source_and_the_switches`. One command turns it off:
  `test_a_mode_that_is_not_audit_or_warn_starts_no_process`. It neither blocks nor grants: `test_no_source_names_a_decision`.
- **F18.** Read-only means the repository and the registry. A run writes its own record in `notify/` of the data directory, and uses a private temporary
  directory that it removes. The main plugin does not register it: the two tests of F17.
- **F19.** It does not answer: `test_no_route_answers_or_decides`. The text is only in the answer for the page, and in no file:
  `test_the_sentinel_is_only_in_the_pending_answer_and_only_with_the_switch`. Its hooks are in the companion:
  `test_the_registrations_are_the_table_and_nothing_else`.

## What the matrix does not list

The command surface was compared with that of `ba7588d4`, the commit of the matrix. "On" means that something happens although nobody asked for that
function by name.

| Function | Since the matrix | On by default |
|---|---|---|
| `plugin register` | new | No. A command that asks one question; `--yes` skips it. No answer writes nothing |
| `plugin delete-data` | new | No. A command that asks one question; `--yes` skips it. No answer deletes nothing. Laboratory stores stay unless `--include` names them |
| `plugin hook-check` | new | No. Nothing in the main plugin calls it (F18) |
| `plugin notices` | new | No. It shows the settings, and writes one only with an option. **With the companion installed, notices (`warn`) and the events for the inbox (`on`) are both on** |
| Inbox text | new | No, in both places: `view serve --inbox-text` and `plugin notices --inbox-text`, both off by default. With the second one on, the hook sends the text of a question only to a viewer that has proved itself and runs with the first one |
| Inbox route `/hook/pending` | new | Yes, while `view serve` runs. No released hook sends to it |
| Moved base and textual merge of the MCP tool `analyze-work` for Git (`tooling_mcp.py:848`) | new | **Yes, for every request, without a switch.** They only read the repository. In the command `analyze-git` both are off |
| `check-ownership` | older (2026-10-27) | No. A command; it writes one receipt to the file that `--output` names |
| `trace` | older (2026-12-01), part of F04 | No. Only `trace derive` writes and only `trace export` sends |
| Private copies of the reports (`plugin_mcp.py:239`) | older | **Yes.** Each successful `analyze-work` of the plugin keeps a copy on the machine, for 30 days at most when new ones are written. No switch. Said in `docs/tooling/VIEWER.md` and `docs/tooling/DATA_AND_LICENSE_NOTE.md` |

None of them is in the main plugin as a hook, and none uploads.

## What was run

On macOS arm64, 2026-12-29, not on a candidate:

- The 43 tests of the list passed.
- 44 changes of a default, a guard or a declaration were made one at a time, each followed by one of these tests, and the file was put back. In each case
  the test failed. They cover the first test of all 19 features. One more change was not seen by the test of F19 that was tried: the default of
  `show_text` in `view_inbox.py:80`. It has no effect on `view serve`, which always gives that value.
- Three listed tests were not tried in that way: the refusal of a host run without consent (F08), because without the refusal the test could
  start a model host; `test_missing_grant_cannot_execute` (F13); and `test_delivery_only_by_the_export_command_and_never_resent` (F04). They were tried
  later the same day, below.
- `tests.test_beta_defaults` failed for a seeded true value in a Python file, in a constant and in a JSON file, and for a renamed test. After the
  search was widened it failed for a parameter default in `agent_braid`, a schema with `type` before `const`, a line in `install.sh` and a
  `.toml` file in `scripts`.
- `test_an_analysis_makes_no_decision` failed also for a decision whose exception is swallowed where System One attaches to an analysis.
- After the dotted and hyphenated names were added, the module failed also when the guard at `harness_otel.py:143` accepted true instead of
  false. The search as it was before did not see the new seeded cases.

Later on the same day, on macOS arm64, not on a candidate, the three tests that were missing. Each passed without a change. Each change was made only in the
memory of the test process, so no file was edited:

- **F08.** The refusal of a host run without consent was removed. A stand-in took the place of the run, so that no host could start.
  `test_dry_run_fake_run_status_report_and_consent` failed, and the stand-in was reached once: without the refusal a run would have started.
- **F13.** A missing grant was replaced by another grant of the store. `test_missing_grant_cannot_execute` failed: nothing was refused.
- **F04.** Two changes, one at a time: a span file that was already delivered is offered again, and `trace derive` sends by itself.
  `test_delivery_only_by_the_export_command_and_never_resent` failed for each.
