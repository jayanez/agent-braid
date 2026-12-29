# SPEC-046: Tasks

Stable source IDs; task completion does not imply native/provider or founder acceptance.

- [x] T001 (REQ-001 / SC-001): Specification and architecture.
  Dependencies: none. Verification: procedure_001 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T002 (REQ-002 / SC-002): Self-contained runtime.
  Dependencies: T001. Verification: procedure_002 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T003 (REQ-003 / SC-003): User registry and MCP routing.
  Dependencies: T001. Verification: procedure_003 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T004 (REQ-004 / SC-004): Repository discovery.
  Dependencies: T003. Verification: procedure_004 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T005 (REQ-005 / SC-005): Onboarding wizard.
  Dependencies: T003, T004. Verification: procedure_005 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T006 (REQ-006 / SC-006): Codex plugin.
  Dependencies: T002, T005. Verification: procedure_006 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T007 (REQ-007 / SC-007): Claude Code plugin.
  Dependencies: T002, T005. Verification: procedure_007 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T008 (REQ-008 / SC-008): Lifecycle and migration.
  Dependencies: T003, T006, T007. Verification: procedure_008 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T009 (REQ-009 / SC-009): Distribution and technical acceptance.
  Dependencies: T002–T008. Verification: procedure_009 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T010 (REQ-010 / SC-010): Documentation and tracking.
  Dependencies: T001–T009. Verification: procedure_010 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T011 (REQ-011 / SC-011): OpenAI candidacy.
  Dependencies: T001, T002. Verification: procedure_011 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T012 (REQ-012 / SC-012): Anthropic candidacy.
  Dependencies: T001, T002. Verification: procedure_012 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [x] T013 (REQ-013 / SC-013): Shell installer.
  Dependencies: T002, T003. Verification: procedure_013 in validation-plan.md. Evidence: evidence/release-alpha2.json.

- [ ] T014 (REQ-011 / SC-011): OpenAI partner eligibility and external approval.
  Dependencies: T011, T009. Verify owner eligibility, obtain publication decision, submit via authorized portal and record provider disposition. Documentary preparation alone does not close this item.

- [ ] T015 (REQ-012 / SC-012): Anthropic executable/size exception and external approval.
  Dependencies: T012, T009. Resolve bundled-runtime restrictions via an authorized review route, obtain publication decision and record directory/official-marketplace dispositions separately. Do not replace bundled runtime with external prerequisites.

- [x] T016 (REQ-003 / SC-003): Typed stale-registry refusal in the plugin MCP.
  Dependencies: T003. Add `RegistryStale` (a `RegistryError`) with the stable code `reconnect-required`. `PluginRouter.invoke` and `read_resource` must not degrade it to the generic "check workspace, arguments, registry and reconnect state" refusal: the summary names reconnecting the MCP and `plugin-status`, and the refusal keeps the requested `workspaceId` when it is registered. Verification: focused `tests/test_plugin_mcp.py` cases (specific refusal, `isError`, bootstrap tools still answer) via procedure_003 in validation-plan.md. Evidence: focused tests pass (`tests/test_plugin_registry.py`, `tests/test_plugin_mcp.py`, 33 tests with the bundled mcp==2.3.0 SDK, 2026-10-24); the installed/native procedure_003 rerun and its recorded evidence file remain pending; closed as an engineering closure at the owner's direction on 2026-10-25 (merged in #682 and #696).

- [x] T017 (REQ-003 / SC-003): Effective-configuration comparison for reconnect detection.
  Dependencies: T016. Compare the snapshotted and current registry by effective configuration (telemetry consent and normalized workspace rows), not by raw document equality or order, so an idempotent `plugin setup --apply` does not mark reconnect. `plugin-status` adds path-free `baselineDigest` and `currentDigest`. Immutable roots and grants per connection are unchanged; a change in any registered workspace, grant or consent still requires reconnect. Verification: focused `tests/test_plugin_registry.py` and `tests/test_plugin_mcp.py` cases (no-op rewrite, reordered rows, added/removed/changed workspace, consent change) via procedure_003. Evidence: focused tests pass (`tests/test_plugin_registry.py`, `tests/test_plugin_mcp.py`, 33 tests with the bundled mcp==2.3.0 SDK, 2026-10-24); the installed/native procedure_003 rerun and its recorded evidence file remain pending; closed as an engineering closure at the owner's direction on 2026-10-25 (merged in #682 and #696).

- [x] T018 (REQ-003 / SC-003): Distinguish reconnect-required refusals in local MCP telemetry.
  Dependencies: T016; SPEC-047/T003. Ensure the plugin router's refusals (`reconnect-required`, unknown workspace, full inventory, busy admission, malformed arguments) are not counted as usage failures in surface `mcp` telemetry; as first resolved (owner decision A), they were not counted at all and their cause was not recorded; superseded by SPEC-047/T011, which counts them with a closed refusal-reason bucket. First inspect the actual SPEC-047 collector; if a versioned category value is needed, specify it in `plan.md` before implementation and keep the data contract otherwise unchanged. Owner decision A (2026-10-24): router-level refusals stay uncounted; no contract change, no new category value (plan.md). Verification: focused plugin telemetry tests with consent `local` and `off` via procedure_003. Evidence: focused pin tests pass (`tests/test_plugin_mcp.py`: `test_router_refusals_write_no_telemetry_cell_with_consent_local`, `test_router_refusals_write_no_telemetry_with_consent_off`; mutation check made both fail); the installed/native procedure_003 rerun and its recorded evidence file remain pending; closed as an engineering closure at the owner's direction on 2026-10-25 (merged in #682 and #696).

- [x] T019 (REQ-010 / SC-010): Document multi-session registry changes and reconnect.
  Dependencies: T016–T018. Update `docs/tooling/NATIVE_PLUGINS.md` and `contracts/interface.md`: a setup apply from any session or the CLI invalidates already running connections; reconnect steps; the new refusal code and digests. State that T016–T019 are a bounded defect fix after the 2026-10-19 owner disposition and do not reopen T014/T015 candidacy, builds, size work or publication. Verification: documentation review and Spec Kit validation via procedure_010. Evidence: documentation written in `docs/tooling/NATIVE_PLUGINS.md` and `contracts/interface.md` (#696) and Spec Kit structure/render and tracking checks pass in CI; closed as a documentary closure at the owner's direction on 2026-10-25; the installed/native procedure_010 rerun remains pending.

- [x] T020 (REQ-003 / SC-003): Quarantine missing worktree roots instead of refusing the registry.
  Dependencies: T016, T017. A deleted ephemeral worktree listed in the user registry made every plugin session, `plugin doctor` and `plugin setup` refuse with an unsafe-worktree-root error, so no workspace served. A missing worktree root is now reported as stale and excluded from the effective configuration and digest; an unsafe workspace row is quarantined individually while the others keep serving; structural registry problems stay fatal. `plugin-status`, `doctor`, the reconnect check, `discover` and the setup preview read the registry tolerantly; setup rejects nonexistent worktree roots and gains `--prune-stale`; a live root that is revoked, removed from the declaration or swapped for a symlink still requires reconnect. Verification: focused `tests/test_plugin_registry_quarantine.py` and `tests/test_plugin_mcp_quarantine.py` cases via procedure_003. Evidence: merged in [#984](https://github.com/jayanez/agent-braid/pull/984) (squash 53d231c3) with the quarantine tests passing in CI; this records the fix after the fact at the owner's direction (2026-11-03); the installed/native procedure_003 rerun remains pending.

- [x] T021 (REQ-003, REQ-010 / SC-003, SC-010): Report the native plugin version in `plugin-status` and prepare `0.1.0-alpha.6`.
  Dependencies: T020; SPEC-047/T011–T012. `plugin-status` adds `pluginVersion`, read from the packaged `plugin.json` that the build stamps (`null` outside a package or when the manifest is unreadable); `version` stays the Python package version (`0.1.0a2`), so the two version lines are explicit. The same change sets `VERSION = '0.1.0-alpha.6'` in `scripts/build_native_plugin.py`, adds the alpha.6 update and rollback notes to `docs/tooling/NATIVE_PLUGINS.md` and reconciles README, STATUS, INSTALL, the SPEC-046/047 documents and the tracking counts. Verification: `tests/test_plugin_mcp.py` (`pluginVersion` cases), `tests/test_plugin_package.py` and `tests/test_plugin_update_rollback.py`. Evidence: the release-preparation PR for `0.1.0-alpha.6`. Published 2026-11-03 under the owner's decisions in `owner-authorization-20261103.md`: built from clean develop `ce40f2b6`, `plugin-dist` commit `78cc45a3`, annotated tag `agent-braid--v0.1.0-alpha.6` (tag object `6dac9956`), record in `release-acceptance-alpha6.md` and `evidence/release-alpha6.json`. Not done and not claimed: native host observation of alpha.6 (pending), `scripts/reproduce_native_plugin.py`, interactive skill use and Linux execution.

- [ ] T022 (REQ-014 / SC-014): One-step registration of a repository and its worktrees.
  Dependencies: T003, T004, T005, T020. `plugin register` plans an ordinary setup preview for the main checkout and its existing worktrees, shows it, asks once and applies that same preview; `--yes` and `--dry-run` are explicit. Worktrees are only added; consents, grants, execution settings and other rows do not change, and a workspace with execution enabled gains no worktree. Surprising roots and unsupported platforms are refused with a reason before anything is written. `doctor` explains `registry-unusable` and `reconnect-required` in `statusHelp`. Files: `agent_braid/plugin_registry.py`, `agent_braid/plugin_cli.py`, the setup skill, `docs/tooling/NATIVE_PLUGINS.md`. Verification: `tests/test_plugin_register.py` and `tests/test_plugin_doctor.py` via procedure_014. Evidence: focused tests pass on macOS arm64 (2026-12-24), which includes loading the result with the registry module of the published `0.1.0-alpha.9`. The code is done. Open until the native part of procedure_014 is recorded: a native host session with a build that has this command, and Linux outside CI.

- [ ] T023 (REQ-015 / SC-015): One command that deletes the local data.
  Dependencies: T003, T022; SPEC-094 (companion record and settings). `plugin delete-data` lists every product directory, what it keeps and what blocks it, asks once and deletes only what it listed. Files: `agent_braid/plugin_data.py`, `agent_braid/plugin_cli.py`, the setup skill, `docs/tooling/NATIVE_PLUGINS.md`, `docs/tooling/PLUGIN_PRIVACY.md`. Verification: `tests/test_plugin_delete_data.py` via procedure_015. Evidence: focused tests pass on macOS arm64 (2026-12-24) in a temporary home. The code is done, except the leftover temporary directories of `hook-check`, whose name SPEC-094 T004 fixes and SPEC-094 T005 adds here. Open until the native part of procedure_015 is recorded: a deletion with an installed build under an isolated home, a native host session and Linux outside CI. The companion is not implemented yet, so its files were written by the test.

- [ ] T024 (REQ-002, REQ-009 / SC-002, SC-009): A lighter package, with its source archive as an asset of the release.
  Dependencies: T002, T009. The [decision of 2026-12-29](../../docs/development/plans/beta-package-split-20261228.md) (option D): no copies of the interpreter, no `sources/`, the source archive beside the build, its address and SHA-256 in `provenance.json`; also a CycloneDX list of the components, a wheel from tracked files only (low finding 12 of `security-review-alpha10-20261227.md`) and a tracked `README.md` for `plugin-dist`. Files: `scripts/build_native_plugin.py`, `scripts/qualify_beta_candidate.py`, `plugin-build.yml`, `plugin-qualification.yml`, `docs/tooling/PLUGIN_PACKAGE_README.md`, `docs/tooling/RELEASE_RUNBOOK.md`, `integrations/plugin-dist/README.md`. Verification: `tests/test_native_plugin_build.py`, `tests/test_plugin_package.py` and `tests/test_qualify_beta_candidate.py` via procedures 002 and 009, and the six acceptance checks of the decision. [ADR 0052](../../docs/adr/0052-lighter-plugin-package.md) records the change; ADR 0024 is not edited, because point 9 of the [owner's delegation](../../docs/development/plans/beta-owner-delegation-20261224.md) does not cover it. Open until those checks are recorded: Linux, the hosts, the public tag with its archive, and the measured sizes. Also open:
  - Texts that are right for `0.1.0-alpha.10` and wrong for the first build after it; the release commit changes them: `docs/pilot/ADMIN_GUIDE.md` ("What is missing" and "Licence") and `docs/tooling/DATA_AND_LICENSE_NOTE.md` (the main gaps, "Source" in section 6 and "No SBOM for the product" in section 7) say that the source is in `sources/` or that there is no SBOM.
  - Finding 12 of `security-review-alpha10-20261227.md` still says "Open". It gets a dated line after the merge.

## Owner disposition — 2026-10-19

T014/T015 and the plugin product remain frozen. The owner deferred further
candidacy work and identified repository/package and executable size reduction
as a possible future refactoring process. This note authorizes documentation
only, not investigation, implementation, builds, migration, contact, submission
or publication. Both tasks remain open; the economic NO-GO remains unchanged.

For T015, the [current directory checklist](https://claude.com/docs/plugins/pre-submission-checklist)
requires a repository below 50 MiB archived and 256 MiB unpacked, fewer than
10,000 files and folders, and each plugin file below 5 MiB. These stop validation;
reviewer holds for executables, files above 256 KiB and more than 512 plugin files
do not waive those limits. The historical alpha.2 inventory records 390,788,156
file bytes and 7,737 files; no new build or size measurement was performed for
this disposition. No public size-exception procedure was established by the
2026-10-19 documentation review. The [official-marketplace route](https://code.claude.com/docs/en/plugins/publish#submit-to-anthropics-directory)
requires a separate partner discussion; its acceptance of this candidate remains
unknown. The existing own Git marketplace is a supported distribution route,
not Anthropic directory or official-marketplace approval and not T015 closure.

If the owner later resumes size-reduction work, first measure repository archive,
unpacked package, largest files, platform runtimes, dependencies and duplicated
content separately. Compare Python packaging reductions with a bounded Rust
prototype before choosing a migration. Rust is an unmeasured option, not an
adopted architecture or a guarantee of meeting the per-file or total limits.
Preserve the self-contained offline runtime, macOS arm64 and Linux x86_64,
versioned contracts, workspace/grant boundaries and evidence provenance. Do not
substitute external runtime prerequisites or evade directory limits through
pointers, links or deferred runtime downloads. Any later architectural decision,
implementation and acceptance require their applicable records and validation;
existing candidate-bound evidence does not transfer to a rewritten product.

## Remaining acceptance boundaries

T005/T006/T007 have actual agent-operated native macOS setup/product-skill
journeys, including bounded discovery, exact preview/apply, immutable binding
reconnection and two-workspace MCP analysis. Codex additionally observed explicit
cancellation before apply. The historical Claude login refusal was resolved by
native login before its successful journey. T008 has real native alpha.1 → alpha.2
updates and unchanged registry/result bytes for both hosts on macOS and emulated
Linux. T009 has the public distribution branch/tag, exact fresh clone inventory
and literal remote curl installation for both hosts on both observed platforms.
T010 updates the English installation and source tracking map. The prior
integrated audit returned `operations: []` with 15 linked tasks, independently
read back in the private Project. Final reconciliation is applied only from
merged clean sources; its empty post-audit and Project readback are retained
privately after integration.
See release-acceptance.md for exact observation boundaries.
T011/T012 completion is documentary preparation only; T014/T015 keep external
eligibility, contact/submission and approval independent. No provider submission
messages have been sent. Historical 108 attempts and human/scientific/final M4.5
gates remain unchanged.
